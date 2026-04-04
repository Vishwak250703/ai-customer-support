"""
WhatsApp Cloud API helper — send text & template messages.
"""
import httpx
from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)

WA_API_URL = "https://graph.facebook.com/v19.0"


class WhatsAppService:
    def __init__(self):
        self.phone_id = settings.WHATSAPP_PHONE_ID
        self.token = settings.WHATSAPP_TOKEN

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    def send_text(self, to: str, text: str) -> bool:
        if not self.phone_id or not self.token:
            log.warning("WhatsApp not configured — skipping send")
            return False
        url = f"{WA_API_URL}/{self.phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        try:
            resp = httpx.post(url, json=payload, headers=self._headers(), timeout=10)
            resp.raise_for_status()
            return True
        except Exception as e:
            log.error("WhatsApp send_text failed: %s", e)
            return False

    def parse_incoming(self, payload: dict) -> list[dict]:
        """Parse WhatsApp webhook payload into list of {from, text, wa_id}."""
        results = []
        try:
            for entry in payload.get("entry", []):
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    messages = value.get("messages", [])
                    contacts = value.get("contacts", [])
                    name = contacts[0]["profile"]["name"] if contacts else ""
                    for m in messages:
                        if m.get("type") == "text":
                            results.append({
                                "from": m["from"],
                                "text": m["text"]["body"],
                                "wa_id": m["id"],
                                "name": name,
                            })
        except Exception as e:
            log.error("Error parsing WhatsApp payload: %s", e)
        return results

    def verify_webhook(self, mode: str, token: str, challenge: str) -> str | None:
        if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
            return challenge
        return None


whatsapp_service = WhatsAppService()
