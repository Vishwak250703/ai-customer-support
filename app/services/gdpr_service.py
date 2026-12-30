"""
GDPR: access (Art. 15), erasure (Art. 17) and automatic deletion after the retention period.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models.db_models import AuditLog, Conversation, DataDeletionRequest, Order
from app.utils.logger import get_logger

log = get_logger(__name__)

DELETED = "[DELETED]"
REMOVED = "[Content removed per GDPR request]"


def mask(identifier: str) -> str:
    """'an***om'. The proof of deletion must not store the deleted identifier again."""
    return f"{identifier[:2]}***{identifier[-2:]}" if len(identifier) > 6 else "***"


class GDPRService:
    def export_customer_data(self, identifier: str, identifier_type: str, db: Session) -> dict:
        conversations = self._conversations(identifier, identifier_type, db)
        return {
            "identifier": identifier, "identifier_type": identifier_type,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "conversations": [{
                "session_id": c.session_id, "channel": c.channel, "status": c.status, "language": c.language,
                "customer_name": c.customer_name, "customer_phone": c.customer_phone, "customer_email": c.customer_email,
                "created_at": c.created_at.isoformat(),
                "messages": [{"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}
                             for m in c.messages],
                "handoffs": [{"reference": h.reference, "reason": h.reason, "status": h.status, "notes": h.notes}
                             for h in c.handoffs],
            } for c in conversations],
            "orders": [{
                "order_number": o.order_number, "status": o.status, "customer_name": o.customer_name,
                "customer_email": o.customer_email, "customer_phone": o.customer_phone, "items": o.items,
                "total_amount": o.total_amount, "currency": o.currency, "tracking_number": o.tracking_number,
                "created_at": o.created_at.isoformat(),
            } for o in self._orders(identifier, identifier_type, db)],
        }

    def anonymize_customer(self, identifier: str, identifier_type: str, requested_by: str, db: Session) -> dict:
        """Overwrites personal data in place, so the statistics stay correct."""
        conversations = self._conversations(identifier, identifier_type, db)
        orders = self._orders(identifier, identifier_type, db)
        messages = 0
        for conv in conversations:
            conv.customer_name = conv.customer_phone = conv.customer_email = DELETED
            conv.state = {}
            conv.session_id = f"deleted_{conv.id}"      # contains the phone number on WhatsApp
            for m in conv.messages:                     # bot messages too: they repeat emails and orders
                m.content = REMOVED
                messages += 1
            for h in conv.handoffs:
                h.notes = ""
        for o in orders:
            o.customer_name = o.customer_phone = o.customer_email = DELETED
        db.add(DataDeletionRequest(
            customer_identifier=mask(identifier), identifier_type=identifier_type, requested_by=requested_by,
            status="completed", conversations_anonymized=len(conversations), completed_at=datetime.now(timezone.utc)))
        db.commit()
        return {"conversations_anonymized": len(conversations), "messages_anonymized": messages,
                "orders_anonymized": len(orders)}

    def delete_expired(self, db: Session, days: int) -> int:
        """Deletes conversations that haven't been touched for `days` days. Runs daily."""
        limit = datetime.now(timezone.utc) - timedelta(days=days)
        expired = db.query(Conversation).filter(Conversation.updated_at < limit).all()
        for conv in expired:
            db.delete(conv)
        db.commit()
        if expired:
            log.info("Retention: deleted %d conversations older than %d days", len(expired), days)
        return len(expired)

    # ── Audit log ─────────────────────────────────────────────────────────────

    def log_audit(self, db: Session, admin_id: str, action: str, resource_type: Optional[str] = None,
                  resource_id: Optional[str] = None, detail: str = "") -> None:
        db.add(AuditLog(admin_id=admin_id, action=action, resource_type=resource_type,
                        resource_id=resource_id, detail=detail))
        db.commit()

    def get_audit_log(self, db: Session, limit: int = 100, offset: int = 0):
        return db.query(AuditLog).order_by(desc(AuditLog.created_at)).offset(offset).limit(limit).all()

    def get_deletion_requests(self, db: Session, limit: int = 50):
        return db.query(DataDeletionRequest).order_by(desc(DataDeletionRequest.created_at)).limit(limit).all()

    # ── Lookup ────────────────────────────────────────────────────────────────

    def _conversations(self, identifier: str, kind: str, db: Session):
        q = db.query(Conversation)
        if kind == "phone":
            return q.filter(Conversation.customer_phone == identifier).all()
        if kind == "email":
            return q.filter(func.lower(Conversation.customer_email) == identifier.lower()).all()
        return q.filter(Conversation.session_id == identifier).all()

    def _orders(self, identifier: str, kind: str, db: Session):
        q = db.query(Order)
        if kind == "email":
            return q.filter(func.lower(Order.customer_email) == identifier.lower()).all()
        if kind == "phone":
            return q.filter(Order.customer_phone == identifier).all()
        return []


gdpr_service = GDPRService()
