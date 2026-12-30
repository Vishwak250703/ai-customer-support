"""
Checks an LLM sentence before the customer sees it.

Wrong prices, deadlines and links are the mistakes that cost a shop money. So every number, email
address and URL in an answer must also appear in the sources the model was given.
This doesn't prove a sentence is true (paraphrases aren't checked), but it catches invented facts.
"""
import re
from typing import Iterable, Iterator, Set

_NUM = re.compile(r"\d+(?:[.,:]\d+)*")
_CONTACT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|https?://[^\s)>\]]+|www\.[^\s)>\]]+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"”“)]*\s+|\n+")


def numbers(text: str) -> Set[str]:
    """Normalised so that 4,90 = 4.90 = 4.9 and '13:00' = '13'."""
    found = set()
    for raw in _NUM.findall(text):
        value = raw.replace(",", ".")
        if ":" in value:
            hour, _, minute = value.partition(":")
            value = hour if minute == "00" else value
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", value):
            value = value.replace(".", "")          # 1.000 = one thousand
        if "." in value and value.count(".") == 1:
            value = value.rstrip("0").rstrip(".")
        found.add(value.lstrip("0") or "0")
    return found


def _with_12h_times(found: Set[str]) -> Set[str]:
    """'1 pm' in the source also supports '13:00' in the answer, and the other way round."""
    extra = set()
    for n in found:
        if n.isdigit() and 1 <= int(n) <= 23:
            extra.add(str(int(n) + 12) if int(n) < 12 else str(int(n) - 12))
    return extra


def allowed_facts(sources: Iterable[str]) -> dict:
    text = "\n".join(sources)
    clock_text = " ".join(m.group(0) for m in re.finditer(r"\b\d{1,2}(:00)?\s*(am|pm|Uhr)\b", text, re.I))
    return {
        "numbers": numbers(text) | _with_12h_times(numbers(clock_text)),
        "contacts": {c.lower().rstrip(".,;") for c in _CONTACT.findall(text)},
    }


def unsupported(sentence: str, facts: dict) -> Set[str]:
    """Numbers and contacts in the sentence that no source contains."""
    body = re.sub(r"(?m)^\s*\d+[.)]\s", "", sentence)      # list markers "1. "
    contacts = {c.lower().rstrip(".,;") for c in _CONTACT.findall(body)}
    body = _CONTACT.sub(" ", body)
    return (numbers(body) - facts["numbers"]) | (contacts - facts["contacts"])


def sentences(chunks: Iterable[str]) -> Iterator[str]:
    """Regroups streamed tokens into sentences, keeping whitespace, so each can be checked."""
    buffer = ""
    for chunk in chunks:
        buffer += chunk
        while True:
            m = _SENTENCE_END.search(buffer)
            if not m or m.end() == len(buffer) and not buffer.endswith("\n"):
                break
            yield buffer[: m.end()]
            buffer = buffer[m.end():]
    if buffer.strip():
        yield buffer
