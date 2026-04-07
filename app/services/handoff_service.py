"""
Human handoff service — creates a Handoff record, updates conversation status,
and sends an email alert in a background thread (non-blocking).
"""
import smtplib
import threading
from email.mime.text import MIMEText
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.db_models import Handoff, Conversation, ConversationStatus
from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)

HANDOFF_MESSAGES = {
    "en": (
        "I'm connecting you with a human support agent now. "
        "Please hold on — someone will be with you shortly. "
        "You can also reach us at {email}."
    ),
    "es": (
        "Le estoy conectando con un agente humano. "
        "Por favor espere — alguien le atenderá en breve."
    ),
    "fr": (
        "Je vous mets en relation avec un agent humain. "
        "Veuillez patienter — quelqu'un vous répondra bientôt."
    ),
    "ar": (
        "جارٍ توصيلك بوكيل دعم بشري. يرجى الانتظار قليلاً."
    ),
}

AFTER_HOURS_MESSAGES = {
    "en": (
        "Our support team is currently offline (business hours: "
        "{start}:00–{end}:00 {tz}). "
        "I've logged your request and an agent will follow up {next_open}."
    ),
    "es": (
        "Nuestro equipo no está disponible ahora. "
        "Hemos registrado su solicitud y un agente le responderá pronto."
    ),
}


def _fmt_handoff_msg(language: str) -> str:
    template = HANDOFF_MESSAGES.get(language, HANDOFF_MESSAGES["en"])
    return template.format(email=settings.ALERT_EMAIL or "support@example.com")


def _fmt_after_hours_msg(language: str, next_open: str) -> str:
    template = AFTER_HOURS_MESSAGES.get(language, AFTER_HOURS_MESSAGES["en"])
    return template.format(
        start=settings.BUSINESS_HOURS_START,
        end=settings.BUSINESS_HOURS_END,
        tz=settings.BUSINESS_TIMEZONE,
        next_open=next_open,
    )


class HandoffService:
    def create_handoff(
        self,
        db: Session,
        session_id: str,
        reason: str = "low_confidence",
        language: str = "en",
        is_business_hours: bool = True,
        next_open: str = "soon",
    ) -> dict:
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if not conv:
            return {"message": _fmt_handoff_msg(language), "handoff_id": None}

        # Don't create duplicate pending handoffs
        existing = next(
            (h for h in conv.handoffs if h.status == "pending"), None
        )
        if not existing:
            handoff = Handoff(conversation_id=conv.id, reason=reason)
            db.add(handoff)
            conv.status = ConversationStatus.escalated
            db.commit()
            db.refresh(handoff)
            handoff_id = handoff.id
            # Fire email alert in background — does NOT block the response
            self._send_alert_async(
                session_id=conv.session_id,
                channel=str(conv.channel),
                customer_name=conv.customer_name or "",
                customer_phone=conv.customer_phone or "",
                reason=reason,
            )
            # Create external helpdesk ticket in background (if configured)
            from app.services.helpdesk_service import helpdesk_service
            helpdesk_service.create_ticket_async(
                handoff_id=handoff_id,
                session_id=conv.session_id,
                customer_name=conv.customer_name or "",
                customer_phone=conv.customer_phone or "",
                reason=reason,
                channel=str(conv.channel),
            )
        else:
            handoff_id = existing.id

        if is_business_hours:
            msg = _fmt_handoff_msg(language)
        else:
            msg = _fmt_after_hours_msg(language, next_open)

        return {
            "message": msg,
            "handoff_id": handoff_id,
            "requires_handoff": True,
        }

    def resolve_handoff(
        self, db: Session, handoff_id: str, notes: str = "", assigned_to: str = ""
    ) -> bool:
        handoff = db.query(Handoff).filter_by(id=handoff_id).first()
        if not handoff:
            return False
        handoff.status = "resolved"
        handoff.notes = notes
        handoff.assigned_to = assigned_to
        handoff.resolved_at = datetime.now(timezone.utc)
        handoff.conversation.status = ConversationStatus.resolved
        db.commit()
        return True

    # ── Email alert ───────────────────────────────────────────────────────────

    def _send_alert_async(
        self,
        session_id: str,
        channel: str,
        customer_name: str,
        customer_phone: str,
        reason: str,
    ) -> None:
        """Send email alert in a daemon thread so it never blocks the response."""
        t = threading.Thread(
            target=self._send_alert,
            args=(session_id, channel, customer_name, customer_phone, reason),
            daemon=True,
        )
        t.start()

    def _send_alert(
        self,
        session_id: str,
        channel: str,
        customer_name: str,
        customer_phone: str,
        reason: str,
    ) -> None:
        if not all([settings.SMTP_HOST, settings.SMTP_USER, settings.ALERT_EMAIL]):
            return
        try:
            body = (
                f"Human handoff requested\n\n"
                f"Session : {session_id}\n"
                f"Channel : {channel}\n"
                f"Customer: {customer_name or 'Unknown'}\n"
                f"Phone   : {customer_phone or 'N/A'}\n"
                f"Reason  : {reason}\n"
            )
            msg = MIMEText(body)
            msg["Subject"] = f"[Support] Handoff — {session_id[:8]}"
            msg["From"] = settings.SMTP_USER
            msg["To"] = settings.ALERT_EMAIL

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASS)
                server.sendmail(settings.SMTP_USER, settings.ALERT_EMAIL, msg.as_string())

            log.info("Handoff alert sent to %s", settings.ALERT_EMAIL)
        except Exception as e:
            log.warning("Email alert failed: %s", e)


handoff_service = HandoffService()
