from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import secrets
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.schemas.ai import BlastDirection, ImpactBriefResponse

logger = logging.getLogger(__name__)

_RATE_LIMIT_WINDOW_SECONDS = 60
_MAX_MEMORY_RATE_KEYS = 10_000
_MAX_MEMORY_CACHE_ENTRIES = 512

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

_shared_redis_client: Any | None = None
_shared_redis_loop_id: int | None = None
_shared_redis_injected: bool = False

_memory_rate_windows: dict[str, deque[float]] = {}
_memory_brief_cache: dict[str, tuple[float, str]] = {}
_semaphores: dict[tuple[int, int], asyncio.Semaphore] = {}
_last_redis_warn_at: float = 0.0


class AIRateLimitExceededError(Exception):
    def __init__(self, retry_after: int = 60) -> None:
        self.retry_after = max(1, int(retry_after))
        super().__init__(f"AI rate limit exceeded (retry after {self.retry_after}s)")


class AIConcurrencyLimitError(Exception):
    pass


def _warn_redis_throttled(message: str, exc: Exception) -> None:
    global _last_redis_warn_at
    now = time.monotonic()
    if now - _last_redis_warn_at >= 60.0:
        _last_redis_warn_at = now
        logger.warning("%s: %s", message, exc)


def _use_redis(settings: Settings) -> bool:
    if _shared_redis_injected:
        return _shared_redis_client is not None
    return not settings.CELERY_TASK_ALWAYS_EAGER


def set_ai_redis_client(client: Any | None) -> None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    _shared_redis_client = client
    _shared_redis_loop_id = None
    _shared_redis_injected = client is not None


def get_ai_redis_client(settings: Settings | None = None) -> Any | None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    cfg = settings or get_settings()
    if not _use_redis(cfg):
        return None
    if _shared_redis_injected:
        return _shared_redis_client

    try:
        loop_id: int | None = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = None

    if _shared_redis_client is None or (
        _shared_redis_loop_id is not None and _shared_redis_loop_id != loop_id
    ):
        _shared_redis_client = Redis.from_url(
            cfg.REDIS_URL,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
            decode_responses=True,
        )
        _shared_redis_loop_id = loop_id
        _shared_redis_injected = False
    return _shared_redis_client


async def close_ai_redis_client() -> None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    client = _shared_redis_client
    _shared_redis_client = None
    _shared_redis_loop_id = None
    _shared_redis_injected = False
    if client is not None:
        aclose = getattr(client, "aclose", None)
        if callable(aclose):
            await aclose()
        else:
            close = getattr(client, "close", None)
            if callable(close):
                maybe_coro = close()
                if asyncio.iscoroutine(maybe_coro):
                    await maybe_coro


def reset_ai_guardrails_state() -> None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected, _last_redis_warn_at
    _memory_rate_windows.clear()
    _memory_brief_cache.clear()
    _semaphores.clear()
    _shared_redis_client = None
    _shared_redis_loop_id = None
    _shared_redis_injected = False
    _last_redis_warn_at = 0.0


def _check_memory_rate_limit(key: str, limit: int) -> None:
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SECONDS
    bucket = _memory_rate_windows.get(key)
    if bucket is None:
        if len(_memory_rate_windows) >= _MAX_MEMORY_RATE_KEYS:
            oldest_key = next(iter(_memory_rate_windows))
            _memory_rate_windows.pop(oldest_key, None)
        bucket = deque()
        _memory_rate_windows[key] = bucket

    while bucket and bucket[0] <= cutoff:
        bucket.popleft()

    if len(bucket) >= limit:
        retry_after = max(1, math.ceil(_RATE_LIMIT_WINDOW_SECONDS - (now - bucket[0])))
        raise AIRateLimitExceededError(retry_after=retry_after)

    bucket.append(now)


async def check_ai_rate_limit(user_id: UUID | str) -> None:
    settings = get_settings()
    limit = settings.AI_RATE_LIMIT_PER_MINUTE
    key = f"ai:ratelimit:v1:{user_id}"

    redis_client = get_ai_redis_client(settings)
    if redis_client is not None:
        try:
            result = await redis_client.eval(
                _RATE_LIMIT_LUA,
                1,
                key,
                _RATE_LIMIT_WINDOW_SECONDS,
            )
            current = int(result[0])
            ttl = int(result[1])
            if current > limit:
                raise AIRateLimitExceededError(retry_after=max(1, ttl))
            return
        except AIRateLimitExceededError:
            raise
        except (RedisError, OSError, TimeoutError, ValueError, TypeError, IndexError) as exc:
            _warn_redis_throttled(
                "Redis AI rate limiter unavailable; using in-memory fallback",
                exc,
            )

    _check_memory_rate_limit(key, limit)


_LLM_SLOT_ACQUIRE_LUA = """
redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", tonumber(ARGV[1]))
local count = redis.call("ZCARD", KEYS[1])
if count < tonumber(ARGV[2]) then
    redis.call("ZADD", KEYS[1], tonumber(ARGV[3]), ARGV[4])
    redis.call("EXPIRE", KEYS[1], tonumber(ARGV[5]))
    return 1
end
return 0
"""


