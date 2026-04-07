"""
Core AI engine — orchestrates intent detection, RAG retrieval, sentiment
analysis, confidence checking, and response generation via Claude.

Two public methods:
  process()        — synchronous, used by REST endpoint
  process_stream() — async generator, used by WebSocket (streams tokens)
"""
from __future__ import annotations
import asyncio
import json
from typing import AsyncIterator, List, Optional
from sqlalchemy.orm import Session
import anthropic

from app.config import settings
from app.services.memory_service import MemoryService
from app.services.rag_service import rag_service
from app.services.intent_detector import intent_detector
from app.services import sentiment as sentiment_svc
from app.services.handoff_service import handoff_service
from app.utils.business_hours import business_hours
from app.utils.spam_detector import is_spam
from app.utils.logger import get_logger

log = get_logger(__name__)


# ── Claude tool definition — order lookup ──────────────────────────────────────

ORDER_TOOL = {
    "name": "get_order_status",
    "description": (
        "Look up the status of a customer order. "
        "Use this when the customer asks about their order, shipment, tracking, or delivery. "
        "Try order_number first; fall back to email or phone if no order number is given."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "order_number": {
                "type": "string",
                "description": "Order number (e.g. ORD-1001). Use if the customer provides it.",
            },
            "customer_email": {
                "type": "string",
                "description": "Customer email. Use if order number is not available.",
            },
            "customer_phone": {
                "type": "string",
                "description": "Customer phone number. Use if neither order_number nor email is available.",
            },
        },
    },
}


# ── System prompts ─────────────────────────────────────────────────────────────

# REST endpoint prompt — returns structured JSON
SYSTEM_TEMPLATE = """You are a helpful, professional customer support assistant for {business_name}.

Your role:
- Answer customer questions accurately using the provided knowledge base
- Be concise, friendly, and empathetic
- Detect the customer's language and always respond in the SAME language
- If you don't know something, say so honestly — never guess or hallucinate
- Only use information from the knowledge base or conversation history

Knowledge Base Context:
{kb_context}

Current session info:
- Intent detected: {intent}
- Sentiment: {sentiment}
- Business hours open: {is_open}

Rules:
1. If the knowledge base has no relevant answer, say: "I'm sorry, I don't have specific information about that. Let me connect you with a human agent."
2. Set requires_handoff=true when you cannot answer confidently
3. Return a confidence score (0.0–1.0) for your answer
4. Suggest 1–3 follow-up questions when appropriate
5. Cite sources from the knowledge base when used

Respond ONLY with valid JSON in this exact schema:
{{
  "response": "<your message to the customer>",
  "confidence": <0.0–1.0>,
  "requires_handoff": <true|false>,
  "language": "<ISO-639-1 code of your response>",
  "suggestions": ["<optional follow-up 1>", "<optional follow-up 2>"],
  "sources": ["<source names used>"]
}}"""

# WebSocket streaming prompt — plain text only, no JSON
STREAM_SYSTEM_TEMPLATE = """You are a professional customer support assistant for {business_name}.

Instructions:
- Answer using ONLY the information in the Knowledge Base below
- Respond in the SAME language as the customer's message
- Be concise, friendly, and empathetic
- If the knowledge base has no relevant answer, say: "I'm sorry, I don't have specific information about that. Let me connect you with a support agent who can help."
- NEVER guess, fabricate, or make up information not in the knowledge base

Knowledge Base:
{kb_context}

Context: Intent={intent} | Sentiment={sentiment} | Business hours open={is_open}"""


