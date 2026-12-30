import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# Plain strings are stored in the database. v1 stored enums and compared str(role) == "user",
# which is "MessageRole.user" in Python, so the GDPR delete silently matched nothing.

class ConversationStatus:
    active, escalated, resolved, closed = "active", "escalated", "resolved", "closed"
    ALL = {active, escalated, resolved, closed}


class HandoffStatus:
    awaiting_contact = "awaiting_contact"   # we can't reply to this customer yet
    pending, assigned, resolved = "pending", "assigned", "resolved"
    OPEN = {awaiting_contact, pending, assigned}


class Outcome(str, enum.Enum):
    """What happened to one customer message. Every metric is derived from this."""
    answered = "answered"
    clarify = "clarify"        # bot asked for missing information
    refused = "refused"        # out of scope or manipulation attempt
    escalated = "escalated"
    chat = "chat"              # greeting, thanks
    blocked = "blocked"        # rate limit or message too long


class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, default="")
    role = Column(String, default="agent")  # admin | agent
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=now_utc)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, unique=True, nullable=False, index=True)
    channel = Column(String, default="web")
    status = Column(String, default=ConversationStatus.active)
    language = Column(String, default="de")
    dominant_intent = Column(String, default="general")
    customer_name = Column(String, default="")
    customer_phone = Column(String, default="")
    customer_email = Column(String, default="")
    state = Column(JSON, default=dict)           # order lookup progress, verified order
    is_sample = Column(Boolean, default=False)   # seeded demo data, always labelled in the UI
    created_at = Column(DateTime(timezone=True), default=now_utc, index=True)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan",
                            order_by="Message.created_at")
    handoffs = relationship("Handoff", back_populates="conversation", cascade="all, delete-orphan",
                            order_by="Handoff.created_at")


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=_uuid)
    conversation_id = Column(String, ForeignKey("conversations.id", ondelete="CASCADE"),
                             nullable=False, index=True)
    role = Column(String, nullable=False)        # user | assistant
    content = Column(Text, nullable=False)
    intent = Column(String, default="general")
    outcome = Column(String, nullable=True)      # assistant messages only, see Outcome
    answered_by = Column(String, nullable=True)  # rules | orders | faq | llm | faq_fallback
    model = Column(String, nullable=True)
    sources = Column(JSON, default=list)
    first_token_ms = Column(Integer, nullable=True)
    total_ms = Column(Integer, nullable=True)
    helpful = Column(Boolean, nullable=True)     # customer feedback
    created_at = Column(DateTime(timezone=True), default=now_utc)

    conversation = relationship("Conversation", back_populates="messages")


class Handoff(Base):
    __tablename__ = "handoffs"

    id = Column(String, primary_key=True, default=_uuid)
    conversation_id = Column(String, ForeignKey("conversations.id", ondelete="CASCADE"),
                             nullable=False, index=True)
    reason = Column(String, default="no_answer")
    status = Column(String, default=HandoffStatus.pending)
    assigned_to = Column(String, nullable=True)
    notes = Column(Text, default="")
    external_ticket_id = Column(String, nullable=True)
    external_ticket_url = Column(String, nullable=True)
    helpdesk_provider = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    conversation = relationship("Conversation", back_populates="handoffs")
    deliveries = relationship("NotificationDelivery", back_populates="handoff",
                              cascade="all, delete-orphan")

    @property
    def reference(self) -> str:
        return f"T-{self.id[:6].upper()}"


class NotificationDelivery(Base):
    """One row per channel, so a failed Slack or email alert is visible and can be resent."""
    __tablename__ = "notification_deliveries"

    id = Column(String, primary_key=True, default=_uuid)
    handoff_id = Column(String, ForeignKey("handoffs.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String, nullable=False)     # slack | email | zendesk | freshdesk
    status = Column(String, default="pending")   # pending | sent | failed
    attempts = Column(Integer, default=0)
    error = Column(String, default="")
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

    handoff = relationship("Handoff", back_populates="deliveries")


class KBDocument(Base):
    __tablename__ = "kb_documents"

    id = Column(String, primary_key=True, default=_uuid)
    title = Column(String, nullable=False)
    source_type = Column(String, default="text")  # pdf | text
    raw_content = Column(Text, default="")
    chunk_count = Column(Integer, default=0)
    is_indexed = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=now_utc)


class KBFAQ(Base):
    __tablename__ = "kb_faqs"

    id = Column(String, primary_key=True, default=_uuid)
    article = Column(String, default="", index=True)   # links the DE and EN version
    language = Column(String, default="de")
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    keywords = Column(Text, default="")                # other ways customers ask this
    category = Column(String, default="general")
    is_active = Column(Boolean, default=True)
    hits = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=_uuid)
    admin_id = Column(String, nullable=True)
    action = Column(String, nullable=False)
    resource_type = Column(String, nullable=True)
    resource_id = Column(String, nullable=True)
    detail = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now_utc)


class DataDeletionRequest(Base):
    __tablename__ = "data_deletion_requests"

    id = Column(String, primary_key=True, default=_uuid)
    customer_identifier = Column(String, nullable=False)   # masked, see gdpr_service
    identifier_type = Column(String, default="phone")
    requested_by = Column(String, nullable=True)
    status = Column(String, default="pending")
    conversations_anonymized = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=_uuid)
    order_number = Column(String, unique=True, nullable=False, index=True)
    customer_email = Column(String, nullable=False, index=True)
    customer_phone = Column(String, default="")
    customer_name = Column(String, default="")
    status = Column(String, default="processing")
    items = Column(JSON, default=list)
    total_amount = Column(Float, default=0.0)
    currency = Column(String, default="EUR")
    tracking_number = Column(String, default="")
    carrier = Column(String, default="")
    estimated_delivery = Column(String, default="")   # ISO date
    notes = Column(Text, default="")                  # internal, never shown to customers
    is_sample = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
