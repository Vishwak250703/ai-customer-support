import re
from collections import defaultdict
from datetime import datetime, timedelta
from app.config import settings

# Simple in-memory rate-limiter (replace with Redis in production)
_message_counts: dict = defaultdict(list)

SPAM_PATTERNS = [
    r"(.)\1{9,}",          # 10+ repeated chars
    r"https?://\S+\s*" * 4,  # 4+ URLs
    r"(?i)(buy now|click here|free money|win prize)",
]


def is_spam(message: str, session_id: str) -> bool:
    # Rate limit
    now = datetime.utcnow()
    window = now - timedelta(minutes=1)
    _message_counts[session_id] = [
        t for t in _message_counts[session_id] if t > window
    ]
    _message_counts[session_id].append(now)

    if len(_message_counts[session_id]) > settings.RATE_LIMIT_PER_MINUTE:
        return True

    # Pattern matching
    for pattern in SPAM_PATTERNS:
        if re.search(pattern, message):
            return True

    return False
