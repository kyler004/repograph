from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.core.rate_limit import (
    RateLimitExceededError,
    check_key_rate_limit,
    reset_rate_limiter_state,
)
from app.core.redis_client import get_shared_redis_client
from app.schemas.ai import BlastDirection, ImpactBriefResponse

logger = logging.getLogger(__name__)

_RATE_LIMIT_WINDOW_SECONDS = 60
_MAX_MEMORY_CACHE_ENTRIES = 512


@dataclass
class _SingleflightEntry:
    task: asyncio.Task[ImpactBriefResponse]
    waiters: int = 0


_ai_redis_override: Any | None = None
_ai_redis_override_set: bool = False

_memory_brief_cache: dict[str, tuple[float, str]] = {}
_semaphores: dict[tuple[int, int], asyncio.Semaphore] = {}
_circuit_breakers: dict[str, tuple[int, float]] = {}
_singleflight_tasks: dict[tuple[int, str], _SingleflightEntry] = {}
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


def set_ai_redis_client(client: Any | None) -> None:
    global _ai_redis_override, _ai_redis_override_set
    _ai_redis_override = client
    _ai_redis_override_set = client is not None


def get_ai_redis_client(settings: Settings | None = None) -> Any | None:
    if _ai_redis_override_set:
        return _ai_redis_override
    return get_shared_redis_client(settings)


async def close_ai_redis_client() -> None:
    global _ai_redis_override, _ai_redis_override_set
    client = _ai_redis_override
    _ai_redis_override = None
    _ai_redis_override_set = False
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
    global _ai_redis_override, _ai_redis_override_set, _last_redis_warn_at
    _memory_brief_cache.clear()
    _semaphores.clear()
    _circuit_breakers.clear()
    _singleflight_tasks.clear()
    _ai_redis_override = None
    _ai_redis_override_set = False
    _last_redis_warn_at = 0.0
    reset_rate_limiter_state()


async def check_ai_rate_limit(user_id: UUID | str) -> None:
    settings = get_settings()
    limit = settings.AI_RATE_LIMIT_PER_MINUTE
    key = f"ai:ratelimit:v1:{user_id}"

    try:
        await check_key_rate_limit(
            key,
            limit,
            window_seconds=_RATE_LIMIT_WINDOW_SECONDS,
            redis_client=get_ai_redis_client(settings),
            use_shared_redis=False,
        )
    except RateLimitExceededError as exc:
        raise AIRateLimitExceededError(retry_after=exc.retry_after) from exc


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
async def acquire_llm_slot(
    wait_timeout: float = 2.0,
    *,
    provider_count: int = 1,
) -> AsyncIterator[None]:
    settings = get_settings()
    limit = settings.AI_MAX_CONCURRENT_REQUESTS
    redis_client = get_ai_redis_client(settings)

    if (
        redis_client is not None
        and callable(getattr(redis_client, "eval", None))
        and callable(getattr(redis_client, "zrem", None))
    ):
        slot_key = "ai:llm:slots:v1"
        lease_seconds = max(15, int(settings.AI_TIMEOUT_SECONDS * max(1, provider_count)) + 15)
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


_CIRCUIT_FAIL_LUA = """
local failures = redis.call("INCR", KEYS[1])
redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1]))
if failures >= tonumber(ARGV[2]) then
    redis.call("SETEX", KEYS[2], tonumber(ARGV[3]), "1")
    redis.call("DEL", KEYS[1])
    return 1
end
return 0
"""


def _supports_circuit_redis(redis_client: Any | None) -> bool:
    return redis_client is not None and all(
        callable(getattr(redis_client, attr, None))
        for attr in ("get", "incr", "expire", "setex", "delete")
    )


async def get_provider_circuit_state(provider: str) -> tuple[bool, int | None]:
    settings = get_settings()
    if settings.AI_CIRCUIT_BREAKER_THRESHOLD <= 0:
        return False, None

    redis_client = get_ai_redis_client(settings)
    if _supports_circuit_redis(redis_client):
        open_key = f"ai:cb:v1:open:{provider}"
        try:
            if callable(getattr(redis_client, "ttl", None)):
                ttl = int(await redis_client.ttl(open_key))
                if ttl > 0:
                    return True, ttl
                if ttl == -1:
                    return True, settings.AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS
                if ttl == -2:
                    return False, None
            val = await redis_client.get(open_key)
            if val:
                return True, settings.AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS
            return False, None
        except (RedisError, OSError, TimeoutError, ValueError, TypeError) as exc:
            _warn_redis_throttled("Redis circuit breaker read failed; using local state", exc)

    state = _circuit_breakers.get(provider)
    if state is None:
        return False, None
    _failures, open_until = state
    now = time.monotonic()
    if open_until > now:
        return True, max(1, math.ceil(open_until - now))
    if open_until > 0.0:
        _circuit_breakers.pop(provider, None)
    return False, None