@asynccontextmanager
async def acquire_llm_slot(wait_timeout: float = 2.0) -> AsyncIterator[None]:
    settings = get_settings()
    limit = settings.AI_MAX_CONCURRENT_REQUESTS
    redis_client = get_ai_redis_client(settings)

    if redis_client is not None and callable(getattr(redis_client, "zrem", None)):
        slot_key = "ai:llm:slots:v1"
        lease_seconds = max(10, int(settings.AI_TIMEOUT_SECONDS) + 15)
        ttl_seconds = lease_seconds + 5
        token = secrets.token_hex(16)
        deadline = time.monotonic() + wait_timeout
        acquired_distributed = False
        redis_failed = False

        while True:
            now_ts = time.time()
            expire_at = now_ts + lease_seconds
            try:
                res = await redis_client.eval(
                    _LLM_SLOT_ACQUIRE_LUA,
                    1,
                    slot_key,
                    now_ts,
                    limit,
                    expire_at,
                    token,
                    ttl_seconds,
                )
                if int(res) == 1:
                    acquired_distributed = True
                    break
            except (RedisError, OSError, TimeoutError, ValueError, TypeError) as exc:
                _warn_redis_throttled(
                    "Redis AI concurrency limiter unavailable; using local semaphore fallback",
                    exc,
                )
                redis_failed = True
                break

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AIConcurrencyLimitError("AI LLM concurrency limit reached")
            await asyncio.sleep(min(0.05, max(0.005, remaining)))

        if acquired_distributed:
            try:
                yield
            finally:
                try:
                    await redis_client.zrem(slot_key, token)
                except (RedisError, OSError, TimeoutError) as exc:
                    _warn_redis_throttled("Failed releasing Redis AI concurrency slot", exc)
            return
        if not redis_failed:
            raise AIConcurrencyLimitError("AI LLM concurrency limit reached")

    loop_id = id(asyncio.get_running_loop())
    sem_key = (loop_id, limit)

    sem = _semaphores.get(sem_key)
    if sem is None:
        if len(_semaphores) >= 32:
            _semaphores.clear()
        sem = asyncio.Semaphore(limit)
        _semaphores[sem_key] = sem

    try:
        await asyncio.wait_for(sem.acquire(), timeout=wait_timeout)
    except TimeoutError as exc:
        raise AIConcurrencyLimitError("AI LLM concurrency limit reached") from exc

    try:
        yield
    finally:
        sem.release()


def build_brief_cache_key(
    *,
    node_id: UUID,
    direction: BlastDirection,
    depth: int,
    max_nodes: int = 250,
    change_description: str | None,
    repo_fingerprint: list[tuple[str, str | None, str | None]],
    provider_targets: list[tuple[str, str]],
    spec_hash: str,
) -> str:
    canonical = {
        "node_id": str(node_id),
        "direction": direction,
        "depth": depth,
        "max_nodes": max_nodes,
        "change_description": (change_description or "").strip(),
        "repo_fingerprint": [list(item) for item in repo_fingerprint],
        "provider_targets": [list(item) for item in provider_targets],
        "spec_hash": spec_hash,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return f"ai:brief:v2:{digest}"


async def get_cached_brief(cache_key: str) -> ImpactBriefResponse | None:
    settings = get_settings()
    if settings.AI_CACHE_TTL_SECONDS <= 0:
        return None

    raw: str | None = None
    redis_client = get_ai_redis_client(settings)
    if redis_client is not None:
        try:
            value = await redis_client.get(cache_key)
            if isinstance(value, bytes):
                raw = value.decode("utf-8", errors="replace")
            elif isinstance(value, str):
                raw = value
        except (RedisError, OSError, TimeoutError) as exc:
            _warn_redis_throttled("Redis AI cache read failed; skipping cache", exc)
            return None
    else:
        entry = _memory_brief_cache.get(cache_key)
        if entry is not None:
            expires_at, cached_raw = entry
            if time.monotonic() < expires_at:
                raw = cached_raw
            else:
                _memory_brief_cache.pop(cache_key, None)

    if not raw:
        return None

    try:
        parsed = ImpactBriefResponse.model_validate_json(raw)
    except ValidationError:
        return None
    return parsed if parsed.source_mode == "llm" else None


async def set_cached_brief(cache_key: str, brief: ImpactBriefResponse) -> None:
    if brief.source_mode != "llm":
        return

    settings = get_settings()
    ttl = settings.AI_CACHE_TTL_SECONDS
    if ttl <= 0:
        return

    payload = brief.model_dump_json()
    redis_client = get_ai_redis_client(settings)
    if redis_client is not None:
        try:
            await redis_client.setex(cache_key, ttl, payload)
        except (RedisError, OSError, TimeoutError) as exc:
            _warn_redis_throttled("Redis AI cache write failed; continuing", exc)
        return

    now = time.monotonic()
    if len(_memory_brief_cache) >= _MAX_MEMORY_CACHE_ENTRIES:
        expired_keys = [k for k, (exp, _) in _memory_brief_cache.items() if exp <= now]
        for k in expired_keys:
            _memory_brief_cache.pop(k, None)
        while len(_memory_brief_cache) >= _MAX_MEMORY_CACHE_ENTRIES:
            oldest_key = next(iter(_memory_brief_cache))
            _memory_brief_cache.pop(oldest_key, None)
    _memory_brief_cache[cache_key] = (now + ttl, payload)
