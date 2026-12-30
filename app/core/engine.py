"""
The chat pipeline. One path for the widget, the REST API and WhatsApp.

    limits → language → rules → order lookup → FAQ hit / cache → retrieval → LLM → fact check

At most one LLM request per message (one more if the first model breaks the output format).
Yields events: start, token, replace, done.
"""
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.core import grounding, language, prompts, replies, rules
from app.core.llm import LLMClient, LLMUnavailable, ModelError
from app.core.retrieval import Hit, fold, knowledge
from app.models.db_models import KBFAQ, Conversation, Message, Outcome
from app.services.handoff_service import handoff_service
from app.services.order_service import order_service
from app.shop import get_shop
from app.utils.logger import get_logger
from app.utils.rate_limiter import rate_limiter

log = get_logger(__name__)

# Without an LLM, a FAQ answer is only sent if the best article explains this much of the question
MIN_SCORE_WITHOUT_LLM = 0.5
MAX_ORDER_ATTEMPTS = 5
HISTORY_MESSAGES = 6


@dataclass
class Turn:
    session_id: str
    message: str
    channel: str = "web"
    language_hint: Optional[str] = None
    client_ip: str = ""
    phone: str = ""          # only set by WhatsApp, where Meta has verified the number
    name: str = ""


@dataclass
class Reply:
    text: str
    outcome: Outcome
    answered_by: str = "rules"
    intent: str = "general"
    model: Optional[str] = None
    sources: List[dict] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    escalate: Optional[str] = None     # reason; the engine opens the handoff


class AnswerCache:
    """Repeated first questions cost no LLM request. Emptied whenever the knowledge base changes."""

    def __init__(self, size: int = 500):
        self._items: "OrderedDict[tuple, Reply]" = OrderedDict()
        self._size = size

    def key(self, message: str, lang: str) -> tuple:
        return knowledge.version, lang, " ".join(re.findall(r"\w+", fold(message)))

    def get(self, key: tuple) -> Optional[Reply]:
        return self._items.get(key)

    def put(self, key: tuple, reply: Reply) -> None:
        self._items[key] = reply
        while len(self._items) > self._size:
            self._items.popitem(last=False)


