"""
Lightweight sentiment analyser — keyword scoring + optional Claude refinement.
Returns: score (-1.0 … +1.0), label (negative|neutral|positive)
"""
import re
from app.utils.logger import get_logger

log = get_logger(__name__)

_POSITIVE = {
    "thank", "thanks", "great", "awesome", "love", "perfect", "excellent",
    "good", "happy", "pleased", "wonderful", "fantastic", "brilliant",
    "helpful", "amazing", "satisfied",
}
_NEGATIVE = {
    "bad", "terrible", "awful", "hate", "angry", "furious", "frustrated",
    "disappointed", "useless", "broken", "wrong", "horrible", "worst",
    "unacceptable", "ridiculous", "disgusted", "never", "impossible",
    "poor", "slow", "delayed", "missing", "lost", "damaged", "scam",
    "refund", "cancel", "complaint",
}


def analyse(text: str) -> dict:
    words = set(re.findall(r"\b\w+\b", text.lower()))
    pos = len(words & _POSITIVE)
    neg = len(words & _NEGATIVE)
    total = pos + neg or 1
    score = (pos - neg) / total
    score = max(-1.0, min(1.0, score))

    if score > 0.2:
        label = "positive"
    elif score < -0.2:
        label = "negative"
    else:
        label = "neutral"

    return {"score": score, "label": label}
