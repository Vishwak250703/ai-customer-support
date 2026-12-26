"""Every fixed text the bot sends, in German and English. No LLM writes these."""
from datetime import date
from typing import Optional

from app.shop import DAY_NAMES, Shop

TEXTS = {
    "greeting": {
        "de": "Hallo! Wobei kann ich dir helfen? Ich kenne mich mit Bestellungen, Versand, Rückgabe und unseren Produkten aus.",
        "en": "Hi! What can I help you with? I know about orders, shipping, returns and our products.",
    },
    "thanks": {"de": "Gern geschehen! Melde dich, wenn du noch etwas brauchst.",
               "en": "You're welcome! Let me know if you need anything else."},
    "refused": {
        "de": "Dabei kann ich leider nicht helfen. Ich beantworte Fragen zu {shop}: Bestellungen, Versand, Rückgabe und Produkte.",
        "en": "Sorry, I can't help with that. I answer questions about {shop}: orders, shipping, returns and products.",
    },
    "ask_order_both": {
        "de": "Gern, ich schaue nach. Bitte schick mir deine Bestellnummer (z. B. {example}) und die E-Mail-Adresse der Bestellung. Die E-Mail brauche ich, damit niemand Fremdes deine Bestellung sieht.",
        "en": "Sure, let me check. Please send me your order number (e.g. {example}) and the email address used for the order. I need the email so nobody else can see your order.",
    },
    "ask_order_email": {
        "de": "Danke! Welche E-Mail-Adresse hast du bei Bestellung {number} angegeben? Ich brauche sie zur Sicherheit.",
        "en": "Thanks! Which email address did you use for order {number}? I need it as a security check.",
    },
    "ask_order_number": {
        "de": "Danke! Wie lautet deine Bestellnummer? Sie steht in der Bestellbestätigung, z. B. {example}.",
        "en": "Thanks! What's your order number? You'll find it in the order confirmation, e.g. {example}.",
    },
    # Same text whether the order doesn't exist or the email is wrong: no guessing of valid numbers
    "order_not_found": {
        "de": "Zu dieser Kombination aus Bestellnummer und E-Mail-Adresse finde ich nichts. Bitte prüfe beides und schick es mir noch einmal.",
        "en": "I can't find an order with that number and email address. Please check both and send them again.",
    },
    "order_locked": {
        "de": "Ich kann hier keine weiteren Bestellungen prüfen. Schreib „Mensch“, dann gebe ich dein Anliegen an unser Team weiter.",
        "en": "I can't check any more orders here. Type \"human\" and I'll pass your request to our team.",
    },
    "closest_faq": {"de": "Das steht dazu in unserer FAQ unter „{question}“: {answer}",
                    "en": "This is what our FAQ says under \"{question}\": {answer}"},
    "too_long": {"de": "Deine Nachricht ist zu lang. Bitte kürze sie auf höchstens {limit} Zeichen.",
                 "en": "Your message is too long. Please shorten it to {limit} characters or fewer."},
    "session_limit": {"de": "Wir haben hier schon viel geschrieben. Bitte starte einen neuen Chat oder schreib an {email}.",
                      "en": "This chat has reached its limit. Please start a new one or email {email}."},
    "contact_saved": {
        "de": "Danke! Unser Team antwortet dir an {contact}. Deine Vorgangsnummer ist {ref}.",
        "en": "Thank you! Our team will reply to {contact}. Your reference is {ref}.",
    },
    "already_escalated": {
        "de": "Dein Anliegen liegt schon bei unserem Team (Vorgang {ref}). Ich habe deine Nachricht ergänzt.",
        "en": "Your request is already with our team (reference {ref}). I've added your message to it.",
    },
}

ESCALATION = {
    "no_answer": {"de": "Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter.",
                  "en": "I'm not sure about that, and I don't want to guess. I'll pass your question to our team."},
    "customer_request": {"de": "Klar, ich gebe dich an unser Team weiter.", "en": "Of course, I'll pass you on to our team."},
    "angry_customer": {"de": "Das tut mir leid. Darum soll sich ein Mensch kümmern, ich gebe es direkt an unser Team weiter.",
                       "en": "I'm sorry about this. A person should take care of it, so I'm passing it straight to our team."},
    "safety": {"de": "Bitte benutze das Produkt nicht weiter und trenne es vom Strom. Ist jemand verletzt, ruf den Notruf 112. Ich melde das sofort unserem Team.",
               "en": "Please stop using the product and unplug it. If anyone is hurt, call the emergency number 112. I'm reporting this to our team right away."},
    "legal": {"de": "Dazu darf ich nichts sagen. Ich gebe dein Anliegen direkt an die zuständige Person im Team weiter.",
              "en": "I can't comment on that. I'll pass your request directly to the right person on our team."},
    "privacy_request": {"de": "Anfragen zu deinen persönlichen Daten bearbeitet unser Team persönlich. Ich leite das weiter.",
                        "en": "Requests about your personal data are handled by a person on our team. I'll forward this."},
    "billing_problem": {"de": "Das muss sich jemand aus unserem Team genau ansehen. Ich gebe es weiter.",
                        "en": "Someone on our team needs to look at this closely. I'll pass it on."},
    "needs_human": {"de": "Das kann nur unser Team für dich erledigen. Ich gebe es weiter.",
                    "en": "Only our team can do that for you. I'll pass it on."},
}
URGENT = {"safety", "legal"}

