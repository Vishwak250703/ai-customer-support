"""Dashboard API: metrics, conversations, handoffs, users."""
import csv
import io
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from app.api.auth import Principal, hash_password, require
from app.config import settings
from app.core.engine import engine
from app.database import get_db
from app.models.db_models import AdminUser, Conversation, Handoff, Message
from app.models.schemas import (
    AdminUserOut,
    ConversationDetailOut,
    ConversationOut,
    HandoffOut,
    HandoffResolve,
    StatusUpdate,
    UserCreate,
)
from app.services import metrics_service, notifiers
from app.services.handoff_service import handoff_service

router = APIRouter(prefix="/admin", tags=["admin"])
viewer, agent, admin = require("viewer"), require("agent"), require("admin")


def _visible(query, user: Principal):
    """Demo visitors only see sample data, never what other visitors typed."""
    return query.filter(Conversation.is_sample.is_(True)) if user.is_viewer else query


# ── Metrics ───────────────────────────────────────────────────────────────────

@router.get("/metrics")
def metrics(days: int = Query(30, ge=1, le=365), include_sample: bool = True,
            db: Session = Depends(get_db), user: Principal = Depends(viewer)):
    data = metrics_service.summary(db, days, include_sample, sample_only_texts=user.is_viewer)
    data["llm"] = {"provider": engine.llm.provider, "models": engine.llm.models,
                   "requests_today": engine.llm.used_today, "daily_limit": settings.LLM_DAILY_LIMIT}
    return data


# ── Conversations ─────────────────────────────────────────────────────────────

@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(status: Optional[str] = None, channel: Optional[str] = None, search: Optional[str] = None,
                       limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                       db: Session = Depends(get_db), user: Principal = Depends(viewer)):
    counts = db.query(Message.conversation_id, func.count(Message.id).label("n")).group_by(Message.conversation_id).subquery()
    q = _visible(db.query(Conversation, counts.c.n).join(counts, counts.c.conversation_id == Conversation.id), user)
    if status:
        q = q.filter(Conversation.status == status)
    if channel:
        q = q.filter(Conversation.channel == channel)
    if search:
        term = f"%{search}%"
        q = q.filter(or_(Conversation.customer_name.ilike(term), Conversation.customer_email.ilike(term),
                         Conversation.customer_phone.ilike(term), Conversation.dominant_intent.ilike(term)))
    rows = q.order_by(desc(Conversation.updated_at)).offset(offset).limit(limit).all()
    return [ConversationOut.model_validate(c).model_copy(update={"message_count": n}) for c, n in rows]


def _csv_safe(value) -> str:
    """A cell starting with = + - @ runs as a formula in Excel."""
    text = str(value if value is not None else "")
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t") else text


@router.get("/conversations/export/csv")
def export_csv(days: int = Query(30, ge=1, le=365), status: Optional[str] = None,
               db: Session = Depends(get_db), _: Principal = Depends(agent)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(Conversation).filter(Conversation.created_at >= since)
    if status:
        q = q.filter(Conversation.status == status)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["created_at", "channel", "status", "result", "language", "topic", "customer_name",
                     "customer_email", "customer_phone", "messages", "sample"])
    for c in q.order_by(desc(Conversation.created_at)):
        writer.writerow([_csv_safe(v) for v in (
            c.created_at.strftime("%Y-%m-%d %H:%M"), c.channel, c.status, metrics_service.classify(c), c.language,
            c.dominant_intent, c.customer_name, c.customer_email, c.customer_phone, len(c.messages), bool(c.is_sample))])
    name = f"conversations_{datetime.now():%Y%m%d}.csv"
    return Response("\ufeff" + out.getvalue(), media_type="text/csv",      # BOM: Excel shows umlauts correctly
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@router.get("/conversations/{conv_id}", response_model=ConversationDetailOut)
def get_conversation(conv_id: str, db: Session = Depends(get_db), user: Principal = Depends(viewer)):
    conv = _visible(db.query(Conversation), user).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return ConversationDetailOut.model_validate(conv).model_copy(update={"message_count": len(conv.messages)})


@router.patch("/conversations/{conv_id}/status")
def update_status(conv_id: str, body: StatusUpdate, db: Session = Depends(get_db), _: Principal = Depends(agent)):
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    conv.status = body.status
    db.commit()
    return {"status": conv.status}


# ── Handoffs ──────────────────────────────────────────────────────────────────

def _handoff_out(h: Handoff) -> HandoffOut:
    conv = h.conversation
    asked = [m.content for m in conv.messages if m.role == "user" and m.created_at <= h.created_at]
    return HandoffOut.model_validate(h).model_copy(update={
        "customer": conv.customer_name or "", "contact": conv.customer_email or conv.customer_phone or "",
        "question": asked[-1][:300] if asked else "", "is_sample": bool(conv.is_sample)})


@router.get("/handoffs", response_model=List[HandoffOut])
def list_handoffs(status: Optional[str] = None, limit: int = Query(50, ge=1, le=200),
                  db: Session = Depends(get_db), user: Principal = Depends(viewer)):
    q = _visible(db.query(Handoff).join(Conversation), user)
    if status:
        q = q.filter(Handoff.status == status)
    return [_handoff_out(h) for h in q.order_by(desc(Handoff.created_at)).limit(limit)]


@router.post("/handoffs/{handoff_id}/resolve")
def resolve_handoff(handoff_id: str, body: HandoffResolve, db: Session = Depends(get_db), user: Principal = Depends(agent)):
    if not handoff_service.resolve(db, handoff_id, notes=body.notes, by=user.email):
        raise HTTPException(404, "Handoff not found")
    return {"resolved": handoff_id}


@router.post("/handoffs/{handoff_id}/resend")
def resend_alert(handoff_id: str, db: Session = Depends(get_db), _: Principal = Depends(agent)):
    handoff = db.get(Handoff, handoff_id)
    if not handoff:
        raise HTTPException(404, "Handoff not found")
    handoff_service.notify(db, handoff, retry=True)
    return {"ok": True}


@router.get("/channels")
def alert_channels(_: Principal = Depends(agent)):
    return [{"name": n.name, "configured": n.configured()} for n in notifiers.NOTIFIERS]


@router.post("/channels/{name}/test")
def test_channel(name: str, _: Principal = Depends(admin)):
    """Sends one test alert, so a client sees that Slack or email really works."""
    notifier = next((n for n in notifiers.NOTIFIERS if n.name == name and n.configured()), None)
    if not notifier:
        raise HTTPException(400, f"{name} is not configured")
    try:
        notifier.send(notifiers.Ticket("T-TEST", "customer_request", "en", "test", "Test customer", "test@example.com",
                                       transcript=[{"role": "user", "content": "This is a test alert."}]))
    except Exception as e:
        raise HTTPException(502, str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__) from None
    return {"ok": True}


# ── Users ─────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=List[AdminUserOut])
def list_users(db: Session = Depends(get_db), _: Principal = Depends(admin)):
    return db.query(AdminUser).order_by(AdminUser.created_at).all()


@router.post("/users", response_model=AdminUserOut)
def create_user(body: UserCreate, db: Session = Depends(get_db), _: Principal = Depends(admin)):
    """Credentials in the body: v1 sent them in the URL, where they end up in server logs."""
    if db.query(AdminUser).filter_by(email=body.email).first():
        raise HTTPException(400, "Email already registered")
    user = AdminUser(email=body.email, password_hash=hash_password(body.password), full_name=body.full_name, role=body.role)
    db.add(user)
    db.commit()
    return user
