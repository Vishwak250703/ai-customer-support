"""
Sliding-window counters in Redis, or in memory when Redis isn't configured.
In memory is fine for one instance; several instances need Redis to share limits.
"""
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Deque, Dict

from app.config import settings
from app.utils.logger import get_logger

log = get_logger(__name__)


class RateLimiter:
    MAX_KEYS = 20_000

    def __init__(self, redis_url: str | None = None):
        self._memory: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._redis = None
        if redis_url:
            try:
                import redis

                client = redis.from_url(redis_url, decode_responses=True,
                                        socket_connect_timeout=3, socket_timeout=3)
                client.ping()
                self._redis = client
                log.info("Rate limiter uses Redis")
            except Exception as e:
                log.warning("Redis unavailable, using memory: %s", type(e).__name__)

    def allow(self, key: str, limit: int, window: int) -> bool:
        """Counts this call. False once more than `limit` calls happened in `window` seconds."""
        return self.hit(key, window) <= limit

    def hit(self, key: str, window: int) -> int:
        return self._record(key, window, add=True)

    def count(self, key: str, window: int) -> int:
        return self._record(key, window, add=False)

    def reset(self) -> None:
        with self._lock:
            self._memory.clear()

    def _record(self, key: str, window: int, add: bool) -> int:
        now = time.time()
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(f"rl:{key}", 0, now - window)
                if add:
                    pipe.zadd(f"rl:{key}", {f"{now}:{uuid.uuid4().hex[:6]}": now})
                pipe.zcard(f"rl:{key}")
                pipe.expire(f"rl:{key}", window + 1)
                return int(pipe.execute()[-2])
            except Exception as e:
                log.warning("Redis failed, using memory: %s", type(e).__name__)
                self._redis = None
        with self._lock:
            if len(self._memory) > self.MAX_KEYS:       # don't let random IPs fill the memory
                self._memory.clear()
            calls = self._memory[key]
            while calls and calls[0] <= now - window:
                calls.popleft()
            if add:
                calls.append(now)
            return len(calls)


rate_limiter = RateLimiter(settings.REDIS_URL)
