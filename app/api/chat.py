"""
Chat endpoints — REST + WebSocket.

REST  POST /chat/message       — sync, for non-WebSocket clients
WS        /chat/ws/{session_id} — async streaming via process_stream()
"""
import json
from typing import Dict
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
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
        log.info("WS connected: %s (total: %d)", session_id, len(self._connections))

    def disconnect(self, session_id: str) -> None:
        self._connections.pop(session_id, None)
        log.info("WS disconnected: %s (total: %d)", session_id, len(self._connections))

    async def send(self, session_id: str, event: WSMessage) -> None:
        ws = self._connections.get(session_id)
        if ws:
            try:
                await ws.send_text(event.model_dump_json())
            except Exception as e:
                log.warning("WS send error for %s: %s", session_id, e)


manager = ConnectionManager()


# ── REST endpoint ─────────────────────────────────────────────────────────────

@router.post("/message", response_model=ChatResponse)
def send_message(body: ChatMessage, db: Session = Depends(get_db)):
    """Synchronous REST fallback — used by non-WebSocket clients."""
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


# ── WebSocket endpoint — streaming ────────────────────────────────────────────

@router.websocket("/ws/{session_id}")
async def websocket_chat(session_id: str, ws: WebSocket):
    """
    Streaming WebSocket handler.
    Uses ai_engine.process_stream() which yields events as they're ready.
    No DB dependency here — process_stream() manages its own sessions.
    """
    from app.services.settings_service import settings_service

    await manager.connect(session_id, ws)

    business_name = settings_service.get("business_name") or settings.BUSINESS_NAME
    await manager.send(session_id, WSMessage(
        type=WSEventType.connected,
        data={"session_id": session_id, "message": f"Connected to {business_name} support"},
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

            # Show typing indicator while pre-processing
            await manager.send(session_id, WSMessage(
                type=WSEventType.typing,
                data={"typing": True},
            ))

            try:
                async for event in ai_engine.process_stream(
                    session_id=session_id,
                    message=message_text,
                    channel=payload.get("channel", "web"),
                    language=payload.get("language"),
                    customer_name=payload.get("customer_name", ""),
                    customer_phone=payload.get("customer_phone", ""),
                ):
                    # Extract internal routing key, send the rest as data
                    event_type_str = event.pop("_type")
                    event_type = WSEventType(event_type_str)
                    await manager.send(session_id, WSMessage(
                        type=event_type,
                        data=event if event else None,
                    ))

            except Exception as e:
                log.error("Error in process_stream for %s: %s", session_id, e)
                await manager.send(session_id, WSMessage(
                    type=WSEventType.error,
                    data={"message": "An error occurred. Please try again."},
                ))

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        log.error("WebSocket error for %s: %s", session_id, e)
        manager.disconnect(session_id)
