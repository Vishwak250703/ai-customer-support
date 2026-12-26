"""WhatsApp Cloud API: send text, parse webhooks."""
import httpx

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)
WA_API_URL = "https://graph.facebook.com/v21.0"


class WhatsAppService:
    def send_text(self, to: str, text: str) -> bool:
        if not settings.WHATSAPP_PHONE_ID or not settings.WHATSAPP_TOKEN:
            log.warning("WhatsApp not configured, reply not sent")
            return False
        try:
            resp = httpx.post(
                f"{WA_API_URL}/{settings.WHATSAPP_PHONE_ID}/messages", timeout=10,
                headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
                json={"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "text",
                      "text": {"preview_url": False, "body": text}})
            resp.raise_for_status()
            return True
        except httpx.HTTPError as e:
            log.error("WhatsApp send failed: %s", type(e).__name__)
            return False

    def parse_incoming(self, payload: dict) -> list[dict]:
        found = []
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                names = {c.get("wa_id"): (c.get("profile") or {}).get("name", "") for c in value.get("contacts") or []}
                for m in value.get("messages") or []:
                    if m.get("type") == "text" and m.get("from"):
                        found.append({"from": m["from"], "text": m["text"]["body"], "id": m.get("id", ""),
                                      "name": names.get(m["from"], "")})
        return found


whatsapp_service = WhatsAppService()
