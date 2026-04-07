"""
Helpdesk integration endpoints — test connection, get provider status.
"""
from fastapi import APIRouter, Depends
from app.api.auth import require_admin

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/helpdesk/test")
def test_helpdesk_connection(_=Depends(require_admin)):
    """Test the configured helpdesk API credentials. Returns {ok, provider, user/error}."""
    from app.services.helpdesk_service import helpdesk_service
    return helpdesk_service.test_connection()


@router.get("/helpdesk/status")
def helpdesk_status(_=Depends(require_admin)):
    """Return the currently configured helpdesk provider (no secrets)."""
    from app.config import settings
    from app.services.settings_service import settings_service
    provider = settings_service.get("helpdesk_provider") or settings.HELPDESK_PROVIDER or ""
    return {
        "provider": provider,
        "zendesk_configured": bool(settings.ZENDESK_SUBDOMAIN and settings.ZENDESK_API_TOKEN),
        "freshdesk_configured": bool(settings.FRESHDESK_DOMAIN and settings.FRESHDESK_API_KEY),
    }
