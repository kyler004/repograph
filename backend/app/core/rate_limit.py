from __future__ import annotations

import logging
import math
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.deps import AuthPrincipal, require_user
from app.core.redis_client import get_shared_redis_client

logger = logging.getLogger(__name__)

_WINDOW_SECONDS = 60
_MAX_MEMORY_KEYS = 10_000

_RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
local ttl = redis.call("TTL", KEYS[1])
if ttl < 1 then
    ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""

_memory_windows: dict[str, deque[float]] = {}
_last_warn_at: float = 0.0


class RateLimitExceededError(Exception):
    def __init__(self, retry_after: int = 60) -> None:
        self.retry_after = max(1, int(retry_after))
        super().__init__(f"Rate limit exceeded (retry after {self.retry_after}s)")


def reset_rate_limiter_state() -> None:
    global _last_warn_at
    _memory_windows.clear()
    _last_warn_at = 0.0


def _warn_throttled(message: str, exc: Exception) -> None:
    global _last_warn_at
    now = time.monotonic()
    if now - _last_warn_at >= 60.0:
        _last_warn_at = now
        logger.warning("%s: %s", message, exc)


def _check_memory_limit(key: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    bucket = _memory_windows.get(key)
    if bucket is None:
        if len(_memory_windows) >= _MAX_MEMORY_KEYS:
            oldest = next(iter(_memory_windows))
            _memory_windows.pop(oldest, None)
        bucket = deque()
        _memory_windows[key] = bucket

    while bucket and bucket[0] <= cutoff:
        bucket.popleft()

    if len(bucket) >= limit:
        retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
        raise RateLimitExceededError(retry_after=retry_after)

    bucket.append(now)


async def check_key_rate_limit(
    key: str,
    limit: int,
    *,
    window_seconds: int = _WINDOW_SECONDS,
    redis_client: Any | None = None,
    use_shared_redis: bool = True,
) -> None:
    client = (
        redis_client
        if redis_client is not None
        else (get_shared_redis_client(get_settings()) if use_shared_redis else None)
    )

    if client is not None:
        try:
            result = await client.eval(_RATE_LIMIT_LUA, 1, key, window_seconds)
            current = int(result[0])
            ttl = int(result[1])
            if current > limit:
                raise RateLimitExceededError(retry_after=max(1, ttl))
            return
        except RateLimitExceededError:
            raise
        except (RedisError, OSError, TimeoutError, ValueError, TypeError, IndexError) as exc:
            _warn_throttled("Redis rate limiter unavailable; using in-memory fallback", exc)

    _check_memory_limit(key, limit, window_seconds)


async def check_rate_limit(
    scope: str,
    subject: str,
    limit: int,
    *,
    window_seconds: int = _WINDOW_SECONDS,
) -> None:
    await check_key_rate_limit(
        f"rl:v1:{scope}:{subject}",
        limit,
        window_seconds=window_seconds,
    )


def _extract_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip() or "unknown"
    return "unknown"


def rate_limit_by_ip(scope: str, limit_attr: str) -> Callable:
    async def _dependency(request: Request) -> None:
        settings = get_settings()
        limit = int(getattr(settings, limit_attr))
        ip = _extract_client_ip(request)
        try:
            await check_rate_limit(scope, f"ip:{ip}", limit)
        except RateLimitExceededError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc

    return _dependency


def rate_limit_by_user(scope: str, limit_attr: str) -> Callable:
    async def _dependency(principal: AuthPrincipal = Depends(require_user)) -> None:
        settings = get_settings()
        limit = int(getattr(settings, limit_attr))
        try:
            await check_rate_limit(scope, f"user:{principal.user.id}", limit)
        except RateLimitExceededError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc

    return _dependency
