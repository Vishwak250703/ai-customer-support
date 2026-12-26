"""WhatsApp Cloud API webhook."""
import hashlib
import hmac
import json
from collections import OrderedDict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response

from app import database
from app.config import settings
from app.core.engine import Turn, engine
from app.services.whatsapp_service import whatsapp_service
from app.utils.logger import get_logger
from app.utils.rate_limiter import rate_limiter

log = get_logger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])
_seen: "OrderedDict[str, None]" = OrderedDict()      # Meta resends webhooks it thinks have failed


def _signature_ok(body: bytes, header: str) -> bool:
    if not settings.WHATSAPP_APP_SECRET:
        return not settings.is_production            # v1 accepted unsigned messages everywhere
    expected = "sha256=" + hmac.new(settings.WHATSAPP_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


@router.get("/webhook")
def verify_webhook(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
                   challenge: str = Query("", alias="hub.challenge")):
    """Meta sends hub.mode with a dot. v1 listened for hub_mode, so verification always failed."""
    expected = settings.WHATSAPP_VERIFY_TOKEN or ""
    if mode == "subscribe" and expected and hmac.compare_digest(token.encode(), expected.encode()):
        return Response(challenge, media_type="text/plain")
    raise HTTPException(403, "Webhook verification failed")


@router.post("/webhook")
async def receive(request: Request, background: BackgroundTasks):
    body = await request.body()
    if not _signature_ok(body, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(403, "Invalid signature")
    try:
        messages = whatsapp_service.parse_incoming(json.loads(body))
    except (ValueError, AttributeError, KeyError, TypeError):
        return {"status": "ignored"}
    for m in messages:
        if m["id"] in _seen:
            continue
        _seen[m["id"]] = None
        while len(_seen) > 1000:
            _seen.popitem(last=False)
        background.add_task(_answer, m)              # answer Meta at once, or it sends the message again
    return {"status": "ok"}


def _answer(m: dict) -> None:
    if not rate_limiter.allow(f"wa:{m['from']}", settings.RATE_LIMIT_PER_MINUTE, 60):
        return
    with database.SessionLocal() as db:
        result = engine.reply(db, Turn(session_id=f"wa_{m['from']}", message=m["text"], channel="whatsapp",
                                       phone=m["from"], name=m["name"]))
    whatsapp_service.send_text(m["from"], result["message"])
