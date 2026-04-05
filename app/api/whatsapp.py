"""
WhatsApp Cloud API webhook — verification + message handling.
Verifies Meta's X-Hub-Signature-256 header when WHATSAPP_APP_SECRET is configured.
"""
import hmac
import hashlib

from fastapi import APIRouter, Request, Response, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.services.ai_engine import ai_engine
from app.services.whatsapp_service import whatsapp_service
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


# ── Signature verification ─────────────────────────────────────────────────────

def _verify_signature(body: bytes, sig_header: str) -> bool:
    """
    Verify Meta's HMAC-SHA256 webhook signature.
    Skipped if WHATSAPP_APP_SECRET is not configured (dev/test mode).
    """
    if not settings.WHATSAPP_APP_SECRET:
        return True                         # not configured → allow (dev mode)
    if not sig_header or not sig_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        settings.WHATSAPP_APP_SECRET.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()  # type: ignore[attr-defined]
    # Constant-time comparison prevents timing attacks
    return hmac.compare_digest(expected, sig_header)


# ── Webhook verification handshake (GET) ──────────────────────────────────────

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
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return Response(content=result, media_type="text/plain")


# ── Incoming message handler (POST) ───────────────────────────────────────────

@router.post("/webhook")
async def receive_message(request: Request, db: Session = Depends(get_db)):
    """Receive and process incoming WhatsApp messages."""
    # Read raw body BEFORE parsing JSON (needed for signature verification)
    body_bytes = await request.body()

    # Verify Meta signature
    sig = request.headers.get("X-Hub-Signature-256", "")
    if not _verify_signature(body_bytes, sig):
        log.warning("WhatsApp webhook signature verification failed")
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        import json
        payload = json.loads(body_bytes)
    except Exception:
        return {"status": "ok"}

    # Parse and process incoming text messages
    messages = whatsapp_service.parse_incoming(payload)
    for msg in messages:
        phone = msg["from"]
        text = msg["text"]
        name = msg.get("name", "")
        session_id = f"wa_{phone}"

        log.info("WhatsApp message from %s: %s", phone, text[:80])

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
