from sqlalchemy import (
    Column, String, Integer, Float, Boolean, Text,
    DateTime, ForeignKey, Enum as SAEnum, JSON
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
import uuid

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ─── Enums ────────────────────────────────────────────────────────────────────

class ConversationStatus(str, enum.Enum):
    active = "active"
    resolved = "resolved"
    escalated = "escalated"
    closed = "closed"


class MessageRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"
    system = "system"


class Channel(str, enum.Enum):
    web = "web"
    whatsapp = "whatsapp"


class HandoffStatus(str, enum.Enum):
    pending = "pending"
    assigned = "assigned"
    resolved = "resolved"


class DocSourceType(str, enum.Enum):
    pdf = "pdf"
    text = "text"
    url = "url"
    faq = "faq"


# ─── Models ───────────────────────────────────────────────────────────────────

class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, default="")
    role = Column(String, default="agent")  # admin | agent
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=_now)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, unique=True, nullable=False, index=True)
    channel = Column(SAEnum(Channel), default=Channel.web)
    status = Column(SAEnum(ConversationStatus), default=ConversationStatus.active)
    language = Column(String, default="en")
    sentiment_score = Column(Float, default=0.0)   # -1 (neg) … +1 (pos)
    dominant_intent = Column(String, default="general")
    customer_name = Column(String, default="")
    customer_phone = Column(String, default="")
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")
    handoffs = relationship("Handoff", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=_uuid)
    conversation_id = Column(String, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(SAEnum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)
    intent = Column(String, default="general")
    confidence = Column(Float, default=1.0)
    tokens_used = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)

    conversation = relationship("Conversation", back_populates="messages")


class Handoff(Base):
    __tablename__ = "handoffs"

    id = Column(String, primary_key=True, default=_uuid)
    conversation_id = Column(String, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = Column(String, default="low_confidence")
    status = Column(SAEnum(HandoffStatus), default=HandoffStatus.pending)
    assigned_to = Column(String, nullable=True)
    notes = Column(Text, default="")
    # External helpdesk ticket
    external_ticket_id = Column(String, nullable=True)
    external_ticket_url = Column(String, nullable=True)
    helpdesk_provider = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    conversation = relationship("Conversation", back_populates="handoffs")


class KBDocument(Base):
    __tablename__ = "kb_documents"

    id = Column(String, primary_key=True, default=_uuid)
    title = Column(String, nullable=False)
    source_type = Column(SAEnum(DocSourceType), default=DocSourceType.text)
    raw_content = Column(Text, default="")
    chunk_count = Column(Integer, default=0)
    is_indexed = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=_now)


class KBFAQ(Base):
    __tablename__ = "kb_faqs"

    id = Column(String, primary_key=True, default=_uuid)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    category = Column(String, default="general")
    is_active = Column(Boolean, default=True)
    hits = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=_uuid)
    admin_id = Column(String, nullable=True)        # admin user email
    action = Column(String, nullable=False)          # e.g. "gdpr.export", "handoff.resolve"
    resource_type = Column(String, nullable=True)    # "conversation", "handoff", etc.
    resource_id = Column(String, nullable=True)
    detail = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=_now)


class DataDeletionRequest(Base):
    __tablename__ = "data_deletion_requests"

    id = Column(String, primary_key=True, default=_uuid)
    customer_identifier = Column(String, nullable=False)   # phone or session_id
    identifier_type = Column(String, default="phone")      # phone | session_id | email
    requested_by = Column(String, nullable=True)            # admin email
    status = Column(String, default="pending")              # pending | completed
    conversations_anonymized = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=_uuid)
    order_number = Column(String, unique=True, nullable=False, index=True)
    customer_email = Column(String, nullable=False, index=True)
    customer_phone = Column(String, default="")
    customer_name = Column(String, default="")
    status = Column(String, default="processing")   # processing|shipped|delivered|cancelled|refunded
    items = Column(JSON, default=list)              # [{"name": str, "qty": int, "price": float}]
    total_amount = Column(Float, default=0.0)
    currency = Column(String, default="USD")
    tracking_number = Column(String, default="")
    carrier = Column(String, default="")
    estimated_delivery = Column(String, default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)
