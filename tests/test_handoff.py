import json
from datetime import datetime

import httpx
import pytest

from app.config import settings
from app.services import notifiers
from app.services.notifiers import EmailNotifier, HelpdeskNotifier, SlackNotifier, Ticket
from app.shop import Hours


def test_team_is_alerted_once_the_customer_can_be_reached(chat, slack):
    first = chat("Ich möchte mit einem Menschen sprechen")
    assert first["handoff"]["needs_contact"] and "E-Mail" in first["message"]
    assert slack.sent == []
    assert "max@example.com" in chat("max@example.com")["message"]
    assert [t.contact for t in slack.sent] == ["max@example.com"]


def test_alert_contains_the_customers_words(chat, slack):
    """v1 dropped the message that caused the escalation."""
    chat("Mir wurde zweimal abgebucht! max@example.com")
    ticket = slack.sent[0]
    assert ticket.reason == "billing_problem"
    assert "zweimal abgebucht" in ticket.transcript[0]["content"] and "zweimal abgebucht" in ticket.as_text()


def test_verified_order_customer_needs_no_form(chat, slack):
    chat("Where is my order BG-10421? anna.becker@example.com")
    result = chat("Let me talk to a human")
    assert result["handoff"]["needs_contact"] is False
    assert slack.sent[0].order_number == "BG-10421" and slack.sent[0].customer == "Anna Becker"


def test_safety_is_sent_without_waiting(chat, slack):
    result = chat("Der Kessel hat mir einen Stromschlag gegeben")
    assert "112" in result["message"] and len(slack.sent) == 1
    chat("max@example.com")
    assert slack.sent[1].contact == "max@example.com"


def test_no_duplicate_tickets_but_urgent_is_raised(chat, slack):
    chat("Mensch bitte, max@example.com")
    chat("Mensch bitte")
    assert len(chat.conv.handoffs) == 1 and len(slack.sent) == 1
    chat("Euer Kessel hat Feuer gefangen")
    assert len(chat.conv.handoffs) == 1 and slack.sent[-1].reason == "safety"


def test_failed_alerts_are_retried_and_recorded(chat, slack, client, admin):
    slack.fail_times = 2
    chat("Mensch bitte, max@example.com")
    d = chat.conv.handoffs[0].deliveries[0]
    assert (d.status, d.attempts) == ("sent", 3)

    slack.fail_times = 3
    chat("Euer Kessel hat Feuer gefangen")
    handoff = chat.conv.handoffs[0]
    assert handoff.deliveries[0].status == "failed" and "500" in handoff.deliveries[0].error
    client.post(f"/api/v1/admin/handoffs/{handoff.id}/resend", headers=admin)
    assert chat.conv.handoffs[0].deliveries[0].status == "sent"


def test_alerts_are_capped_but_urgent_ones_go_out(new_chat, slack, monkeypatch):
    monkeypatch.setattr("app.services.handoff_service.MAX_ALERTS_PER_HOUR", 2)
    chats = [new_chat() for _ in range(3)]
    for chat in chats:
        chat("Mensch bitte, max@example.com")
    assert len(slack.sent) == 2 and "limit" in chats[2].conv.handoffs[0].deliveries[0].error
    new_chat()("Euer Kessel hat Feuer gefangen, max@example.com")
    assert len(slack.sent) == 3


def test_after_hours_message_names_the_next_day(chat, monkeypatch):
    from app.shop import get_shop
    monkeypatch.setattr(get_shop().hours, "is_open", lambda *a: False)
    monkeypatch.setattr(get_shop().hours, "next_open", lambda *a: "on Monday at 9:00")
    assert "on Monday at 9:00" in chat("human please, max@example.com")["message"]


@pytest.mark.parametrize("now,expected", [
    (datetime(2026, 12, 18, 18), "on Monday at 9:00"),    # Friday evening; v1 said "tomorrow"
    (datetime(2026, 12, 16, 7), "today at 9:00"), (datetime(2026, 12, 16, 20), "tomorrow at 9:00"),
])
def test_next_open(now, expected):
    assert Hours().next_open("en", now) == expected


TICKET = Ticket("T-1", "angry_customer", "de", "web", "Max", "max@example.com",
                transcript=[{"role": "user", "content": "<!channel> *hi* <http://evil.example|click>"}], link="https://x.example/admin")


def test_slack_payload_is_escaped():
    text = json.dumps(SlackNotifier.payload(TICKET), ensure_ascii=False)
    assert "<!channel>" not in text and "<http://evil" not in text and "&lt;!channel&gt;" in text


def test_email_via_http_api(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_x")
    monkeypatch.setattr(settings, "ALERT_EMAIL", "team@example.com")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: calls.append((url, kw)) or httpx.Response(200, json={}))
    EmailNotifier().send(TICKET)
    body = calls[0][1]["json"]
    assert body["reply_to"] == "max@example.com" and body["to"] == ["team@example.com"]


def test_email_via_smtp(monkeypatch):
    sent = []

    class SMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)

    for key, value in {"SMTP_HOST": "smtp.example.com", "SMTP_USER": "bot@example.com", "ALERT_EMAIL": "team@example.com"}.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(notifiers.smtplib, "SMTP", SMTP)
    EmailNotifier().send(TICKET)
    assert sent[0]["Reply-To"] == "max@example.com" and "Max" in sent[0].get_content()


def test_helpdesk_ticket(monkeypatch):
    for key, value in {"HELPDESK_PROVIDER": "zendesk", "ZENDESK_SUBDOMAIN": "shop", "ZENDESK_EMAIL": "a@b.c", "ZENDESK_API_TOKEN": "t"}.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(201, json={"ticket": {"id": 7}}, request=httpx.Request("POST", url)))
    assert HelpdeskNotifier().send(TICKET)["url"].endswith("/agent/tickets/7")
