"""
Knowledge base search.

Default: keyword search, no ML model. Two signals are combined:
  - BM25 on stemmed words: exact terms, weighted by how rare they are
  - character n-grams: German compounds ("Versandkosten" ~ "Versand") and typos
It uses ~1 MB and runs in about a millisecond, so the app fits a free 512 MB host.

RETRIEVAL_MODE=hybrid adds multilingual embeddings (fastembed + FAISS), fused by rank.

The index is built in memory from the database, which is the only source of truth. v1 kept a
separate index file and never removed edited or deleted FAQs from it.
"""
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List, Optional

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)

_STOP = set("""
der die das den dem des ein eine einen einem einer eines und oder aber ist sind war waren wird werden wurde hat habe hab haben
ich du er sie es wir ihr mich mir dich dir uns euch euer eure eurem euren ihre ihren mein meine meinen meinem meiner dein deine
kann kannst koennt koennen koennte moechte will wollen soll muss muessen darf man auch noch schon nur mal denn doch da hier so
mit fuer von bei zu zum zur auf aus an am im in um ab bis nach ueber unter vor wie was wann wo warum wieso welche welcher welches
wer wenn dass ob nicht kein keine bitte danke hallo gibt gibts geht etwas mehr sehr eigentlich
the a an and or but is are was were be been do does did have has had i you he she it we they me us my your our their its
can could would should will may must to of in on at for from with by as if then than that this these those there here
how what when where why which who whom not no please thanks hello hi get got any some much many long about also just
""".split())

_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "é": "e", "è": "e", "’": "'"})
_SUFFIXES = ("ungen", "ing", "ung", "ern", "en", "er", "em", "es", "ed", "e", "s", "n")


def fold(text: str) -> str:
    return text.lower().translate(_FOLD)


def stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> List[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", fold(text)) if w not in _STOP and len(w) > 1]


def ngrams(text: str, sizes=(4, 5)) -> Counter:
    grams: Counter = Counter()
    for word in re.findall(r"[a-z0-9]+", fold(text)):
        if word in _STOP or len(word) < 3:
            continue
        padded = f" {word} "
        for n in sizes:
            for i in range(max(1, len(padded) - n + 1)):
                grams[padded[i: i + n]] += 1
    return grams


@dataclass
class Entry:
    id: str
    article: str           # same for the German and English version
    title: str             # question or document title
    text: str              # answer or chunk
    keywords: str = ""
    language: Optional[str] = None   # None = language-neutral (uploaded documents)
    kind: str = "faq"                # faq | document
    category: str = "general"


@dataclass
class Hit:
    entry: Entry
    score: float           # 0..1: share of the query that this entry explains


class KnowledgeIndex:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.version = 0
        self._entries: List[Entry] = []
        self._dense = None

    # ── Build ─────────────────────────────────────────────────────────────────

    def rebuild(self, entries: List[Entry]) -> None:
        heads = [f"{e.title} {e.keywords}" for e in entries]
        # Titles and keywords count double: they are closest to how customers phrase questions
        docs = [Counter(tokens(h) * 2 + tokens(e.text)) for h, e in zip(heads, entries, strict=True)]
        grams = [ngrams(h) for h in heads]
        n = max(len(entries), 1)
        df = Counter(t for d in docs for t in d)
        gdf = Counter(g for d in grams for g in d)
        idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        gidf = {g: math.log(1 + n / c) for g, c in gdf.items()}
        vectors = []
        for d in grams:
            vec = {g: (1 + math.log(c)) * gidf[g] for g, c in d.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            vectors.append({g: v / norm for g, v in vec.items()})
        dense = DenseIndex(entries) if settings.RETRIEVAL_MODE == "hybrid" and entries else None
        with self._lock:
            self._entries, self._docs, self._idf, self._gidf = entries, docs, idf, gidf
            self._vectors, self._dense = vectors, dense
            self._avg_len = sum(sum(d.values()) for d in docs) / n
            self._max_idf = max(idf.values(), default=1.0)
            self.version += 1
        log.info("Knowledge index ready: %d entries (%s)", len(entries), settings.RETRIEVAL_MODE)

    def __len__(self) -> int:
        return len(self._entries)

    # ── Search ────────────────────────────────────────────────────────────────

    def all_in(self, lang: str, limit: int) -> List[Hit]:
        with self._lock:
            return [Hit(e, 0.0) for e in self._entries if e.language == lang][:limit]

    def search(self, query: str, lang: Optional[str] = None, k: Optional[int] = None,
               context: str = "") -> List[Hit]:
        """context: the previous question, used for short follow-ups like 'and to Austria?'."""
        k = k or settings.TOP_K
        with self._lock:
            if not self._entries:
                return []
            languages = {e.language for e in self._entries}
            usable = [i for i, e in enumerate(self._entries)
                      if lang not in languages or e.language in (lang, None)]
            scores = self._lexical(query, usable)
            if context and len(tokens(query)) <= 3:
                for i, s in self._lexical(context, usable).items():
                    scores[i] = scores.get(i, 0.0) + 0.5 * s
            ranked = sorted((i for i in scores if scores[i] > 0.05), key=lambda i: -scores[i])
            if self._dense:
                ranked = _rrf(ranked[:20], self._dense.rank(f"{context} {query}".strip(), usable)[:20])
            return [Hit(self._entries[i], round(min(scores.get(i, 0.0), 1.0), 3)) for i in ranked[:k]]

    def with_siblings(self, hits: List[Hit], limit: int = 10) -> List[Hit]:
        """Adds the other articles of the best hit's category.

        "Shipping to Vienna?" shares no word with the article about Austria, but it does find
        another shipping article, and the model can pick the right one from the group.
        """
        if not hits or hits[0].entry.kind != "faq":
            return hits
        top, known = hits[0].entry, {h.entry.id for h in hits}
        with self._lock:
            extra = [Hit(e, 0.0) for e in self._entries if e.kind == "faq" and e.category == top.category
                     and e.language == top.language and e.id not in known]
        return (hits + extra)[:max(limit, len(hits))]

    def _lexical(self, query: str, usable: List[int]) -> Dict[int, float]:
        words = set(tokens(query))
        grams = ngrams(query)
        qvec = {g: (1 + math.log(c)) * self._gidf.get(g, 0.0) for g, c in grams.items()}
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        # Unknown words count as maximally rare, so "Do you sell bicycles?" can't score high
        # just because "sell" matches something
        ideal = sum(self._idf.get(w, self._max_idf) for w in words) * 2.2 or 1.0
        out = {}
        for i in usable:
            doc, length = self._docs[i], sum(self._docs[i].values())
            bm25 = 0.0
            for w in words:
                tf = doc.get(w, 0)
                if tf:
                    bm25 += self._idf[w] * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length / self._avg_len))
            cosine = sum(v * self._vectors[i].get(g, 0.0) for g, v in qvec.items()) / qnorm
            out[i] = 0.6 * (bm25 / ideal) + 0.4 * min(1.0, cosine * 2)
        return out

    def exact(self, query: str, lang: str) -> Optional[Entry]:
        """A question that is (nearly) word for word an FAQ title, e.g. from a suggestion button."""
        q = " ".join(re.findall(r"[a-z0-9]+", fold(query)))
        with self._lock:
            for e in self._entries:
                if e.kind == "faq" and e.language in (lang, None):
                    title = " ".join(re.findall(r"[a-z0-9]+", fold(e.title)))
                    # 0.95 is strict on purpose: one added "nicht" drops a short question below it
                    if q == title or (len(q) > 15 and SequenceMatcher(None, q, title).ratio() >= 0.95):
                        return e
        return None


class DenseIndex:
    """Optional semantic search. Import errors are raised at startup, not on the first question."""

    _model = None

    def __init__(self, entries: List[Entry]) -> None:
        import faiss

        self._faiss = faiss
        vectors = self.embed([f"{e.title}\n{e.text}" for e in entries])
        self._index = faiss.IndexFlatIP(vectors.shape[1])   # exact search: a few hundred entries
        self._index.add(vectors)

    @classmethod
    def embed(cls, texts: List[str]):
        import faiss
        import numpy as np

        if cls._model is None:
            from fastembed import TextEmbedding

            cls._model = TextEmbedding(settings.EMBEDDING_MODEL)
        vectors = np.array(list(cls._model.embed(texts)), dtype="float32")
        faiss.normalize_L2(vectors)
        return vectors

    def rank(self, query: str, usable: List[int]) -> List[int]:
        _, idx = self._index.search(self.embed([query]), self._index.ntotal)
        allowed = set(usable)
        return [int(i) for i in idx[0] if int(i) in allowed]


def _rrf(*rankings: List[int], k: int = 60) -> List[int]:
    """Reciprocal Rank Fusion: combines rankings whose scores aren't comparable."""
    fused: Dict[int, float] = {}
    for ranking in rankings:
        for pos, i in enumerate(ranking):
            fused[i] = fused.get(i, 0.0) + 1 / (k + pos + 1)
    return sorted(fused, key=lambda i: -fused[i])


def split_text(text: str, size: int = 900, overlap: int = 150) -> List[str]:
    """Paragraph-aware chunks, so a rule and its exception stay together where possible."""
    chunks: List[str] = []
    current = ""
    for para in (p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()):
        para = " ".join(para.split())
        while len(para) > size:
            cut = para.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            chunks.append(f"{current} {para[:cut]}".strip() if len(current) + cut <= size else para[:cut])
            current, para = "", para[max(cut - overlap, 1):]
        if current and len(current) + len(para) > size:
            chunks.append(current)
            current = current[-overlap:]
        current = f"{current}\n{para}".strip()
    if current:
        chunks.append(current)
    return chunks


knowledge = KnowledgeIndex()
