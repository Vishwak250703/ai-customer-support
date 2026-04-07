"""
Admin endpoints — conversations, analytics, handoffs, settings.
"""
import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_
from typing import List, Optional
from datetime import datetime, timedelta, timezone

from app.database import get_db
from app.models.db_models import (
    Conversation, Message, Handoff, AdminUser, AppSetting
)
from app.models.schemas import (
    ConversationOut, ConversationDetailOut, AnalyticsSummary,
    HandoffOut, HandoffResolve, AdminUserOut,
)
from app.api.auth import get_current_user, require_admin, hash_password
from app.services.handoff_service import handoff_service
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


# ── Conversations ─────────────────────────────────────────────────────────────

@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(
    status: Optional[str] = None,
    channel: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(Conversation)
    if status:
        q = q.filter(Conversation.status == status)
    if channel:
        q = q.filter(Conversation.channel == channel)
    if search:
        term = f"%{search}%"
        q = q.filter(
            or_(
                Conversation.customer_name.ilike(term),
                Conversation.customer_phone.ilike(term),
                Conversation.session_id.ilike(term),
                Conversation.dominant_intent.ilike(term),
            )
        )
    convs = q.order_by(desc(Conversation.updated_at)).offset(offset).limit(limit).all()

    result = []
    for c in convs:
        d = ConversationOut.model_validate(c)
        d.message_count = db.query(func.count(Message.id)).filter_by(conversation_id=c.id).scalar()
        result.append(d)
    return result


@router.get("/conversations/export/csv")
def export_conversations_csv(
    status: Optional[str] = None,
    channel: Optional[str] = None,
    days: int = Query(30, le=365),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(Conversation).filter(Conversation.created_at >= since)
    if status:
        q = q.filter(Conversation.status == status)
    if channel:
        q = q.filter(Conversation.channel == channel)
    convs = q.order_by(desc(Conversation.created_at)).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "session_id", "channel", "status", "language",
        "customer_name", "customer_phone", "dominant_intent",
        "sentiment_score", "message_count", "created_at", "updated_at",
    ])
    for c in convs:
        msg_count = db.query(func.count(Message.id)).filter_by(conversation_id=c.id).scalar()
        writer.writerow([
            c.session_id, c.channel, c.status, c.language,
            c.customer_name, c.customer_phone, c.dominant_intent,
            round(c.sentiment_score, 3), msg_count,
            c.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            c.updated_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    output.seek(0)
    filename = f"conversations_{datetime.now().strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/conversations/{conv_id}", response_model=ConversationDetailOut)
def get_conversation(
    conv_id: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    conv = db.query(Conversation).filter_by(id=conv_id).first()
    if not conv:
        raise HTTPException(404, "Conversation not found")
    d = ConversationDetailOut.model_validate(conv)
    d.messages = [m for m in conv.messages]
    d.message_count = len(d.messages)
    return d


@router.patch("/conversations/{conv_id}/status")
def update_conversation_status(
    conv_id: str,
    status: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    conv = db.query(Conversation).filter_by(id=conv_id).first()
    if not conv:
        raise HTTPException(404, "Not found")
    conv.status = status
    db.commit()
    return {"status": status}


# ── Handoffs ──────────────────────────────────────────────────────────────────

@router.get("/handoffs", response_model=List[HandoffOut])
def list_handoffs(
    status: Optional[str] = "pending",
    limit: int = 50,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(Handoff)
    if status:
        q = q.filter(Handoff.status == status)
    return q.order_by(desc(Handoff.created_at)).limit(limit).all()


@router.post("/handoffs/{handoff_id}/resolve")
def resolve_handoff(
    handoff_id: str,
    body: HandoffResolve,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = handoff_service.resolve_handoff(
        db, handoff_id,
        notes=body.notes,
        assigned_to=body.assigned_to or user.email,
    )
    if not ok:
        raise HTTPException(404, "Handoff not found")
    return {"resolved": handoff_id}


# ── Analytics ─────────────────────────────────────────────────────────────────

@router.get("/analytics", response_model=AnalyticsSummary)
def get_analytics(
    days: int = Query(30, le=365),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    convs = db.query(Conversation).filter(Conversation.created_at >= since).all()

    total = len(convs)
    active = sum(1 for c in convs if c.status == "active")
    resolved = sum(1 for c in convs if c.status == "resolved")
    escalated = sum(1 for c in convs if c.status == "escalated")

    avg_sentiment = (
        sum(c.sentiment_score for c in convs) / total if total else 0.0
    )

    total_messages = (
        db.query(func.count(Message.id))
        .join(Conversation)
        .filter(Conversation.created_at >= since)
        .scalar() or 0
    )

    handoffs = db.query(Handoff).join(Conversation).filter(
        Conversation.created_at >= since
    ).count()

    # Intent breakdown
    intent_rows = (
        db.query(Conversation.dominant_intent, func.count(Conversation.id))
        .filter(Conversation.created_at >= since)
        .group_by(Conversation.dominant_intent)
        .all()
    )
    top_intents = [{"intent": r[0], "count": r[1]} for r in intent_rows]

    # Conversations by day (last N days)
    by_day: dict = {}
    for c in convs:
        day = c.created_at.strftime("%Y-%m-%d")
        by_day[day] = by_day.get(day, 0) + 1
    conversations_by_day = [{"date": d, "count": n} for d, n in sorted(by_day.items())]

    # Channel breakdown
    channel_rows = (
        db.query(Conversation.channel, func.count(Conversation.id))
        .filter(Conversation.created_at >= since)
        .group_by(Conversation.channel)
        .all()
    )
    channel_breakdown = {r[0]: r[1] for r in channel_rows}

    return AnalyticsSummary(
        total_conversations=total,
        active_conversations=active,
        resolved_conversations=resolved,
        escalated_conversations=escalated,
        avg_sentiment=round(avg_sentiment, 3),
        total_messages=total_messages,
        handoff_rate=round(handoffs / total, 3) if total else 0.0,
        top_intents=top_intents,
        conversations_by_day=conversations_by_day,
        channel_breakdown=channel_breakdown,
    )


# ── Admin users (admin-only) ───────────────────────────────────────────────────

@router.get("/users", response_model=List[AdminUserOut])
def list_users(db: Session = Depends(get_db), _=Depends(require_admin)):
    return db.query(AdminUser).all()


@router.post("/users", response_model=AdminUserOut)
def create_user(
    email: str,
    password: str,
    full_name: str = "",
    role: str = "agent",
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if db.query(AdminUser).filter_by(email=email).first():
        raise HTTPException(400, "Email already registered")
    user = AdminUser(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
