"""
Intent detection via fast Claude call with JSON output.
Intents: faq | order_status | complaint | refund | human_request | general
"""
import json
from typing import List
import anthropic

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)

INTENT_SYSTEM_PROMPT = """You are an intent classifier for a customer support chatbot.
Classify the user message into exactly ONE intent and return JSON only — no extra text.

Intents:
- faq           : general question about products/services/policies
- order_status  : asking about an order, shipping, delivery, tracking
- complaint     : expressing frustration, bad experience, problem
- refund        : asking for refund, return, cancellation, money back
- human_request : explicitly wants a human agent
- general       : small talk, greeting, other

Respond with this JSON schema:
{"intent": "<intent>", "confidence": <0.0–1.0>, "language": "<ISO-639-1 code>"}"""


class IntentDetector:
    def __init__(self):
        self._client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    def detect(self, message: str, history: List[dict] | None = None) -> dict:
        """Returns {"intent": str, "confidence": float, "language": str}"""
        try:
            ctx = ""
            if history:
                last = history[-2:]
                ctx = "\n".join(f"{m['role']}: {m['content']}" for m in last)
                ctx = f"\nRecent context:\n{ctx}"

            response = self._client.messages.create(
                model=settings.FAST_AI_MODEL,
                max_tokens=80,
                system=INTENT_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": f"{ctx}\nUser message: {message}"}],
            )
            raw = response.content[0].text.strip()
            result = json.loads(raw)
            return {
                "intent": result.get("intent", "general"),
                "confidence": float(result.get("confidence", 0.7)),
                "language": result.get("language", "en"),
            }
        except Exception as e:
            log.warning("Intent detection failed: %s", e)
            return {"intent": "general", "confidence": 0.5, "language": "en"}


intent_detector = IntentDetector()
