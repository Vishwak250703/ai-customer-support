"""
Chat endpoints — REST + WebSocket for real-time messaging.
"""
import json
from typing import Dict
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.schemas import ChatMessage, ChatResponse, WSMessage, WSEventType
from app.services.ai_engine import ai_engine
from app.utils.helpers import generate_session_id
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


# ── WebSocket connection manager ───────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._connections: Dict[str, WebSocket] = {}

    async def connect(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._connections[session_id] = ws
        log.info("WS connected: %s", session_id)

    def disconnect(self, session_id: str) -> None:
        self._connections.pop(session_id, None)
        log.info("WS disconnected: %s", session_id)

    async def send(self, session_id: str, event: WSMessage) -> None:
        ws = self._connections.get(session_id)
        if ws:
            await ws.send_text(event.model_dump_json())

    async def broadcast(self, event: WSMessage) -> None:
        for ws in list(self._connections.values()):
            try:
                await ws.send_text(event.model_dump_json())
            except Exception:
                pass


manager = ConnectionManager()


# ── REST endpoint ─────────────────────────────────────────────────────────────

@router.post("/message", response_model=ChatResponse)
def send_message(body: ChatMessage, db: Session = Depends(get_db)):
    """REST fallback for non-WebSocket clients."""
    session_id = body.session_id or generate_session_id()
    result = ai_engine.process(
        db=db,
        message=body.message,
        session_id=session_id,
        channel=body.channel,
        language=body.language,
        customer_name=body.customer_name or "",
        customer_phone=body.customer_phone or "",
    )
    return ChatResponse(**result)


# ── WebSocket endpoint ────────────────────────────────────────────────────────

@router.websocket("/ws/{session_id}")
async def websocket_chat(
    session_id: str,
    ws: WebSocket,
    db: Session = Depends(get_db),
):
    await manager.connect(session_id, ws)
    # Send connected event
    await manager.send(session_id, WSMessage(
        type=WSEventType.connected,
        data={"session_id": session_id, "message": f"Connected to {settings.BUSINESS_NAME} support"},
    ))

    try:
        while True:
            raw = await ws.receive_text()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"message": raw}

            message_text = payload.get("message", "").strip()
            if not message_text:
                continue

            # Send typing indicator
            await manager.send(session_id, WSMessage(type=WSEventType.typing, data={"typing": True}))

            # Process message (runs in thread pool via FastAPI's default executor)
            try:
                result = ai_engine.process(
                    db=db,
                    message=message_text,
                    session_id=session_id,
                    channel=payload.get("channel", "web"),
                    language=payload.get("language"),
                    customer_name=payload.get("customer_name", ""),
                    customer_phone=payload.get("customer_phone", ""),
                )
                event_type = WSEventType.handoff if result.get("requires_handoff") else WSEventType.message
                await manager.send(session_id, WSMessage(type=event_type, data=result))
            except Exception as e:
                log.error("Error processing WS message: %s", e)
                await manager.send(session_id, WSMessage(
                    type=WSEventType.error,
                    data={"message": "An error occurred. Please try again."},
                ))

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        log.error("WebSocket error: %s", e)
        manager.disconnect(session_id)
