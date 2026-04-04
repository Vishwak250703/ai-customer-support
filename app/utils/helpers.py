import uuid
import hashlib
from datetime import datetime, timezone
from typing import Optional


def generate_session_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_string(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def truncate(text: str, max_len: int = 200) -> str:
    return text if len(text) <= max_len else text[:max_len] + "…"


def safe_json_loads(s: str) -> Optional[dict]:
    import json
    try:
        return json.loads(s)
    except Exception:
        return None
