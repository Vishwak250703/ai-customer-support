"""
Channels that tell the team about an escalation. Each one is active once it is configured.
send() raises on failure; the handoff service retries and records the result.
"""
import html
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import List, Optional

import httpx

from app.config import settings
from app.services.settings_service import settings_service

REASONS = {
    "no_answer": "Bot didn't know the answer", "needs_human": "Needs a staff action",
    "customer_request": "Customer asked for a human", "angry_customer": "Angry customer",
    "safety": "SAFETY ISSUE", "legal": "Legal matter", "privacy_request": "Privacy request (GDPR)",
    "billing_problem": "Billing problem",
}


@dataclass
class Ticket:
    reference: str
    reason: str
    language: str
    channel: str
    customer: str
    contact: str
    order_number: str = ""
    transcript: List[dict] = field(default_factory=list)    # [{"role", "content"}]
    link: str = ""

    @property
    def title(self) -> str:
        return f"{self.reference}: {REASONS.get(self.reason, self.reason)}"

    def fields(self) -> List[tuple]:
        rows = [("Customer", self.customer or "Unknown"), ("Reply to", self.contact or "not given yet"),
                ("Order", self.order_number), ("Channel", self.channel), ("Language", self.language)]
        return [(k, v) for k, v in rows if v]

    def as_text(self) -> str:
        lines = [self.title, "", *(f"{k}: {v}" for k, v in self.fields()), "", "Conversation:"]
        lines += [f"{'Customer' if m['role'] == 'user' else 'Bot'}: {m['content']}" for m in self.transcript]
        if self.link:
            lines += ["", f"Open in dashboard: {self.link}"]
        return "\n".join(lines)


class SlackNotifier:
    name = "slack"

    def configured(self) -> bool:
        return bool(settings.SLACK_WEBHOOK_URL)

    def send(self, t: Ticket) -> None:
        resp = httpx.post(settings.SLACK_WEBHOOK_URL, json=self.payload(t), timeout=10)
        if resp.status_code >= 400:
            raise RuntimeError(f"Slack answered {resp.status_code}: {resp.text[:120]}")

    @staticmethod
    def payload(t: Ticket) -> dict:
        def esc(s: str) -> str:       # a customer must not be able to post <!channel> or fake links
            return html.escape(s, quote=False).replace("*", "∗").replace("`", "'")

        icon = ":rotating_light:" if t.reason in ("safety", "legal") else ":speech_balloon:"
        talk = "\n".join(f"> *{'Customer' if m['role'] == 'user' else 'Bot'}:* "
                         + esc(m["content"])[:400].replace("\n", "\n> ") for m in t.transcript[-6:])
        blocks = [
            {"type": "section", "text": {"type": "mrkdwn", "text": f"{icon} *{esc(t.title)}*"}},
            {"type": "section", "fields": [{"type": "mrkdwn", "text": f"*{k}*\n{esc(v)}"} for k, v in t.fields()]},
            {"type": "section", "text": {"type": "mrkdwn", "text": talk[:2900] or "_No messages_"}},
        ]
        if t.link:
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"<{t.link}|Open in dashboard>"}})
        return {"text": t.title, "blocks": blocks}


class EmailNotifier:
    """HTTP API if RESEND_API_KEY is set, otherwise SMTP."""
    name = "email"

    @staticmethod
    def recipient() -> str:
        return settings_service.get("alert_email") or settings.ALERT_EMAIL

    def configured(self) -> bool:
        return bool(self.recipient() and (settings.RESEND_API_KEY or (settings.SMTP_HOST and settings.SMTP_USER)))

    def send(self, t: Ticket) -> None:
        subject = f"[Support] {t.title}"
        reply_to = t.contact if "@" in t.contact else ""
        if settings.RESEND_API_KEY:
            body = {"from": settings.EMAIL_FROM or "onboarding@resend.dev", "to": [self.recipient()],
                    "subject": subject, "text": t.as_text()}
            if reply_to:
                body["reply_to"] = reply_to
            resp = httpx.post("https://api.resend.com/emails", json=body, timeout=10,
                              headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"})
            if resp.status_code >= 400:
                raise RuntimeError(f"Resend answered {resp.status_code}: {resp.text[:120]}")
            return
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, settings.EMAIL_FROM or settings.SMTP_USER, self.recipient()
        if reply_to:
            msg["Reply-To"] = reply_to       # the agent just hits "Reply"
        msg.set_content(t.as_text())
        smtp_class = smtplib.SMTP_SSL if settings.SMTP_PORT == 465 else smtplib.SMTP
        with smtp_class(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_PORT != 465:
                server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASS or "")
            server.send_message(msg)


class HelpdeskNotifier:
    """Creates a Zendesk or Freshdesk ticket and returns its id and link."""

    @property
    def name(self) -> str:
        return settings.HELPDESK_PROVIDER or "helpdesk"

    def configured(self) -> bool:
        return {
            "zendesk": all([settings.ZENDESK_SUBDOMAIN, settings.ZENDESK_EMAIL, settings.ZENDESK_API_TOKEN]),
            "freshdesk": all([settings.FRESHDESK_DOMAIN, settings.FRESHDESK_API_KEY]),
        }.get(settings.HELPDESK_PROVIDER or "", False)

    def send(self, t: Ticket) -> Optional[dict]:
        email = t.contact if "@" in t.contact else ""
        if settings.HELPDESK_PROVIDER == "zendesk":
            base = f"https://{settings.ZENDESK_SUBDOMAIN}.zendesk.com"
            ticket: dict = {"subject": t.title, "comment": {"body": t.as_text()},
                            "priority": "urgent" if t.reason == "safety" else "normal"}
            if email:
                ticket["requester"] = {"name": t.customer or email, "email": email}
            resp = httpx.post(f"{base}/api/v2/tickets.json", json={"ticket": ticket}, timeout=10,
                              auth=(f"{settings.ZENDESK_EMAIL}/token", settings.ZENDESK_API_TOKEN))
            resp.raise_for_status()
            tid = str(resp.json()["ticket"]["id"])
            return {"id": tid, "url": f"{base}/agent/tickets/{tid}", "provider": "zendesk"}
        base = f"https://{settings.FRESHDESK_DOMAIN}.freshdesk.com"
        body = {"subject": t.title, "description": html.escape(t.as_text()).replace("\n", "<br>"),
                "priority": 4 if t.reason == "safety" else 2, "status": 2,
                "email": email or "chat-visitor@example.com"}
        resp = httpx.post(f"{base}/api/v2/tickets", json=body, timeout=10, auth=(settings.FRESHDESK_API_KEY, "X"))
        resp.raise_for_status()
        tid = str(resp.json()["id"])
        return {"id": tid, "url": f"{base}/helpdesk/tickets/{tid}", "provider": "freshdesk"}


NOTIFIERS = [SlackNotifier(), EmailNotifier(), HelpdeskNotifier()]