async def is_provider_circuit_open(provider: str) -> bool:
    is_open, _retry_after = await get_provider_circuit_state(provider)
    return is_open


async def record_provider_success(provider: str) -> None:
    _circuit_breakers.pop(provider, None)
    redis_client = get_ai_redis_client()
    if _supports_circuit_redis(redis_client):
        try:
            await redis_client.delete(
                f"ai:cb:v1:fail:{provider}",
                f"ai:cb:v1:open:{provider}",
            )
        except (RedisError, OSError, TimeoutError) as exc:
            _warn_redis_throttled("Redis circuit breaker reset failed; continuing", exc)


async def record_provider_failure(provider: str) -> bool:
    settings = get_settings()
    threshold = settings.AI_CIRCUIT_BREAKER_THRESHOLD
    if threshold <= 0:
        return False
    cooldown = settings.AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS

    redis_client = get_ai_redis_client(settings)
    if _supports_circuit_redis(redis_client):
        fail_key = f"ai:cb:v1:fail:{provider}"
        open_key = f"ai:cb:v1:open:{provider}"
        try:
            if callable(getattr(redis_client, "eval", None)):
                res = await redis_client.eval(
                    _CIRCUIT_FAIL_LUA,
                    2,
                    fail_key,
                    open_key,
                    max(cooldown * 2, 120),
                    threshold,
                    cooldown,
                )
                return int(res) == 1
            failures = int(await redis_client.incr(fail_key))
            await redis_client.expire(fail_key, max(cooldown * 2, 120))
            if failures >= threshold:
                await redis_client.setex(open_key, cooldown, "1")
                await redis_client.delete(fail_key)
                return True
            return False
        except (RedisError, OSError, TimeoutError, ValueError, TypeError) as exc:
            _warn_redis_throttled("Redis circuit breaker write failed; using local state", exc)

    prev_failures, open_until = _circuit_breakers.get(provider, (0, 0.0))
    if open_until > 0.0 and open_until <= time.monotonic():
        prev_failures = 0
    failures = prev_failures + 1
    if failures >= threshold:
        _circuit_breakers[provider] = (0, time.monotonic() + cooldown)
        return True
    _circuit_breakers[provider] = (failures, 0.0)
    return False


async def coalesce_brief_generation(
    cache_key: str,
    factory: Callable[[], Awaitable[ImpactBriefResponse]],
) -> tuple[ImpactBriefResponse, bool]:
    if get_settings().AI_CACHE_TTL_SECONDS <= 0:
        return await factory(), False

    loop = asyncio.get_running_loop()
    sf_key = (id(loop), cache_key)
    entry = _singleflight_tasks.get(sf_key)
    coalesced = entry is not None
    if entry is None:
        task = loop.create_task(factory())
        entry = _SingleflightEntry(task=task, waiters=0)
        _singleflight_tasks[sf_key] = entry

        def _on_done(done_task: asyncio.Task[ImpactBriefResponse]) -> None:
            if _singleflight_tasks.get(sf_key) is entry:
                _singleflight_tasks.pop(sf_key, None)
            if not done_task.cancelled():
                done_task.exception()

        task.add_done_callback(_on_done)

    entry.waiters += 1
    try:
        result = await asyncio.shield(entry.task)
        return result, coalesced
    except asyncio.CancelledError:
        if entry.waiters <= 1 and not entry.task.done():
            if _singleflight_tasks.get(sf_key) is entry:
                _singleflight_tasks.pop(sf_key, None)
            entry.task.cancel()
        raise
    finally:
        entry.waiters = max(0, entry.waiters - 1)
        if entry.task.done() and _singleflight_tasks.get(sf_key) is entry:
            _singleflight_tasks.pop(sf_key, None)
