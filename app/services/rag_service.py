"""
RAG (Retrieval-Augmented Generation) service.
Uses FAISS for vector search and fastembed for embeddings.
"""
import os
import json
import pickle
import numpy as np
from typing import List, Tuple, Optional
from pathlib import Path

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)

STORE_PATH = Path(settings.VECTOR_STORE_PATH)
INDEX_FILE = STORE_PATH / "index.faiss"
CHUNKS_FILE = STORE_PATH / "chunks.pkl"


class RAGService:
    def __init__(self):
        self._embedding_model = None
        self._index = None
        self._chunks: List[dict] = []   # [{text, source, metadata}]
        STORE_PATH.mkdir(parents=True, exist_ok=True)
        self._load_index()

    # ── Embedding ─────────────────────────────────────────────────────────────

    def _get_model(self):
        if self._embedding_model is None:
            try:
                from fastembed import TextEmbedding
                log.info("Loading embedding model %s", settings.EMBEDDING_MODEL)
                self._embedding_model = TextEmbedding(settings.EMBEDDING_MODEL)
                log.info("Embedding model ready")
            except Exception as e:
                log.error("Failed to load embedding model: %s", e)
                raise
        return self._embedding_model

    def _embed(self, texts: List[str]) -> np.ndarray:
        model = self._get_model()
        vectors = list(model.embed(texts))
        return np.array(vectors, dtype="float32")

    # ── Index persistence ─────────────────────────────────────────────────────

    def _load_index(self):
        if INDEX_FILE.exists() and CHUNKS_FILE.exists():
            try:
                import faiss
                self._index = faiss.read_index(str(INDEX_FILE))
                with open(CHUNKS_FILE, "rb") as f:
                    self._chunks = pickle.load(f)
                log.info("FAISS index loaded: %d chunks", len(self._chunks))
            except Exception as e:
                log.warning("Could not load index: %s", e)
                self._index = None
                self._chunks = []

    def _save_index(self):
        import faiss
        faiss.write_index(self._index, str(INDEX_FILE))
        with open(CHUNKS_FILE, "wb") as f:
            pickle.dump(self._chunks, f)

    # ── Indexing ──────────────────────────────────────────────────────────────

    def add_texts(self, texts: List[str], source: str = "", metadata: Optional[dict] = None) -> int:
        """Add a list of text chunks to the index. Returns chunk count added."""
        if not texts:
            return 0
        import faiss

        vectors = self._embed(texts)
        dim = vectors.shape[1]

        if self._index is None:
            self._index = faiss.IndexFlatIP(dim)   # Inner Product (cosine after L2 norm)

        # L2-normalise for cosine similarity
        faiss.normalize_L2(vectors)
        self._index.add(vectors)

        for text in texts:
            self._chunks.append({"text": text, "source": source, "metadata": metadata or {}})

        self._save_index()
        log.info("Added %d chunks from '%s'. Total: %d", len(texts), source, len(self._chunks))
        return len(texts)

    def add_faq(self, question: str, answer: str, faq_id: str) -> None:
        combined = f"Q: {question}\nA: {answer}"
        self.add_texts([combined], source="faq", metadata={"faq_id": faq_id, "question": question})

    def remove_source(self, source: str) -> None:
        """Remove all chunks from a given source and rebuild the index."""
        remaining = [c for c in self._chunks if c["source"] != source]
        if len(remaining) == len(self._chunks):
            return
        self._chunks = []
        self._index = None
        if remaining:
            texts = [c["text"] for c in remaining]
            sources = [c["source"] for c in remaining]
            metas = [c["metadata"] for c in remaining]
            import faiss
            vectors = self._embed(texts)
            dim = vectors.shape[1]
            self._index = faiss.IndexFlatIP(dim)
            faiss.normalize_L2(vectors)
            self._index.add(vectors)
            self._chunks = [
                {"text": t, "source": s, "metadata": m}
                for t, s, m in zip(texts, sources, metas)
            ]
        self._save_index()

    # ── Retrieval ─────────────────────────────────────────────────────────────

    def search(self, query: str, top_k: int = 3) -> List[dict]:
        """Return top-k most similar chunks with scores."""
        if self._index is None or self._index.ntotal == 0:
            return []
        import faiss

        q_vec = self._embed([query])
        faiss.normalize_L2(q_vec)
        scores, indices = self._index.search(q_vec, min(top_k, self._index.ntotal))

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx == -1 or score < 0.30:   # low-relevance cutoff
                continue
            results.append({
                **self._chunks[idx],
                "score": float(score),
            })
        return results

    def format_context(self, results: List[dict]) -> str:
        if not results:
            return ""
        parts = ["Relevant information from the knowledge base:"]
        for i, r in enumerate(results, 1):
            parts.append(f"\n[{i}] {r['text']}")
        return "\n".join(parts)

    # ── Document ingestion ────────────────────────────────────────────────────

    def ingest_pdf(self, file_bytes: bytes, title: str, doc_id: str) -> int:
        import PyPDF2, io
        reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
        chunks = []
        for page in reader.pages:
            text = page.extract_text() or ""
            chunks.extend(self._split_text(text, source=title))
        return self.add_texts(chunks, source=doc_id)

    def ingest_text(self, text: str, title: str, doc_id: str) -> int:
        chunks = self._split_text(text, source=title)
        return self.add_texts(chunks, source=doc_id)

    @staticmethod
    def _split_text(text: str, source: str = "", chunk_size: int = 400, overlap: int = 50) -> List[str]:
        words = text.split()
        chunks = []
        i = 0
        while i < len(words):
            chunk = " ".join(words[i: i + chunk_size])
            if chunk.strip():
                chunks.append(chunk)
            i += chunk_size - overlap
        return chunks


# Singleton
rag_service = RAGService()
