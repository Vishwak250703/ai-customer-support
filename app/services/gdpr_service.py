"""
GDPR compliance service.
- export_customer_data(): returns all data associated with a customer identifier
- anonymize_customer(): replaces PII with placeholders and records the deletion request
- log_audit(): records admin actions in the audit log
- get_audit_log() / get_deletion_requests(): query helpers
"""
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.utils.logger import get_logger

log = get_logger(__name__)

_ANON_NAME = "[DELETED]"
_ANON_PHONE = "[DELETED]"
_ANON_EMAIL = "[DELETED]"
_ANON_CONTENT = "[Content removed per GDPR request]"


class GDPRService:

    # ── Export ────────────────────────────────────────────────────────────────

    def export_customer_data(
        self,
        identifier: str,
        identifier_type: str,   # phone | session_id | email
        db: Session,
    ) -> dict:
        """Collect all data associated with a customer identifier as a JSON-serialisable dict."""
        from app.models.db_models import Conversation, Message, Order

        conversations = self._get_conversations(identifier, identifier_type, db)
        conv_ids = [c.id for c in conversations]

        messages = []
        if conv_ids:
            messages = (
                db.query(Message)
                .filter(Message.conversation_id.in_(conv_ids))
                .order_by(Message.created_at)
                .all()
            )

        orders = self._get_orders(identifier, identifier_type, db)

        return {
            "identifier": identifier,
            "identifier_type": identifier_type,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "conversations": [
                {
                    "session_id": c.session_id,
                    "channel": str(c.channel),
                    "status": str(c.status),
                    "customer_name": c.customer_name,
                    "customer_phone": c.customer_phone,
                    "language": c.language,
                    "sentiment_score": c.sentiment_score,
                    "dominant_intent": c.dominant_intent,
                    "created_at": c.created_at.isoformat(),
                    "updated_at": c.updated_at.isoformat(),
                }
                for c in conversations
            ],
            "messages": [
                {
                    "conversation_session_id": next(
                        (c.session_id for c in conversations if c.id == m.conversation_id), ""
                    ),
                    "role": str(m.role),
                    "content": m.content,
                    "intent": m.intent,
                    "created_at": m.created_at.isoformat(),
                }
                for m in messages
            ],
            "orders": [
                {
                    "order_number": o.order_number,
                    "status": o.status,
                    "customer_name": o.customer_name,
                    "customer_email": o.customer_email,
                    "customer_phone": o.customer_phone,
                    "total_amount": o.total_amount,
                    "currency": o.currency,
                    "tracking_number": o.tracking_number,
                    "created_at": o.created_at.isoformat(),
                }
                for o in orders
            ],
        }

    # ── Anonymise ─────────────────────────────────────────────────────────────

    def anonymize_customer(
        self,
        identifier: str,
        identifier_type: str,
        requested_by: str,
        db: Session,
    ) -> dict:
        """
        Anonymise all PII for the given customer:
        - Conversations: customer_name, customer_phone → [DELETED]
        - User messages: content → [Content removed per GDPR request]
        - Orders: customer_name, customer_phone, customer_email → [DELETED]
        Records a DataDeletionRequest and returns counts.
        """
        from app.models.db_models import DataDeletionRequest

        conversations = self._get_conversations(identifier, identifier_type, db)
        conv_count = len(conversations)
        msg_count = 0

        for conv in conversations:
            conv.customer_name = _ANON_NAME
            conv.customer_phone = _ANON_PHONE
            for msg in conv.messages:
                if str(msg.role) == "user":
                    msg.content = _ANON_CONTENT
                    msg_count += 1

        orders = self._get_orders(identifier, identifier_type, db)
        order_count = len(orders)
        for o in orders:
            o.customer_name = _ANON_NAME
            o.customer_phone = _ANON_PHONE
            o.customer_email = _ANON_EMAIL

        deletion = DataDeletionRequest(
            customer_identifier=identifier,
            identifier_type=identifier_type,
            requested_by=requested_by,
            status="completed",
            conversations_anonymized=conv_count,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(deletion)
        db.commit()

        log.info(
            "GDPR anonymize: %s=%s — %d convs, %d msgs, %d orders",
            identifier_type, identifier, conv_count, msg_count, order_count,
        )
        return {
            "conversations_anonymized": conv_count,
            "messages_anonymized": msg_count,
            "orders_anonymized": order_count,
        }

    # ── Audit log ─────────────────────────────────────────────────────────────

    def log_audit(
        self,
        db: Session,
        admin_id: str,
        action: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        detail: str = "",
    ) -> None:
        from app.models.db_models import AuditLog
        entry = AuditLog(
            admin_id=admin_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail=detail,
        )
        db.add(entry)
        db.commit()

    def get_audit_log(self, db: Session, limit: int = 100, offset: int = 0):
        from app.models.db_models import AuditLog
        return (
            db.query(AuditLog)
            .order_by(desc(AuditLog.created_at))
            .offset(offset)
            .limit(limit)
            .all()
        )

    def get_deletion_requests(self, db: Session, limit: int = 50):
        from app.models.db_models import DataDeletionRequest
        return (
            db.query(DataDeletionRequest)
            .order_by(desc(DataDeletionRequest.created_at))
            .limit(limit)
            .all()
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _get_conversations(self, identifier: str, identifier_type: str, db: Session):
        from app.models.db_models import Conversation
        if identifier_type == "phone":
            return (
                db.query(Conversation)
                .filter(Conversation.customer_phone == identifier)
                .all()
            )
        elif identifier_type == "session_id":
            c = db.query(Conversation).filter_by(session_id=identifier).first()
            return [c] if c else []
        # email — no email field on Conversation, return empty
        return []

    def _get_orders(self, identifier: str, identifier_type: str, db: Session):
        from app.models.db_models import Order
        if identifier_type == "email":
            return db.query(Order).filter_by(customer_email=identifier).all()
        elif identifier_type == "phone":
            return db.query(Order).filter_by(customer_phone=identifier).all()
        return []


gdpr_service = GDPRService()
