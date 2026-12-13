from __future__ import annotations

import asyncio
from typing import Any

from redis.asyncio import Redis

from app.core.config import Settings, get_settings

_shared_redis_client: Any | None = None
_shared_redis_loop_id: int | None = None
_shared_redis_injected: bool = False


def set_shared_redis_client(client: Any | None) -> None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    _shared_redis_client = client
    _shared_redis_loop_id = None
    _shared_redis_injected = client is not None


def get_shared_redis_client(
    settings: Settings | None = None,
    *,
    allow_in_eager: bool = False,
) -> Any | None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    cfg = settings or get_settings()
    if _shared_redis_injected:
        return _shared_redis_client
    if cfg.CELERY_TASK_ALWAYS_EAGER and not allow_in_eager:
        return None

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


async def close_shared_redis_client() -> None:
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


def reset_shared_redis_client() -> None:
    global _shared_redis_client, _shared_redis_loop_id, _shared_redis_injected
    _shared_redis_client = None
    _shared_redis_loop_id = None
    _shared_redis_injected = False
