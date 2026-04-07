"""
Helpdesk integration service — creates tickets in Zendesk or Freshdesk
when a human handoff is triggered. Uses only stdlib (urllib) — no extra deps.
"""
import base64
import json
import threading
import urllib.request
import urllib.error
from typing import Optional, Tuple

from app.utils.logger import get_logger

log = get_logger(__name__)


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


class HelpdeskService:

    # ── Public API ────────────────────────────────────────────────────────────

    def create_ticket_async(
        self,
        handoff_id: str,
        session_id: str,
        customer_name: str,
        customer_phone: str,
        reason: str,
        channel: str,
    ) -> None:
        """Fire-and-forget: create ticket in background, then write IDs back to DB."""
        t = threading.Thread(
            target=self._create_and_save,
            args=(handoff_id, session_id, customer_name, customer_phone, reason, channel),
            daemon=True,
        )
        t.start()

    def test_connection(self) -> dict:
        """Test helpdesk API credentials. Returns {ok, provider, error}."""
        from app.config import settings
        provider = settings.HELPDESK_PROVIDER

        if not provider:
            return {"ok": False, "provider": None, "error": "No helpdesk provider configured"}

        if provider == "zendesk":
            return self._test_zendesk(settings)
        elif provider == "freshdesk":
            return self._test_freshdesk(settings)

        return {"ok": False, "provider": provider, "error": f"Unknown provider: {provider}"}

    # ── Internal ──────────────────────────────────────────────────────────────

    def _create_and_save(
        self,
        handoff_id: str,
        session_id: str,
        customer_name: str,
        customer_phone: str,
        reason: str,
        channel: str,
    ) -> None:
        ticket_id, ticket_url, provider = self._create_ticket(
            session_id, customer_name, customer_phone, reason, channel
        )
        if ticket_id:
            self._save_ticket_to_handoff(handoff_id, ticket_id, ticket_url, provider)

    def _create_ticket(
        self,
        session_id: str,
        customer_name: str,
        customer_phone: str,
        reason: str,
        channel: str,
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Returns (ticket_id, ticket_url, provider) or (None, None, None)."""
        from app.config import settings
        provider = settings.HELPDESK_PROVIDER

        subject = f"[Support Handoff] Customer via {channel} — {session_id[:8]}"
        body = (
            f"A customer has been escalated to human support.\n\n"
            f"Session ID : {session_id}\n"
            f"Channel    : {channel}\n"
            f"Customer   : {customer_name or 'Unknown'}\n"
            f"Phone      : {customer_phone or 'N/A'}\n"
            f"Reason     : {reason}\n"
        )

        if provider == "zendesk":
            tid, turl = self._create_zendesk_ticket(subject, body, settings)
            return tid, turl, "zendesk"
        elif provider == "freshdesk":
            tid, turl = self._create_freshdesk_ticket(subject, body, settings)
            return tid, turl, "freshdesk"

        return None, None, None

    def _create_zendesk_ticket(
        self, subject: str, body: str, settings
    ) -> Tuple[Optional[str], Optional[str]]:
        if not all([settings.ZENDESK_SUBDOMAIN, settings.ZENDESK_EMAIL, settings.ZENDESK_API_TOKEN]):
            log.warning("Zendesk credentials not fully configured")
            return None, None

        url = f"https://{settings.ZENDESK_SUBDOMAIN}.zendesk.com/api/v2/tickets.json"
        credentials = _b64(f"{settings.ZENDESK_EMAIL}/token:{settings.ZENDESK_API_TOKEN}")
        payload = json.dumps({
            "ticket": {
                "subject": subject,
                "comment": {"body": body},
                "priority": "normal",
                "type": "question",
            }
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                tid = str(data["ticket"]["id"])
                turl = f"https://{settings.ZENDESK_SUBDOMAIN}.zendesk.com/agent/tickets/{tid}"
                log.info("Zendesk ticket created: %s", tid)
                return tid, turl
        except Exception as e:
            log.warning("Zendesk ticket creation failed: %s", e)
            return None, None

    def _create_freshdesk_ticket(
        self, subject: str, body: str, settings
    ) -> Tuple[Optional[str], Optional[str]]:
        if not all([settings.FRESHDESK_DOMAIN, settings.FRESHDESK_API_KEY]):
            log.warning("Freshdesk credentials not fully configured")
            return None, None

        url = f"https://{settings.FRESHDESK_DOMAIN}.freshdesk.com/api/v2/tickets"
        credentials = _b64(f"{settings.FRESHDESK_API_KEY}:X")
        payload = json.dumps({
            "subject": subject,
            "description": body.replace("\n", "<br>"),
            "email": "chatbot@support.ai",
            "priority": 2,
            "status": 2,
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                tid = str(data["id"])
                turl = f"https://{settings.FRESHDESK_DOMAIN}.freshdesk.com/helpdesk/tickets/{tid}"
                log.info("Freshdesk ticket created: %s", tid)
                return tid, turl
        except Exception as e:
            log.warning("Freshdesk ticket creation failed: %s", e)
            return None, None

    def _save_ticket_to_handoff(
        self, handoff_id: str, ticket_id: str, ticket_url: str, provider: str
    ) -> None:
        from app.database import SessionLocal
        from app.models.db_models import Handoff
        db = SessionLocal()
        try:
            h = db.query(Handoff).filter_by(id=handoff_id).first()
            if h:
                h.external_ticket_id = ticket_id
                h.external_ticket_url = ticket_url
                h.helpdesk_provider = provider
                db.commit()
                log.info("Saved ticket %s to handoff %s", ticket_id, handoff_id)
        except Exception as e:
            log.warning("Failed to save ticket info to handoff: %s", e)
        finally:
            db.close()

    # ── Connection tests ──────────────────────────────────────────────────────

    def _test_zendesk(self, settings) -> dict:
        if not all([settings.ZENDESK_SUBDOMAIN, settings.ZENDESK_EMAIL, settings.ZENDESK_API_TOKEN]):
            return {"ok": False, "provider": "zendesk", "error": "Missing credentials"}

        url = f"https://{settings.ZENDESK_SUBDOMAIN}.zendesk.com/api/v2/users/me.json"
        credentials = _b64(f"{settings.ZENDESK_EMAIL}/token:{settings.ZENDESK_API_TOKEN}")
        req = urllib.request.Request(url, headers={"Authorization": f"Basic {credentials}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                return {
                    "ok": True,
                    "provider": "zendesk",
                    "user": data.get("user", {}).get("email"),
                }
        except urllib.error.HTTPError as e:
            return {"ok": False, "provider": "zendesk", "error": f"HTTP {e.code}: {e.reason}"}
        except Exception as e:
            return {"ok": False, "provider": "zendesk", "error": str(e)}

    def _test_freshdesk(self, settings) -> dict:
        if not all([settings.FRESHDESK_DOMAIN, settings.FRESHDESK_API_KEY]):
            return {"ok": False, "provider": "freshdesk", "error": "Missing credentials"}

        url = f"https://{settings.FRESHDESK_DOMAIN}.freshdesk.com/api/v2/agents/me"
        credentials = _b64(f"{settings.FRESHDESK_API_KEY}:X")
        req = urllib.request.Request(url, headers={"Authorization": f"Basic {credentials}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                return {
                    "ok": True,
                    "provider": "freshdesk",
                    "user": data.get("contact", {}).get("email"),
                }
        except urllib.error.HTTPError as e:
            return {"ok": False, "provider": "freshdesk", "error": f"HTTP {e.code}: {e.reason}"}
        except Exception as e:
            return {"ok": False, "provider": "freshdesk", "error": str(e)}


helpdesk_service = HelpdeskService()
