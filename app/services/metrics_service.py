"""
Numbers for the shop owner. Definitions (also shown in the dashboard):

  solved     the bot answered at least one question, nothing was escalated, and the customer's
             last rating wasn't "not helpful"
  escalated  at least one handoff to a human, even if the team has resolved it since
  open       neither: only a greeting, a refusal, or an order lookup the customer didn't finish

"Solved" is an estimate: a customer who leaves without a rating counts as solved.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.orm import Session, selectinload

from app.models.db_models import Conversation, Outcome

MINUTES_PER_TICKET = 5      # assumption behind "time saved", shown next to the number


def classify(conv: Conversation) -> Optional[str]:
    outcomes = [m.outcome for m in conv.messages if m.role == "assistant" and m.outcome]
    if not any(m.role == "user" for m in conv.messages):
        return None
    if conv.handoffs or Outcome.escalated.value in outcomes:
        return "escalated"
    ratings = [m.helpful for m in conv.messages if m.helpful is not None]
    if Outcome.answered.value in outcomes and (not ratings or ratings[-1]):
        return "solved"
    return "open"


def percentile(values: List[int], p: float) -> Optional[int]:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(p * (len(ordered) - 1))))]


def summary(db: Session, days: int = 30, include_sample: bool = True, sample_only_texts: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    query = (db.query(Conversation).options(selectinload(Conversation.messages), selectinload(Conversation.handoffs))
             .filter(Conversation.created_at >= since))
    if not include_sample:
        query = query.filter(Conversation.is_sample.isnot(True))
    totals, reasons, topics, channels, languages, answered_by = (Counter() for _ in range(6))
    per_day: dict = defaultdict(Counter)
    times: List[int] = []
    ratings: Counter = Counter()
    unanswered: Counter = Counter()
    samples = messages = 0

    for conv in query:
        kind = classify(conv)
        if kind is None:
            continue
        totals[kind] += 1
        samples += bool(conv.is_sample)
        per_day[conv.created_at.strftime("%Y-%m-%d")][kind] += 1
        topics[conv.dominant_intent or "general"] += 1
        channels[conv.channel] += 1
        languages[conv.language] += 1
        reasons.update(h.reason for h in conv.handoffs)
        question = ""
        for m in conv.messages:
            messages += 1
            if m.role == "user":
                question = m.content
                continue
            if m.first_token_ms is not None:
                times.append(m.first_token_ms)
            if m.helpful is not None:
                ratings["up" if m.helpful else "down"] += 1
            if m.answered_by and m.outcome == Outcome.answered.value:
                answered_by[m.answered_by] += 1
            # The public demo dashboard must not show what real visitors typed
            if m.intent == "unknown" and question and (conv.is_sample or not sample_only_texts):
                unanswered[" ".join(question.split())[:160]] += 1

    total = sum(totals.values())
    decided = totals["solved"] + totals["escalated"]
    span = [(since + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days)]
    return {
        "days": days, "total": total, "messages": messages,
        "solved": totals["solved"], "escalated": totals["escalated"], "open": totals["open"],
        "solve_rate": round(totals["solved"] / decided, 3) if decided else None,
        "response_ms_p50": percentile(times, 0.5), "response_ms_p95": percentile(times, 0.95),
        "minutes_saved": totals["solved"] * MINUTES_PER_TICKET, "minutes_per_ticket": MINUTES_PER_TICKET,
        "ratings": {"up": ratings["up"], "down": ratings["down"]},
        "by_day": [{"date": d, "solved": per_day[d]["solved"], "escalated": per_day[d]["escalated"],
                    "open": per_day[d]["open"]} for d in span],
        "reasons": _rows(reasons), "topics": _rows(topics), "channels": _rows(channels),
        "languages": _rows(languages), "answered_by": _rows(answered_by),
        "unanswered": [{"question": q, "count": c} for q, c in unanswered.most_common(8)],
        "sample_conversations": samples,
    }


def _rows(counter: Counter) -> List[dict]:
    return [{"name": name, "count": count} for name, count in counter.most_common()]
