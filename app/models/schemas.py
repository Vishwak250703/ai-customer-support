from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, List, Any
from datetime import datetime
from enum import Enum


# ─── Auth ─────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AdminUserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Chat ─────────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None
    channel: str = "web"
    language: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    message: str
    intent: str = "general"
    confidence: float = 1.0
    requires_handoff: bool = False
    sentiment: str = "neutral"
    language: str = "en"
    suggestions: List[str] = []
    sources: List[str] = []


# ─── WebSocket events ─────────────────────────────────────────────────────────

class WSEventType(str, Enum):
    message = "message"
    typing = "typing"
    handoff = "handoff"
    error = "error"
    connected = "connected"
    stream_start = "stream_start"
    stream_token = "stream_token"
    stream_end = "stream_end"


class WSMessage(BaseModel):
    type: WSEventType
    data: Any = None


# ─── Conversations ────────────────────────────────────────────────────────────

class ConversationOut(BaseModel):
    id: str
    session_id: str
    channel: str
    status: str
    language: str
    sentiment_score: float
    dominant_intent: str
    customer_name: str
    customer_phone: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    intent: str
    confidence: float
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationOut):
    messages: List[MessageOut] = []


# ─── Knowledge Base ───────────────────────────────────────────────────────────

class FAQCreate(BaseModel):
    question: str
    answer: str
    category: str = "general"

    @field_validator("question", "answer")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field cannot be empty")
        return v.strip()


class FAQUpdate(BaseModel):
    question: Optional[str] = None
    answer: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None


class FAQOut(BaseModel):
    id: str
    question: str
    answer: str
    category: str
    is_active: bool
    hits: int
    created_at: datetime

    model_config = {"from_attributes": True}


class KBDocumentOut(BaseModel):
    id: str
    title: str
    source_type: str
    chunk_count: int
    is_indexed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Analytics ────────────────────────────────────────────────────────────────

class AnalyticsSummary(BaseModel):
    total_conversations: int
    active_conversations: int
    resolved_conversations: int
    escalated_conversations: int
    avg_sentiment: float
    total_messages: int
    handoff_rate: float
    top_intents: List[dict]
    conversations_by_day: List[dict]
    channel_breakdown: dict


# ─── Handoff ──────────────────────────────────────────────────────────────────

class HandoffOut(BaseModel):
    id: str
    conversation_id: str
    reason: str
    status: str
    assigned_to: Optional[str]
    notes: str
    external_ticket_id: Optional[str] = None
    external_ticket_url: Optional[str] = None
    helpdesk_provider: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime]

    model_config = {"from_attributes": True}


class HandoffResolve(BaseModel):
    notes: str = ""
    assigned_to: Optional[str] = None


# ─── Settings ─────────────────────────────────────────────────────────────────

class SettingsOut(BaseModel):
    business_name: str
    business_hours_start: int
    business_hours_end: int
    business_timezone: str
    confidence_threshold: float
    ai_model: str
    fast_ai_model: str
    whatsapp_phone_id: str
    whatsapp_verify_token: str
    alert_email: str
    rate_limit_per_minute: int
    # Helpdesk
    helpdesk_provider: str
    zendesk_subdomain: str
    zendesk_email: str
    freshdesk_domain: str


class SettingsUpdate(BaseModel):
    business_name: Optional[str] = None
    business_hours_start: Optional[int] = None
    business_hours_end: Optional[int] = None
    business_timezone: Optional[str] = None
    confidence_threshold: Optional[float] = None
    ai_model: Optional[str] = None
    fast_ai_model: Optional[str] = None
    whatsapp_token: Optional[str] = None      # write-only, not returned in SettingsOut
    whatsapp_phone_id: Optional[str] = None
    whatsapp_verify_token: Optional[str] = None
    alert_email: Optional[str] = None
    rate_limit_per_minute: Optional[int] = None
    # Helpdesk (tokens are write-only)
    helpdesk_provider: Optional[str] = None
    zendesk_subdomain: Optional[str] = None
    zendesk_email: Optional[str] = None
    zendesk_api_token: Optional[str] = None   # write-only
    freshdesk_domain: Optional[str] = None
    freshdesk_api_key: Optional[str] = None   # write-only


# ─── GDPR ─────────────────────────────────────────────────────────────────────

class AuditLogOut(BaseModel):
    id: str
    admin_id: Optional[str]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    detail: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DataDeletionRequestOut(BaseModel):
    id: str
    customer_identifier: str
    identifier_type: str
    requested_by: Optional[str]
    status: str
    conversations_anonymized: int
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class GDPRDeleteRequest(BaseModel):
    identifier: str
    identifier_type: str = "phone"   # phone | session_id | email


class GDPRExportRequest(BaseModel):
    identifier: str
    identifier_type: str = "phone"
