from __future__ import annotations

import logging
import secrets
from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

from redis import Redis
from redis.exceptions import RedisError

from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SyncSessionLocal
from app.indexer.pipeline import (
    index_repository,
    prune_expired_records,
    reap_stale_index_runs,
)

logger = logging.getLogger(__name__)

_UNLOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
end
return 0
"""


@contextmanager
def _try_repo_redis_lock(repo_id: UUID) -> Iterator[bool]:
    """Acquire a non-blocking per-repo distributed Redis lock to prevent worker starvation."""
    if celery_app.conf.task_always_eager:
        yield True
        return

    settings = get_settings()
    ttl = settings.INDEX_TASK_TIME_LIMIT_SECONDS + 30
    lock_key = f"repograph:lock:repo:{repo_id}"
    token = secrets.token_hex(16)
    client: Redis | None = None
    acquired = False

    try:
        client = Redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
            decode_responses=True,
        )
        acquired = bool(client.set(lock_key, token, nx=True, ex=ttl))
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning("Redis repo lock unavailable (%s); falling back to DB advisory lock", exc)
        yield True
        return

    if not acquired:
        try:
            client.close()
        except Exception:
            pass
        yield False
        return

    try:
        yield True
    finally:
        if client is not None:
            try:
                client.eval(_UNLOCK_LUA, 1, lock_key, token)
            except (RedisError, OSError, TimeoutError):
                logger.warning("Failed releasing Redis lock for repo %s", repo_id)
            finally:
                try:
                    client.close()
                except Exception:
                    pass


@celery_app.task(name="repograph.index_repository", bind=True, max_retries=6)
def index_repository_task(
    self,
    repo_id_str: str,
    run_id_str: str | None = None,
    force_full: bool = False,
) -> dict:
    repo_id = UUID(repo_id_str)
    run_id = UUID(run_id_str) if run_id_str else None

    with _try_repo_redis_lock(repo_id) as acquired:
        if not acquired:
            raise self.retry(countdown=5)

        with SyncSessionLocal() as session:
            run = index_repository(
                session=session,
                repo_id=repo_id,
                run_id=run_id,
                force_full=force_full,
            )
            return {
                "run_id": str(run.id),
                "repo_id": repo_id_str,
                "status": run.status,
                "files_scanned": run.files_scanned,
                "files_changed": run.files_changed,
                "nodes_upserted": run.nodes_upserted,
                "edges_created": run.edges_created,
            }


@celery_app.task(name="repograph.reap_stale_index_runs")
def reap_stale_index_runs_task() -> dict[str, int]:
    with SyncSessionLocal() as session:
        reaped = reap_stale_index_runs(session)
        return {"reaped": reaped}


@celery_app.task(name="repograph.prune_expired_records")
def prune_expired_records_task() -> dict[str, int]:
    with SyncSessionLocal() as session:
        return prune_expired_records(session)
