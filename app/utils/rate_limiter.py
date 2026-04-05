"""
Redis-backed sliding-window rate limiter with automatic in-memory fallback.
No Redis? Works fine — just resets on process restart.
"""
import time
from collections import defaultdict
from app.utils.logger import get_logger

log = get_logger(__name__)


class RateLimiter:
    def __init__(self):
        self._redis = None
        self._memory: dict = defaultdict(list)
        self._try_connect()

    def _try_connect(self) -> None:
        from app.config import settings
        if not settings.REDIS_URL:
            log.info("REDIS_URL not set — using in-memory rate limiter")
            return
        try:
            import redis as redis_lib
            client = redis_lib.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=3,
                socket_timeout=3,
            )
            client.ping()
            self._redis = client
            log.info("Rate limiter connected to Redis at %s", settings.REDIS_URL)
        except Exception as e:
            log.warning("Redis unavailable (%s) — falling back to in-memory rate limiter", e)
            self._redis = None

    def is_rate_limited(self, key: str, limit: int, window: int = 60) -> bool:
        """Return True if this key has exceeded `limit` calls in the last `window` seconds."""
        if self._redis is not None:
            try:
                return self._redis_check(key, limit, window)
            except Exception as e:
                log.warning("Redis rate-check failed (%s) — falling back to in-memory", e)
                self._redis = None          # stop using Redis for this run

        return self._memory_check(key, limit, window)

    # ── Backends ──────────────────────────────────────────────────────────────

    def _redis_check(self, key: str, limit: int, window: int) -> bool:
        """Sliding window via sorted set: score = timestamp, member = str(timestamp)."""
        now = time.time()
        rkey = f"rl:{key}"
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(rkey, 0, now - window)   # drop old entries
        pipe.zadd(rkey, {str(now): now})               # add current call
        pipe.zcard(rkey)                               # count in window
        pipe.expire(rkey, window + 1)                  # auto-cleanup
        results = pipe.execute()
        return int(results[2]) > limit

    def _memory_check(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        cutoff = now - window
        self._memory[key] = [t for t in self._memory[key] if t > cutoff]
        self._memory[key].append(now)
        return len(self._memory[key]) > limit


# Singleton — imported by spam_detector
rate_limiter = RateLimiter()
