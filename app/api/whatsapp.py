"""
WhatsApp Cloud API webhook — verification + message handling.
"""
from fastapi import APIRouter, Request, Response, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.ai_engine import ai_engine
from app.services.whatsapp_service import whatsapp_service
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


@router.get("/webhook")
def verify_webhook(
    hub_mode: str = None,
    hub_verify_token: str = None,
    hub_challenge: str = None,
):
    """Meta webhook verification handshake."""
    result = whatsapp_service.verify_webhook(
        mode=hub_mode or "",
        token=hub_verify_token or "",
        challenge=hub_challenge or "",
    )
    if result is None:
        raise HTTPException(status_code=403, detail="Verification failed")
    return Response(content=result, media_type="text/plain")


@router.post("/webhook")
async def receive_message(request: Request, db: Session = Depends(get_db)):
    """Receive and process incoming WhatsApp messages."""
    try:
        payload = await request.json()
    except Exception:
        return {"status": "ok"}

    # Parse incoming messages
    messages = whatsapp_service.parse_incoming(payload)
    for msg in messages:
        phone = msg["from"]
        text = msg["text"]
        name = msg.get("name", "")
        session_id = f"wa_{phone}"

        log.info("WhatsApp message from %s: %s", phone, text[:50])

        result = ai_engine.process(
            db=db,
            message=text,
            session_id=session_id,
            channel="whatsapp",
            customer_name=name,
            customer_phone=phone,
        )

        whatsapp_service.send_text(phone, result["message"])

    return {"status": "ok"}