class AIEngine:
    def __init__(self):
        api_key = settings.ANTHROPIC_API_KEY or "dummy-key"
        self._client = anthropic.Anthropic(api_key=api_key)
        self._async_client = anthropic.AsyncAnthropic(api_key=api_key)
        self._memory = MemoryService()
        if not settings.ANTHROPIC_API_KEY:
            log.warning("ANTHROPIC_API_KEY not set — AI features will not work")

    # ── Effective settings helpers ─────────────────────────────────────────────

    @staticmethod
    def _business_name() -> str:
        from app.services.settings_service import settings_service
        return settings_service.get("business_name") or settings.BUSINESS_NAME

    @staticmethod
    def _ai_model() -> str:
        from app.services.settings_service import settings_service
        return settings_service.get("ai_model") or settings.AI_MODEL

    @staticmethod
    def _confidence_threshold() -> float:
        from app.services.settings_service import settings_service
        v = settings_service.get("confidence_threshold")
        return float(v) if v is not None else settings.CONFIDENCE_THRESHOLD

    # ── Public: synchronous (REST) ─────────────────────────────────────────────

    def process(
        self,
        db: Session,
        message: str,
        session_id: str,
        channel: str = "web",
        language: Optional[str] = None,
        customer_name: str = "",
        customer_phone: str = "",
    ) -> dict:
        """
        Full pipeline (sync):
          spam → intent → history → RAG → sentiment → Claude → confidence → handoff
        """
        # 1. Ensure conversation exists
        self._memory.get_or_create_conversation(
            db, session_id, channel, customer_name, customer_phone
        )

        # 2. Spam guard
        if is_spam(message, session_id):
            log.warning("Spam detected from session %s", session_id)
            return self._simple_response(
                session_id,
                "Your message was flagged as spam. If this is a mistake, please rephrase.",
                intent="spam",
                confidence=1.0,
            )

        # 3. Load history
        history = self._memory.get_history(db, session_id)

        # 4. Detect intent + language
        intent_result = intent_detector.detect(message, history)
        detected_lang = language or intent_result.get("language", "en")
        self._memory.update_language(db, session_id, detected_lang)

        # 5. Explicit human request
        if intent_result["intent"] == "human_request":
            result = handoff_service.create_handoff(
                db, session_id, reason="user_requested", language=detected_lang,
                is_business_hours=business_hours.is_open(),
                next_open=business_hours.next_open_time(),
            )
            return {
                "session_id": session_id,
                "message": result["message"],
                "intent": "human_request",
                "confidence": 1.0,
                "requires_handoff": True,
                "sentiment": "neutral",
                "language": detected_lang,
                "suggestions": [],
                "sources": [],
            }

        # 6. Sentiment
        sentiment_result = sentiment_svc.analyse(message)
        self._memory.update_sentiment(db, session_id, sentiment_result["score"])

        # 7. Very negative complaint → escalate
        if (
            sentiment_result["score"] < -0.6
            and intent_result["intent"] in ("complaint", "refund")
        ):
            result = handoff_service.create_handoff(
                db, session_id, reason="negative_sentiment", language=detected_lang,
                is_business_hours=business_hours.is_open(),
                next_open=business_hours.next_open_time(),
            )
            return {
                "session_id": session_id,
                "message": result["message"],
                "intent": intent_result["intent"],
                "confidence": 1.0,
                "requires_handoff": True,
                "sentiment": sentiment_result["label"],
                "language": detected_lang,
                "suggestions": [],
                "sources": [],
            }

        # 8. RAG retrieval
        kb_results = rag_service.search(message, top_k=settings.TOP_K_RESULTS)
        kb_context = (
            rag_service.format_context(kb_results)
            if kb_results
            else "No specific information found in knowledge base."
        )

        # 9. Generate response
        ai_result = self._generate(
            message=message,
            history=history,
            intent=intent_result["intent"],
            sentiment_label=sentiment_result["label"],
            kb_context=kb_context,
        )

        confidence = ai_result.get("confidence", 0.5)
        requires_handoff = ai_result.get("requires_handoff", False)
        threshold = self._confidence_threshold()

        # 10. Low confidence → handoff
        if confidence < threshold or requires_handoff:
            result = handoff_service.create_handoff(
                db, session_id, reason="low_confidence", language=detected_lang,
                is_business_hours=business_hours.is_open(),
                next_open=business_hours.next_open_time(),
            )
            self._memory.add_exchange(
                db, session_id, message, result["message"],
                intent=intent_result["intent"], confidence=confidence,
            )
            return {
                "session_id": session_id,
                "message": result["message"],
                "intent": intent_result["intent"],
                "confidence": confidence,
                "requires_handoff": True,
                "sentiment": sentiment_result["label"],
                "language": detected_lang,
                "suggestions": [],
                "sources": ai_result.get("sources", []),
            }

        # 11. Store exchange
        self._memory.add_exchange(
            db, session_id, message, ai_result["response"],
            intent=intent_result["intent"], confidence=confidence,
            tokens_used=ai_result.get("tokens_used", 0),
        )

        return {
            "session_id": session_id,
            "message": ai_result["response"],
            "intent": intent_result["intent"],
            "confidence": confidence,
            "requires_handoff": False,
            "sentiment": sentiment_result["label"],
            "language": ai_result.get("language", detected_lang),
            "suggestions": ai_result.get("suggestions", []),
            "sources": ai_result.get("sources", []),
        }

    # ── Public: async streaming (WebSocket) ───────────────────────────────────

    async def process_stream(
        self,
        session_id: str,
        message: str,
        channel: str = "web",
        language: Optional[str] = None,
        customer_name: str = "",
        customer_phone: str = "",
    ) -> AsyncIterator[dict]:
        """
        Async generator for streaming responses over WebSocket.
        Yields dicts with a '_type' key:
          stream_start  — pre-generation check passed, streaming starts
          stream_token  — {token: str}
          stream_end    — final metadata (intent, confidence, sentiment …)
          message       — non-streaming final (spam / early exit)
          handoff       — handoff response
        """
        loop = asyncio.get_event_loop()

        # ── Pre-processing in thread pool ──────────────────────────────────────
        def _pre() -> dict:
            from app.database import SessionLocal
            db = SessionLocal()
            try:
                self._memory.get_or_create_conversation(
                    db, session_id, channel, customer_name, customer_phone
                )
                # Spam
                if is_spam(message, session_id):
                    return {"early": True, "type": "message", "data": self._simple_response(
                        session_id,
                        "Your message was flagged as spam. If this is a mistake, please rephrase.",
                        intent="spam",
                    )}
                # History
                history = self._memory.get_history(db, session_id)
                # Intent
                intent_result = intent_detector.detect(message, history)
                detected_lang = language or intent_result.get("language", "en")
                self._memory.update_language(db, session_id, detected_lang)
                # Human request
                if intent_result["intent"] == "human_request":
                    result = handoff_service.create_handoff(
                        db, session_id, reason="user_requested", language=detected_lang,
                        is_business_hours=business_hours.is_open(),
                        next_open=business_hours.next_open_time(),
                    )
                    return {"early": True, "type": "handoff", "data": {
                        "session_id": session_id,
                        "message": result["message"],
                        "intent": "human_request",
                        "confidence": 1.0,
                        "requires_handoff": True,
                        "sentiment": "neutral",
                        "language": detected_lang,
                        "suggestions": [],
                        "sources": [],
                    }}
                # Sentiment
                sentiment_result = sentiment_svc.analyse(message)
                self._memory.update_sentiment(db, session_id, sentiment_result["score"])
                # Very negative escalation
                if (
                    sentiment_result["score"] < -0.6
                    and intent_result["intent"] in ("complaint", "refund")
                ):
                    result = handoff_service.create_handoff(
                        db, session_id, reason="negative_sentiment", language=detected_lang,
                        is_business_hours=business_hours.is_open(),
                        next_open=business_hours.next_open_time(),
                    )
                    return {"early": True, "type": "handoff", "data": {
                        "session_id": session_id,
                        "message": result["message"],
                        "intent": intent_result["intent"],
                        "confidence": 1.0,
                        "requires_handoff": True,
                        "sentiment": sentiment_result["label"],
                        "language": detected_lang,
                        "suggestions": [],
                        "sources": [],
                    }}
                # RAG
                kb_results = rag_service.search(message, top_k=settings.TOP_K_RESULTS)
                kb_context = (
                    rag_service.format_context(kb_results)
                    if kb_results
                    else "No specific information found in knowledge base."
                )
                return {
                    "early": False,
                    "history": history,
                    "intent": intent_result["intent"],
                    "detected_lang": detected_lang,
                    "sentiment": sentiment_result,
                    "kb_results": kb_results,
                    "kb_context": kb_context,
                }
            finally:
                db.close()

        pre = await loop.run_in_executor(None, _pre)

        # Early exit (spam / human request / escalation)
        if pre.get("early"):
            yield {"_type": pre["type"], **pre["data"]}
            return

        # ── Confidence check from RAG scores (before streaming) ────────────────
        confidence = self._compute_stream_confidence(pre["kb_results"])
        threshold = self._confidence_threshold()

        # Skip low-confidence handoff for order intents — tool will resolve it
        if confidence < threshold and pre["intent"] not in ("order_status",):
            # Not enough knowledge — handoff immediately, no streaming
            def _early_handoff():
                from app.database import SessionLocal
                db = SessionLocal()
                try:
                    return handoff_service.create_handoff(
                        db, session_id, reason="low_confidence",
                        language=pre["detected_lang"],
                        is_business_hours=business_hours.is_open(),
                        next_open=business_hours.next_open_time(),
                    )
                finally:
                    db.close()

            result = await loop.run_in_executor(None, _early_handoff)
            yield {"_type": "handoff",
                   "session_id": session_id,
                   "message": result["message"],
                   "intent": pre["intent"],
                   "confidence": confidence,
                   "requires_handoff": True,
                   "sentiment": pre["sentiment"]["label"],
                   "language": pre["detected_lang"],
                   "suggestions": [],
                   "sources": []}
            return

        # ── Order tool — non-streaming pre-call ───────────────────────────────
        # If intent is order-related, resolve order data BEFORE streaming
        # so we can inject it as KB context (streaming API doesn't support tools)
        extra_context = ""
        if pre["intent"] in ("order_status", "general"):
            def _order_tool_probe():
                probe_msgs = []
                for h in pre["history"][-(4):]:
                    probe_msgs.append({"role": h["role"], "content": h["content"]})
                probe_msgs.append({"role": "user", "content": message})
                try:
                    probe = self._client.messages.create(
                        model=self._ai_model(),
                        max_tokens=100,
                        system="You are a tool router. If the user is asking about an order, call get_order_status. Otherwise do nothing.",
                        messages=probe_msgs,
                        tools=[ORDER_TOOL],
                    )
                    if probe.stop_reason == "tool_use":
                        tool_block = next(b for b in probe.content if b.type == "tool_use")
                        return self._run_order_tool(tool_block.input)
                except Exception:
                    pass
                return ""

            extra_context = await loop.run_in_executor(None, _order_tool_probe)
            if extra_context:
                log.info("Order tool resolved for stream: %s", extra_context[:80])

        # ── Build streaming prompt ─────────────────────────────────────────────
        kb_ctx = pre["kb_context"]
        if extra_context:
            kb_ctx = f"ORDER LOOKUP RESULT:\n{extra_context}\n\n{kb_ctx}"

        system_prompt = STREAM_SYSTEM_TEMPLATE.format(
            business_name=self._business_name(),
            kb_context=kb_ctx,
            intent=pre["intent"],
            sentiment=pre["sentiment"]["label"],
            is_open=business_hours.is_open(),
        )
        claude_messages: List[dict] = []
        for h in pre["history"][-(settings.MAX_HISTORY_TURNS * 2):]:
            claude_messages.append({"role": h["role"], "content": h["content"]})
        claude_messages.append({"role": "user", "content": message})

        # ── Stream tokens ──────────────────────────────────────────────────────
        yield {"_type": "stream_start"}

        full_text = ""
        tokens_used = 0
        stream_ok = True

        # Boost confidence if order data was found so we don't handoff
        if extra_context:
            confidence = max(confidence, 0.90)

        try:
            async with self._async_client.messages.stream(
                model=self._ai_model(),
                max_tokens=600,
                system=system_prompt,
                messages=claude_messages,
            ) as stream:
                async for text in stream.text_stream:
                    full_text += text
                    yield {"_type": "stream_token", "token": text}
                final_msg = await stream.get_final_message()
                tokens_used = final_msg.usage.output_tokens
        except Exception as e:
            log.error("Streaming error for session %s: %s", session_id, e)
            stream_ok = False
            if not full_text:
                err_text = (
                    "I'm having trouble processing your request right now. "
                    "Please try again in a moment."
                )
                yield {"_type": "stream_token", "token": err_text}
                full_text = err_text

        # ── Post-processing in thread pool ─────────────────────────────────────
        def _post():
            from app.database import SessionLocal
            db = SessionLocal()
            try:
                self._memory.add_exchange(
                    db, session_id, message, full_text,
                    intent=pre["intent"], confidence=confidence,
                    tokens_used=tokens_used,
                )
            finally:
                db.close()

        await loop.run_in_executor(None, _post)

        # ── Stream end with metadata ───────────────────────────────────────────
        yield {
            "_type": "stream_end",
            "session_id": session_id,
            "intent": pre["intent"],
            "confidence": confidence,
            "requires_handoff": not stream_ok,
            "sentiment": pre["sentiment"]["label"],
            "language": pre["detected_lang"],
            "suggestions": [],
            "sources": [
                r.get("source", "")
                for r in pre["kb_results"]
                if r.get("source")
            ],
        }

    # ── Internal: tool execution ───────────────────────────────────────────────

    @staticmethod
    def _run_order_tool(tool_input: dict) -> str:
        """Execute the get_order_status tool and return a plain-text result."""
        from app.database import SessionLocal
        from app.services.order_service import order_service

        db = SessionLocal()
        try:
            result = None
            if tool_input.get("order_number"):
                result = order_service.get_by_order_number(db, tool_input["order_number"])
                if result:
                    items_str = ", ".join(
                        f"{i['qty']}x {i['name']} (${i['price']:.2f})"
                        for i in result.get("items", [])
                    )
                    return (
                        f"Order {result['order_number']}:\n"
                        f"  Status: {result['status'].upper()}\n"
                        f"  Items: {items_str or 'N/A'}\n"
                        f"  Total: {result['currency']} {result['total_amount']:.2f}\n"
                        f"  Carrier: {result['carrier']}\n"
                        f"  Tracking: {result['tracking_number']}\n"
                        f"  Est. Delivery: {result['estimated_delivery']}\n"
                        f"  Placed on: {result['placed_on']}"
                    )
                return f"No order found with number '{tool_input['order_number']}'."

            if tool_input.get("customer_email"):
                orders = order_service.get_by_email(db, tool_input["customer_email"])
                if orders:
                    lines = [f"Found {len(orders)} order(s) for {tool_input['customer_email']}:"]
                    for o in orders[:3]:
                        lines.append(f"  • {o['order_number']} — {o['status'].upper()} (Est. {o['estimated_delivery']})")
                    return "\n".join(lines)
                return f"No orders found for email '{tool_input['customer_email']}'."

            if tool_input.get("customer_phone"):
                orders = order_service.get_by_phone(db, tool_input["customer_phone"])
                if orders:
                    lines = [f"Found {len(orders)} order(s):"]
                    for o in orders[:3]:
                        lines.append(f"  • {o['order_number']} — {o['status'].upper()}")
                    return "\n".join(lines)
                return "No orders found for that phone number."

            return "Please provide an order number, email, or phone number to look up."
        finally:
            db.close()

    # ── Internal: sync generation (REST) ──────────────────────────────────────

    def _generate(
        self,
        message: str,
        history: List[dict],
        intent: str,
        sentiment_label: str,
        kb_context: str,
    ) -> dict:
        system_prompt = SYSTEM_TEMPLATE.format(
            business_name=self._business_name(),
            kb_context=kb_context,
            intent=intent,
            sentiment=sentiment_label,
            is_open=business_hours.is_open(),
        )
        claude_messages: List[dict] = []
        for h in history[-(settings.MAX_HISTORY_TURNS * 2):]:
            claude_messages.append({"role": h["role"], "content": h["content"]})
        claude_messages.append({"role": "user", "content": message})

        try:
            # Include order tool when intent suggests order lookup
            tools = [ORDER_TOOL] if intent in ("order_status", "general") else []
            create_kwargs = dict(
                model=self._ai_model(),
                max_tokens=600,
                system=system_prompt,
                messages=claude_messages,
            )
            if tools:
                create_kwargs["tools"] = tools

            resp = self._client.messages.create(**create_kwargs)

            # Handle tool use — Claude wants to call get_order_status
            if resp.stop_reason == "tool_use":
                tool_use_block = next(b for b in resp.content if b.type == "tool_use")
                tool_result = self._run_order_tool(tool_use_block.input)
                log.info("Order tool called: %s → %s", tool_use_block.input, tool_result[:80])

                # Send tool result back to Claude for final response
                follow_up = list(claude_messages) + [
                    {"role": "assistant", "content": resp.content},
                    {"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": tool_use_block.id, "content": tool_result}
                    ]},
                ]
                resp2 = self._client.messages.create(
                    model=self._ai_model(),
                    max_tokens=600,
                    system=system_prompt,
                    messages=follow_up,
                )
                # Final response after tool use is plain text — wrap in JSON schema
                final_text = resp2.content[0].text.strip()
                return {
                    "response": final_text,
                    "confidence": 0.95,
                    "requires_handoff": False,
                    "language": "en",
                    "suggestions": [],
                    "sources": ["Order System"],
                    "tokens_used": (resp.usage.output_tokens + resp2.usage.output_tokens),
                }

            raw = resp.content[0].text.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            result = json.loads(raw)
            result["tokens_used"] = resp.usage.output_tokens
            return result
        except json.JSONDecodeError:
            try:
                return {
                    "response": resp.content[0].text.strip(),
                    "confidence": 0.6,
                    "requires_handoff": False,
                    "language": "en",
                    "suggestions": [],
                    "sources": [],
                    "tokens_used": 0,
                }
            except Exception:
                return self._error_fallback()
        except Exception as e:
            log.error("AI generation error: %s", e)
            return self._error_fallback()

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_stream_confidence(kb_results: list) -> float:
        """
        Estimate answer confidence from RAG retrieval scores.
        This runs BEFORE generation so we can decide to stream or handoff.
        """
        if not kb_results:
            return 0.35                   # No KB context → very low
        max_score = max(r["score"] for r in kb_results)
        if max_score >= 0.65:
            return 0.85
        elif max_score >= 0.50:
            return 0.75
        elif max_score >= 0.35:
            return 0.65
        return 0.50

    @staticmethod
    def _error_fallback() -> dict:
        return {
            "response": (
                "I'm having trouble processing your request right now. "
                "Please try again in a moment, or let me connect you with a human agent."
            ),
            "confidence": 0.0,
            "requires_handoff": True,
            "language": "en",
            "suggestions": [],
            "sources": [],
            "tokens_used": 0,
        }

    @staticmethod
    def _simple_response(
        session_id: str, message: str, intent: str = "general", confidence: float = 1.0
    ) -> dict:
        return {
            "session_id": session_id,
            "message": message,
            "intent": intent,
            "confidence": confidence,
            "requires_handoff": False,
            "sentiment": "neutral",
            "language": "en",
            "suggestions": [],
            "sources": [],
        }


# Singleton
ai_engine = AIEngine()
