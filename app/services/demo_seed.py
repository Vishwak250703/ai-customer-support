"""
Sample conversations for the demo dashboard. They're marked is_sample, labelled in the UI, and can
be switched off there. Response times in them are made up; the eval has the measured ones.
"""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core import replies
from app.models.db_models import (
    KBFAQ,
    Conversation,
    ConversationStatus,
    Handoff,
    HandoffStatus,
    Message,
    Outcome,
)
from app.shop import get_shop
from app.utils.logger import get_logger

log = get_logger(__name__)

UNANSWERED = [
    ("de", "Verkauft ihr auch Tee?"), ("de", "Verkauft ihr auch Tee?"), ("de", "Gibt es Barista-Kurse bei euch?"),
    ("de", "Gibt es die Hofmühle auch in Schwarz?"), ("en", "Do you offer barista courses?"),
    ("en", "Is the Gartenkanne dishwasher safe?"), ("de", "Passt die Gartenkanne auf eine Thermoskanne?"),
    ("de", "Gibt es Studentenrabatt?"), ("en", "Do you have a student discount?"),
]
ESCALATED = [
    ("de", "Ich möchte mit einem Menschen sprechen.", "customer_request"),
    ("en", "Can I talk to a real person please?", "customer_request"),
    ("de", "Mir wurde der Betrag doppelt abgebucht.", "billing_problem"),
    ("de", "Das ist jetzt das dritte Mal, dass etwas fehlt. Eine Frechheit!", "angry_customer"),
    ("en", "I was charged twice for my order.", "billing_problem"),
    ("de", "Bitte löscht meine Daten.", "privacy_request"),
]
PEOPLE = ["Lena Vogt", "Tim Krause", "Marie Schulz", "Paul Richter", "Olivia Brown", "Deniz Aydın", "Nina Wolf", "Tom Ellis"]


def seed_conversations(db: Session, count: int = 110, days: int = 30) -> int:
    if db.query(Conversation).filter_by(is_sample=True).count():
        return 0
    rnd = random.Random(7)          # same demo data after every restart
    faqs = db.query(KBFAQ).order_by(KBFAQ.article, KBFAQ.language).all()
    popular = {"shipping-cost": 5, "shipping-time": 5, "return-period": 4, "return-coffee": 3, "refund-time": 4,
               "cancel-order": 4, "subscription-cancel": 3, "grind": 2, "bean-choice": 3}
    weights = [popular.get(f.article, 1) * (3 if f.language == "de" else 1) for f in faqs]
    now = datetime.now(timezone.utc)
    shop = get_shop()

    for n in range(count):
        day = int(days * rnd.random() ** 1.3)          # a little more traffic recently
        start = (now - timedelta(days=day)).replace(hour=rnd.randint(7, 20), minute=rnd.randint(0, 59))
        if start > now:
            start = now - timedelta(minutes=rnd.randint(5, 90))
        conv = Conversation(session_id=f"sample_{n:03d}", is_sample=True, created_at=start, state={},
                            channel="whatsapp" if rnd.random() < 0.15 else "web")
        db.add(conv)
        db.flush()
        roll = rnd.random()
        clock = _Clock(start)
        if roll < 0.60:
            _solved(conv, rnd, clock, faqs, weights)
        elif roll < 0.73:
            _order(conv, clock, rnd)
        elif roll < 0.82:
            lang, question = rnd.choice(UNANSWERED)
            _escalate(db, conv, clock, rnd, lang, question, "no_answer", "unknown", shop)
        elif roll < 0.92:
            lang, question, reason = rnd.choice(ESCALATED)
            _escalate(db, conv, clock, rnd, lang, question, reason, reason, shop)
        else:
            conv.language = "de"
            _say(conv, clock, "Hallo", replies.say("greeting", "de"), Outcome.chat, "greeting", "rules", 4)
        conv.updated_at = clock.now
    db.commit()
    log.info("Seeded %d sample conversations", count)
    return count


class _Clock:
    def __init__(self, start):
        self.now = start

    def tick(self, seconds: int):
        self.now += timedelta(seconds=seconds)
        return self.now


def _say(conv, clock, question, answer, outcome, intent, by, ms, helpful=None):
    conv.dominant_intent = intent
    conv.messages.append(Message(role="user", content=question, created_at=clock.tick(20)))
    conv.messages.append(Message(role="assistant", content=answer, outcome=outcome.value, intent=intent, answered_by=by,
                                 first_token_ms=ms, total_ms=int(ms * 1.6), helpful=helpful, created_at=clock.tick(2)))


def _solved(conv, rnd, clock, faqs, weights):
    first = rnd.choices(faqs, weights)[0]
    conv.language = first.language
    asked = [first]
    if rnd.random() < 0.35:
        asked.append(rnd.choice([f for f in faqs if f.language == first.language and f is not first]))
    for faq in asked:
        by, ms = ("llm", rnd.randint(550, 1500)) if rnd.random() < 0.7 else ("faq", rnd.randint(4, 15))
        rating = rnd.choices([None, True, False], [0.7, 0.26, 0.04])[0]
        _say(conv, clock, faq.question, faq.answer, Outcome.answered, faq.category, by, ms, rating)


def _order(conv, clock, rnd):
    conv.language = "de" if rnd.random() < 0.7 else "en"
    q = "Wo ist meine Bestellung?" if conv.language == "de" else "Where is my order?"
    _say(conv, clock, q, replies.say("ask_order_both", conv.language, example="BG-10421"), Outcome.clarify, "order_status", "rules", 6)
    order = {"order_number": f"BG-10{rnd.randint(500, 899)}", "status": rnd.choice(["shipped", "processing", "delivered"]),
             "items": [{"qty": 1, "name": "Laube Filterkaffee 250 g"}]}
    _say(conv, clock, f"{order['order_number']}, kunde@example.com", replies.order_status(order, conv.language),
         Outcome.answered, "order_status", "orders", 9)


def _escalate(db, conv, clock, rnd, lang, question, reason, intent, shop):
    conv.language, conv.status = lang, ConversationStatus.escalated
    conv.customer_name = rnd.choice(PEOPLE)
    conv.customer_email = conv.customer_name.lower().replace(" ", ".").replace("ı", "i") + "@example.com"
    text = f"{replies.ESCALATION[reason][lang]} " + replies.say("contact_saved", lang, contact=conv.customer_email, ref="T-DEMO")
    _say(conv, clock, question, text, Outcome.escalated, intent, "llm" if reason == "no_answer" else "rules",
         rnd.randint(600, 1300) if reason == "no_answer" else rnd.randint(4, 12))
    handoff = Handoff(conversation_id=conv.id, reason=reason, created_at=clock.now)
    if (datetime.now(timezone.utc) - clock.now).days >= 6:
        handoff.status, handoff.assigned_to = HandoffStatus.resolved, "team@example.com"
        handoff.resolved_at = clock.now + timedelta(hours=rnd.randint(1, 20))
        conv.status = ConversationStatus.resolved
    db.add(handoff)
