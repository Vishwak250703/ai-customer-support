"""Public chat API, used by the widget."""
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import database
from app.api.deps import client_ip, limit_chat
from app.config import settings
from app.core.engine import Turn, engine
from app.core.language import canned
from app.core.replies import say
from app.database import get_db
from app.models.db_models import Conversation, Message
from app.models.schemas import ChatIn, ContactIn, FeedbackIn, SessionIn
from app.services.handoff_service import handoff_service
from app.services.notifiers import SlackNotifier
from app.shop import get_shop
from app.utils.logger import get_logger
from app.utils.rate_limiter import rate_limiter

log = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/config")
def widget_config():
    shop = get_shop()
    return {"name": shop.name, "accent": shop.accent, "greeting": shop.greeting, "suggestions": shop.suggestions,
            "default_language": shop.default_language, "max_chars": settings.MAX_MESSAGE_CHARS,
            "fictional": shop.fictional}


@router.post("/session")
def new_session():
    """The server makes the id. It's random and works like a password for this conversation."""
    return {"session_id": f"web_{uuid.uuid4().hex}"}


def _turn(body: ChatIn, ip: str) -> Turn:
    return Turn(session_id=body.session_id or new_session()["session_id"], message=body.message,
                language_hint=body.language, client_ip=ip)


@router.post("/stream")
def stream(body: ChatIn, ip: str = Depends(limit_chat)):
    """Server-sent events: start, token*, [replace], done."""
    turn = _turn(body, ip)

    def events():
        # Own session: a request-scoped one is closed before a streaming response has finished
        with database.SessionLocal() as db:
            try:
                for event in engine.run(db, turn):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except Exception:
                log.exception("Chat failed")
                yield f"data: {json.dumps({'type': 'error'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/message")
def message(body: ChatIn, ip: str = Depends(limit_chat), db: Session = Depends(get_db)):
    """Same pipeline without streaming, for server-to-server use."""
    return engine.reply(db, _turn(body, ip))


@router.post("/history")
def history(body: SessionIn, db: Session = Depends(get_db)):
    """Restores the chat after a page change. The id works like a password, so it's never in a URL."""
    conv = _conversation(db, body.session_id)
    waiting = handoff_service.awaiting_contact(conv)
    return {"language": conv.language, "needs_contact": bool(waiting),
            "messages": [{"id": m.id, "role": m.role, "text": m.content, "outcome": m.outcome} for m in conv.messages]}


@router.post("/contact")
def contact(body: ContactIn, request: Request, db: Session = Depends(get_db)):
    if not rate_limiter.allow(f"contact:{client_ip(request)}", limit=10, window=3600):
        raise HTTPException(429, "Too many requests")
    conv = _conversation(db, body.session_id)
    waiting = handoff_service.awaiting_contact(conv)
    if not waiting:
        raise HTTPException(409, "No request is waiting for contact details")
    handoff_service.add_contact(db, waiting, email=body.email, name=body.name)
    text = say("contact_saved", canned(conv.language), contact=conv.customer_email, ref=waiting.reference)
    db.add(Message(conversation_id=conv.id, role="assistant", content=text, intent="contact", outcome="chat", answered_by="rules"))
    db.commit()
    return {"message": text, "reference": waiting.reference}


@router.post("/feedback")
def feedback(body: FeedbackIn, db: Session = Depends(get_db)):
    conv = _conversation(db, body.session_id)
    msg = db.query(Message).filter_by(id=body.message_id, conversation_id=conv.id, role="assistant").first()
    if not msg:
        raise HTTPException(404, "Message not found")
    msg.helpful = body.helpful
    db.commit()
    return {"ok": True}


@router.post("/team-preview")
def team_preview(body: SessionIn, db: Session = Depends(get_db)):
    """Demo only: shows a prospect the Slack alert that the shop's team would get for this chat."""
    if not settings.DEMO_MODE:
        raise HTTPException(404, "Not Found")
    conv = _conversation(db, body.session_id)
    if not conv.handoffs:
        return {"ticket": None}
    handoff = conv.handoffs[-1]
    ticket = handoff_service.ticket(handoff)
    return {"ticket": {"title": ticket.title, "fields": ticket.fields(), "transcript": ticket.transcript[-6:],
                       "waiting_for_contact": handoff_service.needs_contact(handoff),
                       "slack_payload": SlackNotifier.payload(ticket)}}


def _conversation(db: Session, session_id: str) -> Conversation:
    conv = db.query(Conversation).filter_by(session_id=session_id).first() if session_id.startswith("web_") else None
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv

