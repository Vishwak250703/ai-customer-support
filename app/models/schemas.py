from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

# Only ids made by /chat/session. Guessable ids such as "wa_<phone>" must not work here.
SessionId = Annotated[str, Field(pattern=r"^web_[0-9a-f]{32}$")]


# ── Chat ──────────────────────────────────────────────────────────────────────

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)   # the friendly limit is in the engine
    session_id: Optional[SessionId] = None
    language: Optional[Literal["de", "en"]] = None

    @field_validator("message")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message is empty")
        return v


class SessionIn(BaseModel):
    session_id: SessionId


class ContactIn(BaseModel):
    session_id: SessionId
    email: EmailStr
    name: str = Field("", max_length=80)


class FeedbackIn(BaseModel):
    session_id: SessionId
    message_id: str
    helpful: bool


# ── Accounts ──────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    email: str
    role: str
    full_name: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=72)


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=72)
    full_name: str = ""
    role: Literal["agent", "admin"] = "agent"


class _Row(BaseModel):
    model_config = {"from_attributes": True}


class AdminUserOut(_Row):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


# ── Conversations and handoffs ────────────────────────────────────────────────

class MessageOut(_Row):
    id: str
    role: str
    content: str
    intent: Optional[str]
    outcome: Optional[str]
    answered_by: Optional[str]
    model: Optional[str]
    sources: Optional[list]
    first_token_ms: Optional[int]
    helpful: Optional[bool]
    created_at: datetime


class ConversationOut(_Row):
    id: str
    session_id: str
    channel: str
    status: str
    language: str
    dominant_intent: str
    customer_name: str
    customer_phone: str
    customer_email: Optional[str] = ""
    is_sample: Optional[bool] = False
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationDetailOut(ConversationOut):
    messages: List[MessageOut] = []


class StatusUpdate(BaseModel):
    status: Literal["active", "escalated", "resolved", "closed"]


class DeliveryOut(_Row):
    channel: str
    status: str
    attempts: int
    error: str


class HandoffOut(_Row):
    id: str
    reference: str
    conversation_id: str
    reason: str
    status: str
    assigned_to: Optional[str]
    notes: Optional[str]
    external_ticket_id: Optional[str]
    external_ticket_url: Optional[str]
    helpdesk_provider: Optional[str]
    created_at: datetime
    resolved_at: Optional[datetime]
    deliveries: List[DeliveryOut] = []
    customer: str = ""
    contact: str = ""
    question: str = ""
    is_sample: bool = False


class HandoffResolve(BaseModel):
    notes: str = Field("", max_length=2000)


# ── Knowledge base ────────────────────────────────────────────────────────────

class FAQCreate(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    answer: str = Field(min_length=3, max_length=2000)
    language: Literal["de", "en"] = "de"
    keywords: str = Field("", max_length=500)
    category: str = Field("general", max_length=40)


class FAQUpdate(BaseModel):
    question: Optional[str] = Field(None, min_length=3, max_length=300)
    answer: Optional[str] = Field(None, min_length=3, max_length=2000)
    language: Optional[Literal["de", "en"]] = None
    keywords: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=40)
    is_active: Optional[bool] = None


class FAQOut(_Row):
    id: str
    article: Optional[str]
    language: Optional[str]
    question: str
    answer: str
    keywords: Optional[str]
    category: str
    is_active: bool
    hits: int
    created_at: datetime


class KBDocumentOut(_Row):
    id: str
    title: str
    source_type: str
    chunk_count: int
    is_indexed: bool
    created_at: datetime


# ── Settings ──────────────────────────────────────────────────────────────────

class SettingsUpdate(BaseModel):
    business_name: Optional[str] = Field(None, min_length=1, max_length=80)
    business_hours_start: Optional[int] = Field(None, ge=0, le=23)
    business_hours_end: Optional[int] = Field(None, ge=1, le=24)
    business_timezone: Optional[str] = None
    alert_email: Optional[EmailStr] = None
    rate_limit_per_minute: Optional[int] = Field(None, ge=1, le=200)

    @field_validator("business_timezone")
    @classmethod
    def known_timezone(cls, v):
        from zoneinfo import ZoneInfo

        if v is not None:
            try:
                ZoneInfo(v)
            except Exception:
                raise ValueError("Unknown timezone") from None
        return v


# ── GDPR ──────────────────────────────────────────────────────────────────────

class GDPRRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=200)
    identifier_type: Literal["phone", "session_id", "email"] = "email"


class AuditLogOut(_Row):
    id: str
    admin_id: Optional[str]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    detail: str
    created_at: datetime


class DataDeletionRequestOut(_Row):
    id: str
    customer_identifier: str
    identifier_type: str
    requested_by: Optional[str]
    status: str
    conversations_anonymized: int
    created_at: datetime
    completed_at: Optional[datetime]
