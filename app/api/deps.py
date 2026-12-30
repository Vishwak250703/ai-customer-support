from fastapi import HTTPException, Request

from app.config import settings
from app.services.settings_service import settings_service
from app.utils.rate_limiter import rate_limiter


def client_ip(request: Request) -> str:
    """Behind a proxy every request seems to come from the proxy, so the host's own header is used."""
    if settings.CLIENT_IP_HEADER:
        value = request.headers.get(settings.CLIENT_IP_HEADER, "")
        if value:
            return value.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_chat(request: Request) -> str:
    """Per IP, not per session: session ids are free to create."""
    ip = client_ip(request)
    per_minute = int(settings_service.get("rate_limit_per_minute", settings.RATE_LIMIT_PER_MINUTE))
    if not rate_limiter.allow(f"chat:m:{ip}", per_minute, 60) or \
            not rate_limiter.allow(f"chat:d:{ip}", settings.RATE_LIMIT_PER_DAY, 86400):
        raise HTTPException(429, "Too many messages. Please wait a moment.", headers={"Retry-After": "60"})
    return ip
