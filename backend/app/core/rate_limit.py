import hashlib
import math
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

import redis
from fastapi import HTTPException, Request, status

from app.core.config import get_redis_url


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with optional Redis backing."""

    def __init__(self, clock: Callable[[], float] | None = None) -> None:
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._redis_client: redis.Redis | None = None

    def _get_redis(self) -> redis.Redis | None:
        if os.getenv("RATE_LIMIT_BACKEND", "memory").strip().lower() != "redis":
            return None
        if self._redis_client is None:
            self._redis_client = redis.Redis.from_url(
                get_redis_url(),
                decode_responses=True,
                socket_connect_timeout=1.0,
            )
        return self._redis_client

    def check(
        self,
        scope: str,
        client_key: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record an attempt and return (allowed, retry_after_seconds)."""
        redis_client = self._get_redis()
        if redis_client is not None:
            try:
                epoch_bucket = int(time.time() // window_seconds)
                redis_key = f"devmind:rl:{scope}:{client_key}:{epoch_bucket}"
                count = int(redis_client.incr(redis_key))
                if count == 1:
                    redis_client.expire(redis_key, window_seconds)
                if count > max_requests:
                    ttl = int(redis_client.ttl(redis_key))
                    return False, max(1, ttl if ttl > 0 else window_seconds)
                return True, 0
            except redis.RedisError:
                # Fail over gracefully to in-memory limiting rather than taking down the API
                pass

        now = self._clock()
        cutoff = now - window_seconds
        bucket_key = (scope, client_key)

        with self._lock:
            entries = self._buckets[bucket_key]
            while entries and entries[0] <= cutoff:
                entries.popleft()

            if len(entries) >= max_requests:
                retry_after = max(1, math.ceil(entries[0] + window_seconds - now))
                return False, retry_after

            entries.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear in-memory rate-limit counters (primarily for test isolation)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def extract_client_key(request: Request, per_user: bool = False) -> str:
    """Identify the caller by forwarded IP and (when requested) hashed Bearer token."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip_addr = forwarded or (request.client.host if request.client else "unknown")

    if per_user:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header:
            digest = hashlib.sha256(auth_header.encode("utf-8")).hexdigest()[:16]
            return f"user:{digest}"

    return f"ip:{ip_addr}"


def rate_limit(
    scope: str,
    max_requests: int,
    window_seconds: int = 60,
    per_user: bool = False,
) -> Callable[[Request], None]:
    """Build a FastAPI Depends(...) guard enforcing per-IP or per-user request quotas."""

    def dependency(request: Request) -> None:
        client_key = extract_client_key(request, per_user=per_user)
        allowed, retry_after = rate_limiter.check(
            scope=scope,
            client_key=client_key,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {scope}. Try again in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
