from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import anyio
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.git_url import canonicalize_git_url, validate_git_url_network
from app.indexer.git_sync import GitWorkspaceManager
from app.indexer.tasks import index_repository_task
from app.models.repository import IndexRun, Repository
from app.schemas.repo import RepoOut, RepoUpdate


def build_repo_out(
    repo: Repository,
    *,
    node_count: int = 0,
    edge_count: int = 0,
    endpoint_count: int = 0,
) -> RepoOut:
    return RepoOut(
        id=repo.id,
        name=repo.name,
        git_url=repo.git_url,
        default_branch=repo.default_branch,
        last_indexed_commit=repo.last_indexed_commit,
        status=repo.status,
        last_error=repo.last_error,
        node_count=int(node_count),
        edge_count=int(edge_count),
        endpoint_count=int(endpoint_count),
        has_auth_token=bool(repo.auth_token),
        has_webhook_secret=bool(repo.webhook_secret),
        created_at=repo.created_at,
        updated_at=repo.updated_at,
    )


async def list_repositories_with_counts(session: AsyncSession) -> list[RepoOut]:
    repos = list(
        (
            await session.scalars(
                select(Repository)
                .order_by(Repository.created_at.asc())
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    return [
        build_repo_out(
            repo,
            node_count=int(repo.node_count or 0),
            edge_count=int(repo.edge_count or 0),
            endpoint_count=int(repo.endpoint_count or 0),
        )
        for repo in repos
    ]


async def get_repository_out(session: AsyncSession, repo_id: UUID) -> RepoOut | None:
    repo = await session.scalar(
        select(Repository)
        .where(Repository.id == repo_id)
        .execution_options(populate_existing=True)
    )
    if repo is None:
        return None
    return build_repo_out(
        repo,
        node_count=int(repo.node_count or 0),
        edge_count=int(repo.edge_count or 0),
        endpoint_count=int(repo.endpoint_count or 0),
    )


async def enqueue_index_run(
    session: AsyncSession,
    repo: Repository,
    *,
    trigger: str,
    force_full: bool = False,
    mark_indexing: bool = True,
    refresh_after_dispatch: bool = False,
    dispatch_fn: Callable[[str, str, bool], Any] | None = None,
) -> IndexRun:
    settings = get_settings()
    if not force_full and not settings.CELERY_TASK_ALWAYS_EAGER:
        existing_queued = await session.scalar(
            select(IndexRun)
            .where(
                IndexRun.repo_id == repo.id,
                IndexRun.status == "queued",
            )
            .order_by(IndexRun.started_at.desc())
            .limit(1)
        )
        if existing_queued is not None:
            return existing_queued

    run = IndexRun(repo_id=repo.id, trigger=trigger, status="queued")
    session.add(run)
    if mark_indexing:
        repo.status = "indexing"
    await session.commit()
    await session.refresh(run)

    repo_id_val = repo.id
    run_id_val = run.id
    task_dispatch = dispatch_fn or index_repository_task.delay

    if settings.CELERY_TASK_ALWAYS_EAGER:
        task_dispatch(str(repo_id_val), str(run_id_val), force_full)
    else:
        try:
            await anyio.to_thread.run_sync(
                task_dispatch, str(repo_id_val), str(run_id_val), force_full
            )
        except Exception as exc:
            err_msg = f"Failed to enqueue indexing job: {exc}"[:1000]
            now = datetime.now(timezone.utc)
            run_row = await session.get(IndexRun, run_id_val)
            if run_row is not None:
                run_row.status = "failed"
                run_row.error_message = err_msg
                run_row.finished_at = now
            repo_row = await session.get(Repository, repo_id_val)
            if repo_row is not None:
                repo_row.status = "failed"
                repo_row.last_error = err_msg
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Task queue unavailable; indexing job could not be queued.",
            ) from exc

    if refresh_after_dispatch:
        session.expire_all()
        return (await session.get(IndexRun, run_id_val)) or run
    return run


async def delete_repository_and_workspace(
    session: AsyncSession,
    repo: Repository,
) -> None:
    repo_id = repo.id
    await session.delete(repo)
    await session.commit()
    await anyio.to_thread.run_sync(GitWorkspaceManager().delete_workspace, repo_id)


async def update_repository(
    session: AsyncSession,
    repo: Repository,
    payload: RepoUpdate,
    *,
    dispatch_fn: Callable[[str, str, bool], Any] | None = None,
) -> RepoOut:
    if payload.clear_auth_token and payload.auth_token is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot both set auth_token and clear_auth_token.",
        )
    if payload.clear_webhook_secret and payload.webhook_secret is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot both set webhook_secret and clear_webhook_secret.",
        )

    if payload.name is not None and payload.name != repo.name:
        name_conflict = await session.scalar(
            select(Repository).where(
                Repository.name == payload.name,
                Repository.id != repo.id,
            )
        )
        if name_conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Repository '{payload.name}' is already registered.",
            )

    source_changed = False
    if payload.git_url is not None:
        try:
            await anyio.to_thread.run_sync(validate_git_url_network, payload.git_url)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        cleaned_url = payload.git_url.strip()
        new_canonical = canonicalize_git_url(cleaned_url)
        url_conflict = await session.scalar(
            select(Repository).where(
                Repository.canonical_git_url == new_canonical,
                Repository.id != repo.id,
            )
        )
        if url_conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Repository URL '{cleaned_url}' is already registered under "
                    f"'{url_conflict.name}'."
                ),
            )

        if cleaned_url != repo.git_url or new_canonical != repo.canonical_git_url:
            repo.git_url = cleaned_url
            repo.canonical_git_url = new_canonical
            source_changed = True

    if payload.default_branch is not None and payload.default_branch != repo.default_branch:
        repo.default_branch = payload.default_branch
        source_changed = True

    if payload.name is not None:
        repo.name = payload.name

    if payload.clear_auth_token:
        repo.auth_token = None
    elif payload.auth_token is not None:
        repo.auth_token = encrypt_secret(payload.auth_token)

    if payload.clear_webhook_secret:
        repo.webhook_secret = None
    elif payload.webhook_secret is not None:
        repo.webhook_secret = encrypt_secret(payload.webhook_secret)

    if source_changed:
        repo.last_indexed_commit = None
        repo.last_error = None
        repo.status = "pending"

    repo_id_val = repo.id
    await session.commit()

    if source_changed:
        await anyio.to_thread.run_sync(GitWorkspaceManager().delete_workspace, repo_id_val)

    if payload.reindex:
        repo_ref = await session.get(Repository, repo_id_val)
        if repo_ref is not None:
            await enqueue_index_run(
                session,
                repo_ref,
                trigger="manual",
                force_full=source_changed,
                mark_indexing=True,
                refresh_after_dispatch=True,
                dispatch_fn=dispatch_fn,
            )

    updated_out = await get_repository_out(session, repo_id_val)
    if updated_out is not None:
        return updated_out
    repo_fallback = await session.get(Repository, repo_id_val)
    return build_repo_out(repo_fallback or repo)

