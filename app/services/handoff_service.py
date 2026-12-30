"""
Escalation to a human.

The team is notified once we know how to reach the customer. Without that, an alert is noise nobody
can act on, so the handoff waits as "awaiting_contact" and the chat asks for an email address.
Safety and legal cases are the exception: they are sent immediately.
"""
import threading
import time
from datetime import datetime, timezone
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app import database
from app.config import settings
from app.core.replies import URGENT
from app.models.db_models import (
    Conversation,
    ConversationStatus,
    Handoff,
    HandoffStatus,
    NotificationDelivery,
)
from app.services import notifiers
from app.services.notifiers import Ticket
from app.utils.logger import get_logger
from app.utils.rate_limiter import rate_limiter

log = get_logger(__name__)

RETRY_WAIT = (0, 2, 8)      # seconds before attempts 1, 2 and 3
MAX_ALERTS_PER_HOUR = 60    # a public chat must not be able to flood the team. Urgent alerts always go out


class HandoffService:
    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def open(self, db: Session, conv: Conversation, reason: str) -> Tuple[Handoff, bool]:
        """Returns (handoff, is_new). One open handoff per conversation, no duplicates."""
        has_contact = bool(conv.customer_email or conv.customer_phone)
        current = next((h for h in conv.handoffs if h.status in HandoffStatus.OPEN), None)
        if current:
            if reason in URGENT and current.reason not in URGENT:
                current.reason = reason
                self._forget_deliveries(db, current)      # alert the team again, now as urgent
            if has_contact and current.status == HandoffStatus.awaiting_contact:
                current.status = HandoffStatus.pending
            db.commit()
            return current, False
        handoff = Handoff(conversation_id=conv.id, reason=reason,
                          status=HandoffStatus.pending if has_contact else HandoffStatus.awaiting_contact)
        db.add(handoff)
        conv.status = ConversationStatus.escalated
        db.commit()
        db.refresh(conv)
        return handoff, True

    def awaiting_contact(self, conv: Conversation) -> Optional[Handoff]:
        return next((h for h in conv.handoffs if h.status == HandoffStatus.awaiting_contact), None)

    def needs_contact(self, handoff: Handoff) -> bool:
        return handoff.status == HandoffStatus.awaiting_contact

    def add_contact(self, db: Session, handoff: Handoff, email: str, name: str = "") -> None:
        conv = handoff.conversation
        conv.customer_email = email.lower()
        conv.customer_name = name or conv.customer_name
        handoff.status = HandoffStatus.pending
        self._forget_deliveries(db, handoff)              # urgent alerts went out without a contact
        db.commit()
        self.notify(db, handoff)

    def resolve(self, db: Session, handoff_id: str, notes: str, by: str) -> bool:
        handoff = db.get(Handoff, handoff_id)
        if not handoff:
            return False
        handoff.status, handoff.notes, handoff.assigned_to = HandoffStatus.resolved, notes, by
        handoff.resolved_at = datetime.now(timezone.utc)
        handoff.conversation.status = ConversationStatus.resolved
        db.commit()
        return True

    # ── Notifications ─────────────────────────────────────────────────────────

    def ticket(self, handoff: Handoff) -> Ticket:
        conv = handoff.conversation
        base = settings.PUBLIC_URL.rstrip("/")
        return Ticket(
            reference=handoff.reference, reason=handoff.reason, language=conv.language, channel=conv.channel,
            customer=conv.customer_name or "", contact=conv.customer_email or conv.customer_phone or "",
            order_number=(conv.state or {}).get("verified", ""),
            transcript=[{"role": m.role, "content": m.content} for m in conv.messages[-12:]],
            link=f"{base}/admin/conversations/{conv.id}" if base else "",
        )

    def notify(self, db: Session, handoff: Handoff, retry: bool = False) -> None:
        """Queues every configured channel that hasn't been alerted yet, then sends in background."""
        if handoff.conversation.is_sample:
            return
        if handoff.status == HandoffStatus.awaiting_contact and handoff.reason not in URGENT:
            return
        flooded = handoff.reason not in URGENT and not retry and not rate_limiter.allow("alerts", MAX_ALERTS_PER_HOUR, 3600)
        queued = []
        for notifier in notifiers.NOTIFIERS:
            if not notifier.configured():
                continue
            row = next((d for d in handoff.deliveries if d.channel == notifier.name), None)
            if row and not (retry and row.status == "failed"):
                continue
            if not row:
                row = NotificationDelivery(handoff_id=handoff.id, channel=notifier.name)
                db.add(row)
            row.status, row.error = ("failed", "hourly alert limit reached") if flooded else ("pending", "")
            db.commit()
            if flooded:
                continue
            queued.append((notifier, row.id))
        if queued:
            db.refresh(handoff)
            self._run_in_background(queued, self.ticket(handoff), handoff.id)

    def _run_in_background(self, queued, ticket: Ticket, handoff_id: str) -> None:
        for notifier, delivery_id in queued:
            threading.Thread(target=self._deliver, args=(notifier, delivery_id, ticket, handoff_id), daemon=True).start()

    def _deliver(self, notifier, delivery_id: str, ticket: Ticket, handoff_id: str) -> None:
        error, result = "", None
        for attempt, wait in enumerate(RETRY_WAIT, 1):
            time.sleep(wait)
            try:
                result = notifier.send(ticket)
                error = ""
                break
            except Exception as e:
                # Only the type and status: exception texts can contain the webhook URL
                error = str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__
                log.warning("%s alert for %s failed (attempt %d): %s", notifier.name, ticket.reference, attempt, error)
        with database.SessionLocal() as db:
            row = db.get(NotificationDelivery, delivery_id)
            if not row:
                return
            row.status, row.error, row.attempts = ("failed" if error else "sent"), error, (row.attempts or 0) + attempt
            if isinstance(result, dict):
                handoff = db.get(Handoff, handoff_id)
                handoff.external_ticket_id, handoff.external_ticket_url = result["id"], result["url"]
                handoff.helpdesk_provider = result["provider"]
            db.commit()

    def _forget_deliveries(self, db: Session, handoff: Handoff) -> None:
        for d in list(handoff.deliveries):
            if d.channel in ("slack", "email"):           # a helpdesk ticket must not be duplicated
                handoff.deliveries.remove(d)


handoff_service = HandoffService()
