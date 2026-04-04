"""
Conversation memory — loads and stores message history per session.
Uses the DB as the source of truth so memory survives restarts.
"""
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.db_models import Conversation, Message, MessageRole, Channel
from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)


class MemoryService:
    def get_or_create_conversation(
        self,
        db: Session,
        session_id: str,
        channel: str = "web",
        customer_name: str = "",
        customer_phone: str = "",
    ) -> Conversation:
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if not conv:
            conv = Conversation(
                session_id=session_id,
                channel=channel,
                customer_name=customer_name,
                customer_phone=customer_phone,
            )
            db.add(conv)
            db.commit()
            db.refresh(conv)
            log.info("New conversation %s via %s", session_id, channel)
        return conv

    def get_history(
        self, db: Session, session_id: str, max_turns: Optional[int] = None
    ) -> List[dict]:
        max_turns = max_turns or settings.MAX_HISTORY_TURNS
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if not conv:
            return []
        messages = (
            db.query(Message)
            .filter_by(conversation_id=conv.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        # keep last N turns (user + assistant pairs)
        if len(messages) > max_turns * 2:
            messages = messages[-(max_turns * 2):]
        return [{"role": m.role.value, "content": m.content} for m in messages]

    def add_exchange(
        self,
        db: Session,
        session_id: str,
        user_text: str,
        assistant_text: str,
        intent: str = "general",
        confidence: float = 1.0,
        tokens_used: int = 0,
    ) -> None:
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if not conv:
            return
        db.add(Message(
            conversation_id=conv.id,
            role=MessageRole.user,
            content=user_text,
            intent=intent,
        ))
        db.add(Message(
            conversation_id=conv.id,
            role=MessageRole.assistant,
            content=assistant_text,
            intent=intent,
            confidence=confidence,
            tokens_used=tokens_used,
        ))
        conv.dominant_intent = intent
        db.commit()

    def update_sentiment(
        self, db: Session, session_id: str, score: float
    ) -> None:
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if conv:
            conv.sentiment_score = score
            db.commit()

    def update_language(
        self, db: Session, session_id: str, language: str
    ) -> None:
        conv = db.query(Conversation).filter_by(session_id=session_id).first()
        if conv:
            conv.language = language
            db.commit()