class ChatEngine:
    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm or LLMClient()
        self.cache = AnswerCache()

    # ── Entry points ──────────────────────────────────────────────────────────

    def run(self, db: Session, turn: Turn) -> Iterator[dict]:
        started = time.perf_counter()
        shop = get_shop()
        message = turn.message.strip()
        conv = self._conversation(db, turn)
        lang = language.resolve(message, conv.language if conv.messages else None,
                                turn.language_hint, shop.default_language)
        fixed = language.canned(lang)
        yield {"type": "start", "session_id": conv.session_id, "language": lang}

        blocked = self._limits(conv, message, fixed)
        if blocked:
            yield {"type": "token", "text": blocked}
            yield self._done(None, Reply(blocked, Outcome.blocked), conv, None)
            return

        history = [{"role": m.role, "content": m.content} for m in conv.messages[-HISTORY_MESSAGES:]]
        # Saved before anything else can fail: an escalation without the customer's words is useless
        db.add(Message(conversation_id=conv.id, role="user", content=message))
        conv.language = lang
        db.commit()

        first_ms: Optional[int] = None
        reply: Optional[Reply] = None
        for event in self._answer(db, conv, turn, message, history, lang):
            if isinstance(event, Reply):
                reply = event
                continue
            first_ms = first_ms if first_ms is not None else _ms(started)
            yield event

        handoff = None
        if reply.escalate:
            handoff, is_new = handoff_service.open(db, conv, reply.escalate)
            contact = conv.customer_email or conv.customer_phone
            if is_new or handoff_service.needs_contact(handoff):
                reply.text = replies.escalation(reply.escalate, fixed, shop, contact)
            else:
                reply.text = replies.say("already_escalated", fixed, ref=handoff.reference)
                if reply.escalate == "safety":
                    reply.text = f"{replies.ESCALATION['safety'][fixed]} {reply.text}"
        if first_ms is None or reply.escalate:
            yield {"type": "replace" if first_ms is not None else "token", "text": reply.text}
            first_ms = first_ms if first_ms is not None else _ms(started)

        saved = Message(
            conversation_id=conv.id, role="assistant", content=reply.text, intent=reply.intent,
            outcome=reply.outcome.value, answered_by=reply.answered_by, model=reply.model,
            sources=reply.sources, first_token_ms=first_ms, total_ms=_ms(started),
        )
        db.add(saved)
        if reply.outcome in (Outcome.answered, Outcome.escalated) or conv.dominant_intent in (None, "general"):
            conv.dominant_intent = reply.intent
        db.commit()
        if handoff:
            handoff_service.notify(db, handoff)      # after commit, so the transcript is complete
        yield self._done(saved, reply, conv, handoff)

    def reply(self, db: Session, turn: Turn) -> dict:
        """Non-streaming version for REST and WhatsApp."""
        text, final = "", {}
        for event in self.run(db, turn):
            if event["type"] == "token":
                text += event["text"]
            elif event["type"] == "replace":
                text = event["text"]
            elif event["type"] == "done":
                final = event
        return {**{k: v for k, v in final.items() if k != "type"}, "message": text.strip()}

    # ── Steps ─────────────────────────────────────────────────────────────────

    def _conversation(self, db: Session, turn: Turn) -> Conversation:
        conv = db.query(Conversation).filter_by(session_id=turn.session_id).first()
        if conv is None:
            conv = Conversation(session_id=turn.session_id, channel=turn.channel, state={},
                                customer_name=turn.name, customer_phone=turn.phone)
            db.add(conv)
            db.commit()
        return conv

    def _limits(self, conv: Conversation, message: str, lang: str) -> Optional[str]:
        if len(message) > settings.MAX_MESSAGE_CHARS:
            return replies.say("too_long", lang, limit=settings.MAX_MESSAGE_CHARS)
        if sum(m.role == "user" for m in conv.messages) >= settings.MAX_MESSAGES_PER_SESSION:
            return replies.say("session_limit", lang, email=get_shop().support_email)
        return None

    def _answer(self, db, conv, turn, message, history, lang) -> Iterator:
        """Yields events and, at the end, exactly one Reply."""
        shop, fixed = get_shop(), language.canned(lang)
        route = rules.route(message)

        if route.escalate:
            email = rules.find_email(message)
            if email:
                conv.customer_email = email
            yield Reply("", Outcome.escalated, intent=route.intent, escalate=route.escalate)
            return
        if route.intent == "manipulation":
            yield Reply(replies.say("refused", fixed, shop=shop.name), Outcome.refused, intent="manipulation",
                        suggestions=shop.suggestions.get(fixed, []))
            return
        if route.intent in ("greeting", "thanks"):
            yield Reply(replies.say(route.intent, fixed), Outcome.chat, intent=route.intent,
                        suggestions=shop.suggestions.get(fixed, []) if route.intent == "greeting" else [])
            return

        contact = self._contact_for_handoff(db, conv, message, fixed)
        if contact:
            yield contact
            return

        order_reply, order = self._orders(db, conv, turn, message, route, fixed)
        if order_reply:
            yield order_reply
            return

        yield from self._from_knowledge(db, message, history, lang, order)

    def _contact_for_handoff(self, db, conv, message, lang) -> Optional[Reply]:
        """The customer types their email after 'Which address should we reply to?'."""
        email = rules.find_email(message)
        waiting = handoff_service.awaiting_contact(conv)
        if not (email and waiting) or rules.find_order_number(message, get_shop()):
            return None
        handoff_service.add_contact(db, waiting, email=email)
        return Reply(replies.say("contact_saved", lang, contact=email, ref=waiting.reference), Outcome.chat,
                     intent="contact")

    # ── Orders: answered by code, never by the LLM ────────────────────────────

    def _orders(self, db, conv, turn, message, route, lang):
        """Returns (reply, verified order). The order is passed to the LLM for follow-up questions."""
        shop, state = get_shop(), dict(conv.state or {})
        waiting = state.get("pending") == "order"
        wants_status = route.intent == "order_status"
        number = rules.find_order_number(message, shop, allow_bare=waiting or wants_status)
        email = rules.find_email(message)
        only_ids = bool(number or email) and rules.is_only_identifiers(message, shop)
        if number and number != state.get("number"):
            state.pop("verified", None)
            state["number"] = number
        if email:
            state["email"] = email
        if state.get("verified") and rules.is_order_follow_up(message):
            wants_status = True
        wants_status = wants_status or rules.asks_for_status(message, bool(number), bool(email))
        wants_status = wants_status or only_ids or (waiting and bool(number or email))

        by_phone = None
        if turn.phone and wants_status and not state.get("verified"):
            by_phone = order_service.find_by_verified_phone(db, turn.phone, state.get("number"))
            if by_phone:
                state["verified"] = state["number"] = by_phone["order_number"]

        def save():
            conv.state = state
            db.commit()

        if not state.get("verified") and state.get("number") and state.get("email") and (number or email or wants_status):
            ip_key = f"order:{turn.client_ip}"
            if state.get("failed", 0) >= MAX_ORDER_ATTEMPTS or (
                    turn.client_ip and rate_limiter.count(ip_key, 3600) >= MAX_ORDER_ATTEMPTS * 2):
                save()
                return Reply(replies.say("order_locked", lang), Outcome.clarify, intent="order_status"), None
            found = order_service.find_verified(db, state["number"], state["email"])
            if found:
                state["verified"], state["failed"] = found["order_number"], 0
                conv.customer_email = state["email"]
                conv.customer_name = conv.customer_name or found["customer_name"]
            else:
                state["failed"] = state.get("failed", 0) + 1
                if turn.client_ip:
                    rate_limiter.hit(ip_key, 3600)
                state.pop("email")
                state["pending"] = "order"
                save()
                return Reply(replies.say("order_not_found", lang), Outcome.clarify, intent="order_status"), None

        order = order_service.get(db, state["verified"]) if state.get("verified") else None
        if wants_status and order:
            state.pop("pending", None)
            save()
            return Reply(replies.order_status(order, lang), Outcome.answered, answered_by="orders",
                         intent="order_status", sources=[{"title": order["order_number"], "type": "order"}]), order
        if wants_status:
            state["pending"] = "order"
            save()
            key = "ask_order_email" if state.get("number") else "ask_order_number" if state.get("email") else "ask_order_both"
            return Reply(replies.say(key, lang, number=state.get("number", ""), example=shop.order_example),
                         Outcome.clarify, intent="order_status"), None
        save()
        return None, order

    # ── Knowledge base + LLM ──────────────────────────────────────────────────

    def _from_knowledge(self, db, message, history, lang, order) -> Iterator:
        fixed = language.canned(lang)
        exact = None if order else knowledge.exact(message, fixed)
        if exact:
            self._count_hit(db, exact.id)
            yield self._faq_reply(Hit(exact, 1.0), "faq", self._related(fixed, history, [exact.article], exact.category))
            return

        cache_key = self.cache.key(message, lang)
        cached = self.cache.get(cache_key) if not history and not order else None
        if cached:
            yield Reply(**{**cached.__dict__, "answered_by": "cache"})
            return

        previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        if lang == "other":
            # Keyword search can't match French to English, so give the model the short English FAQ
            hits = knowledge.all_in("en", limit=40)
        else:
            hits = knowledge.with_siblings(knowledge.search(message, lang, context=previous))

        try:
            reply = yield from self._ask_llm(message, history, lang, hits, order)
        except LLMUnavailable as e:
            log.warning("Answering without LLM: %s", e)
            reply = self._without_llm(hits, fixed)
        if reply.outcome == Outcome.answered:
            used = [s.get("article") for s in reply.sources]
            reply.suggestions = self._related(fixed, history, used, reply.intent)
            for s in reply.sources:
                self._count_hit(db, s.get("id"))
            if not history and not order and reply.answered_by == "llm":
                self.cache.put(cache_key, reply)
        yield reply

    def _ask_llm(self, message, history, lang, hits, order):
        shop = get_shop()
        facts_text = replies.order_facts(order)
        titles = self._other_titles(lang, hits)
        system = prompts.build(shop, lang, hits, facts_text, titles, self.llm.structured)
        messages = _alternating([{"role": m["role"], "content": prompts.redact(m["content"])[:600]} for m in history]
                                + [{"role": "user", "content": prompts.redact(message)}])
        customer_words = [m["content"] for m in history if m["role"] == "user"] + [message]
        # Without h.entry.keywords: they are search terms, the shop may not offer these things
        facts = grounding.allowed_facts(
            [f"{h.entry.title}\n{h.entry.text}" for h in hits] + [facts_text, shop.support_email] + customer_words)
        if order:
            facts["numbers"] |= grounding.numbers(replies.format_day(order["estimated_delivery"], "de"))

        skip: tuple = ()
        for _attempt in range(2):
            completion = self.llm.stream(system, messages, skip=skip)
            shown = ""
            try:
                decision, rest = _read_decision(iter(completion))
                if decision is None:
                    raise ModelError(f"no decision line, starts with {''.join(rest)[:80]!r}")
                if decision.kind == "NO_ANSWER":
                    return Reply("", Outcome.escalated, "llm", "unknown", completion.model, escalate="no_answer")
                if decision.kind == "ESCALATE":
                    return Reply("", Outcome.escalated, "llm", "needs_human", completion.model, escalate="needs_human")
                if decision.kind == "OUT_OF_SCOPE":
                    fixed = language.canned(lang)
                    return Reply(replies.say("refused", fixed, shop=shop.name), Outcome.refused, "llm",
                                 "out_of_scope", completion.model, suggestions=shop.suggestions.get(fixed, []))
                sources = self._sources(decision, hits, order)      # only what the model has read
                numbered = enumerate(titles, len(hits) + 1)
                by_title = next((h for i, h in numbered if f"A{i}" in decision.ids), None)
                if decision.kind == "ANSWER" and not sources:
                    if by_title is None:
                        raise ModelError(f"answer without a valid source: {decision.ids}")
                    return self._quote(by_title, completion.model)

                for sentence in grounding.sentences(rest):
                    sentence = _clean(sentence)
                    invented = grounding.unsupported(sentence, facts)
                    if invented:
                        log.warning("Blocked unsupported facts %s from %s", sorted(invented), completion.model)
                        reply = self._original_faq(sources, hits, completion.model)
                        if not reply.escalate:
                            yield {"type": "replace", "text": reply.text}
                        return reply
                    shown += sentence
                    yield {"type": "token", "text": sentence}
                if not shown.strip():
                    if by_title:
                        return self._quote(by_title, completion.model)
                    raise ModelError("empty answer")
                if decision.kind == "SMALLTALK":
                    return Reply(shown.strip(), Outcome.chat, "llm", "smalltalk", completion.model)
                intent = next((s["category"] for s in sources if s.get("category")), "order_status")
                return Reply(shown.strip(), Outcome.answered, "llm", intent, completion.model, sources)
            except (ModelError, httpx.HTTPError) as e:
                log.warning("LLM %s: %s", completion.model, e)
                skip += (completion.model,)
                if shown:                    # half an answer is on screen: replace it, don't restart
                    reply = self._without_llm(hits, language.canned(lang))
                    if not reply.escalate:
                        yield {"type": "replace", "text": reply.text}
                    return reply
        raise LLMUnavailable("models returned unusable answers")

    def _other_titles(self, lang: str, hits: List[Hit]) -> List[Hit]:
        """Search can miss an article that shares no word with the question ("Beule" vs. "beschädigt")."""
        if lang not in ("de", "en"):
            return []                            # these get the full FAQ already
        known = {h.entry.id for h in hits}
        return [h for h in knowledge.all_in(lang, limit=80) if h.entry.kind == "faq" and h.entry.id not in known]

    def _quote(self, hit: Hit, model: str) -> Reply:
        """The model picked this article by its title and hasn't read it, so the customer gets the stored text."""
        reply = self._faq_reply(hit, "llm", [])
        reply.model = model
        return reply

    def _original_faq(self, sources, hits, model) -> Reply:
        """An invented price or date: show the original FAQ text instead, or hand over."""
        top = next((h for h in hits if sources and h.entry.id == sources[0].get("id") and h.entry.kind == "faq"), None)
        if top is None:
            return Reply("", Outcome.escalated, "llm", "unknown", model, escalate="no_answer")
        reply = self._faq_reply(top, "faq_fallback", [])
        reply.model = model
        return reply

    def _without_llm(self, hits: List[Hit], lang: str) -> Reply:
        """Search alone can pick a neighbouring article, so the reply names the question it answers."""
        best = max(hits, key=lambda h: h.score, default=None)
        if best and best.score >= MIN_SCORE_WITHOUT_LLM and best.entry.kind == "faq":
            reply = self._faq_reply(best, "faq_fallback", [])
            reply.text = replies.say("closest_faq", lang, question=best.entry.title, answer=best.entry.text)
            return reply
        return Reply("", Outcome.escalated, "faq_fallback", "unknown", escalate="no_answer")

    # ── Small helpers ─────────────────────────────────────────────────────────

    def _faq_reply(self, hit: Hit, by: str, suggestions: List[str]) -> Reply:
        return Reply(hit.entry.text, Outcome.answered, by, hit.entry.category, sources=[_source(hit)], suggestions=suggestions)

    def _sources(self, decision, hits, order) -> List[dict]:
        found = []
        for i in decision.ids:
            if i == "ORDER":
                if order:
                    found.append({"title": order["order_number"], "type": "order"})
            elif 1 <= int(i[1:]) <= len(hits):
                found.append(_source(hits[int(i[1:]) - 1]))
        return found

    def _related(self, lang: str, history: List[dict], used: List[str], category: str) -> List[str]:
        """Two more questions on the same topic. Tapping one is an FAQ hit, so it costs no LLM request."""
        asked = {m["content"] for m in history}
        titles = [h.entry.title for h in knowledge.all_in(lang, limit=500)
                  if h.entry.kind == "faq" and h.entry.category == category and h.entry.article not in used]
        return [t for t in titles if t not in asked][:2]

    def _count_hit(self, db: Session, faq_id: Optional[str]) -> None:
        if faq_id:
            db.query(KBFAQ).filter_by(id=faq_id).update({KBFAQ.hits: KBFAQ.hits + 1}, synchronize_session=False)
            db.commit()

    def _done(self, saved, reply: Reply, conv: Conversation, handoff) -> dict:
        waiting = handoff or handoff_service.awaiting_contact(conv)
        return {
            "type": "done", "session_id": conv.session_id, "message_id": saved.id if saved else None,
            "language": conv.language, "outcome": reply.outcome.value, "intent": reply.intent,
            "answered_by": reply.answered_by,
            "sources": [{"title": s["title"], "type": s["type"]} for s in reply.sources],
            "suggestions": reply.suggestions,
            "handoff": {"reference": waiting.reference, "needs_contact": handoff_service.needs_contact(waiting)}
            if waiting else None,
            "response_ms": saved.first_token_ms if saved else None,
        }


def _read_decision(chunks: Iterator[str]):
    """Returns (decision, reply text). Without a decision, the text is what the model wrote instead."""
    head = ""
    for chunk in chunks:
        head += chunk
        if "\n" in head.lstrip() or len(head) > 200:
            break
    line, _, rest = head.lstrip().partition("\n")
    decision = prompts.parse_decision(line)
    if decision is None:
        return None, iter([head])
    first = f"{decision.text}\n{rest}" if decision.text and rest else decision.text or rest.lstrip()
    return decision, _prepend(first, chunks)


def _prepend(first: str, rest: Iterator[str]) -> Iterator[str]:
    if first.strip():
        yield first
    yield from rest


def _clean(sentence: str) -> str:
    """Models sometimes add Markdown or article ids like [A1] or 【A1】 despite the rules."""
    sentence = re.sub(r"\s*[\[【(](?:A\d+|ORDER)(?:,\s*(?:A\d+|ORDER))*[\]】)]", "", sentence)
    return sentence.replace("**", "").replace("__", "")


def _alternating(messages: List[dict]) -> List[dict]:
    """Anthropic requires user/assistant to alternate, starting with user."""
    out: List[dict] = []
    for m in messages:
        if not out and m["role"] != "user":
            continue
        if out and out[-1]["role"] == m["role"]:
            out[-1]["content"] += "\n" + m["content"]
        else:
            out.append(dict(m))
    return out


def _source(hit: Hit) -> Dict[str, str]:
    e = hit.entry
    return {"id": e.id, "article": e.article, "title": e.title, "type": e.kind, "category": hit.entry.category}


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


engine = ChatEngine()