_ASK_CONTACT = {"de": "An welche E-Mail-Adresse sollen wir antworten?", "en": "Which email address should we reply to?"}
_WHEN = {
    True: {"de": "Unser Team ist gerade da und antwortet dir an {contact}.", "en": "Our team is available now and will reply to {contact}."},
    False: {"de": "Unser Team ist {next} wieder da und antwortet dir dann an {contact}.",
            "en": "Our team is back {next} and will reply to {contact}."},
}

_STATUS = {
    "processing": {"de": "wird gerade vorbereitet und bald verschickt", "en": "is being prepared and will ship soon"},
    "shipped": {"de": "ist unterwegs", "en": "is on its way"},
    "delayed": {"de": "ist unterwegs, kommt aber leider später als geplant. Das tut uns leid",
                "en": "is on its way but running later than planned. We're sorry about that"},
    "delivered": {"de": "wurde zugestellt", "en": "has been delivered"},
    "cancelled": {"de": "wurde storniert. Es wird nichts verschickt", "en": "was cancelled. Nothing will be shipped"},
    "refunded": {"de": "wurde zurückgeschickt und erstattet", "en": "was returned and refunded"},
}


def say(key: str, lang: str, **values) -> str:
    return TEXTS[key][lang].format(**values)


def escalation(reason: str, lang: str, shop: Shop, contact: str) -> str:
    first = ESCALATION.get(reason, ESCALATION["needs_human"])[lang]
    if not contact:
        return f"{first} {_ASK_CONTACT[lang]}"
    is_open = shop.hours.is_open()
    return f"{first} " + _WHEN[is_open][lang].format(contact=contact, next=shop.hours.next_open(lang))


def format_day(iso: str, lang: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    day = DAY_NAMES[lang][d.weekday()]
    return f"{day}, {d.day:02d}.{d.month:02d}." if lang == "de" else f"{day}, {d.day} {d.strftime('%B')}"


def order_status(order: dict, lang: str) -> str:
    status = _STATUS.get(order["status"], {"de": f"hat den Status „{order['status']}“", "en": f"has the status \"{order['status']}\""})
    prefix = "Deine Bestellung" if lang == "de" else "Your order"
    parts = [f"{prefix} {order['order_number']} {status[lang]}."]
    eta = format_day(order.get("estimated_delivery", ""), lang)
    if eta and order["status"] in ("processing", "shipped", "delayed"):
        parts.append(f"Voraussichtliche Lieferung: {eta}" if lang == "de" else f"Expected delivery: {eta}.")
    if eta and order["status"] == "delivered":
        parts.append(f"Zugestellt am {eta}" if lang == "de" else f"Delivered on {eta}.")
    if order.get("tracking_number") and order["status"] in ("shipped", "delayed", "delivered"):
        label = "Sendungsnummer" if lang == "de" else "Tracking number"
        parts.append(f"{label} ({order['carrier']}): {order['tracking_number']}.")
    items = ", ".join(f"{i['qty']}× {i['name']}" for i in order.get("items", []))
    if items:
        parts.append(f"Inhalt: {items}." if lang == "de" else f"Items: {items}.")
    return " ".join(parts)


def order_facts(order: Optional[dict]) -> str:
    """Order data for the LLM. No name, email, phone or internal notes."""
    if not order:
        return ""
    items = ", ".join(f"{i['qty']}x {i['name']} ({i['price']:.2f} {order['currency']})" for i in order.get("items", []))
    return (f"Order {order['order_number']}: status {order['status']}, placed {order['placed_on']}, "
            f"expected delivery {order['estimated_delivery'] or 'unknown'}, items: {items}, "
            f"total {order['total_amount']:.2f} {order['currency']}")
