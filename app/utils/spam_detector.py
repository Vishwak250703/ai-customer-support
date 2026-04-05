"""
Spam / abuse detection.
Rate limiting is delegated to RateLimiter (Redis-backed with in-memory fallback).
"""
import re
from app.utils.rate_limiter import rate_limiter
from app.utils.logger import get_logger

log = get_logger(__name__)

SPAM_PATTERNS = [
    r"(.)\1{9,}",                                         # 10+ repeated chars
    r"(?i)(buy now|click here|free money|win prize)",     # known spam phrases
]


def is_spam(message: str, session_id: str) -> bool:
    from app.config import settings
    # Rate-limit check (Redis or in-memory)
    if rate_limiter.is_rate_limited(session_id, limit=settings.RATE_LIMIT_PER_MINUTE, window=60):
        log.warning("Rate limit exceeded for session %s", session_id)
        return True

    # Pattern matching
    for pattern in SPAM_PATTERNS:
        if re.search(pattern, message):
            log.warning("Spam pattern matched for session %s", session_id)
            return True

    return False
