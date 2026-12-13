from __future__ import annotations

from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_secret
from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_admin, require_user
from app.core.git_url import canonicalize_git_url, validate_git_url_network
from app.indexer.tasks import index_repository_task  # noqa: F401
from app.models.repository import IndexRun, Repository
from app.schemas.repo import IndexRunOut, ReindexRequest, RepoCreate, RepoOut, RepoUpdate
from app.services.repo_service import (
    build_repo_out,
    delete_repository_and_workspace,
    enqueue_index_run,
    get_repository_out,
    list_repositories_with_counts,
    update_repository,
)

router = APIRouter()


@router.post("", response_model=RepoOut, status_code=status.HTTP_201_CREATED)
async def register_repository(
    payload: RepoCreate,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> RepoOut:
    try:
        await anyio.to_thread.run_sync(validate_git_url_network, payload.git_url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    repo_name = payload.name.strip()
    canonical_url = canonicalize_git_url(payload.git_url)
    existing = await session.scalar(
        select(Repository).where(
            or_(
                Repository.name == repo_name,
                Repository.canonical_git_url == canonical_url,
            )
        )
    )
    if existing is not None:
        if existing.name == repo_name:
            detail = f"Repository '{repo_name}' is already registered."
        else:
            detail = (
                f"Repository URL '{payload.git_url}' is already registered under "
                f"'{existing.name}'."
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail,
        )

    repo = Repository(
        name=repo_name,
        git_url=payload.git_url.strip(),
        canonical_git_url=canonical_url,
        default_branch=payload.default_branch.strip(),
        auth_token=encrypt_secret(payload.auth_token),
        webhook_secret=encrypt_secret(payload.webhook_secret),
        status="pending",
    )
    session.add(repo)
    await session.flush()

    repo_id_val = repo.id
    await enqueue_index_run(
        session,
        repo,
        trigger="initial",
        force_full=False,
        mark_indexing=False,
        refresh_after_dispatch=True,
        dispatch_fn=index_repository_task.delay,
    )

    repo_out = await get_repository_out(session, repo_id_val)
    if repo_out is not None:
        return repo_out
    return build_repo_out(repo)


@router.get("", response_model=list[RepoOut])
async def list_repositories(
    _principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[RepoOut]:
    return await list_repositories_with_counts(session)


@router.get("/{repo_id}/runs", response_model=list[IndexRunOut])
async def list_repository_runs(
    repo_id: UUID,
    _principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[IndexRunOut]:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    runs = list(
        (
            await session.scalars(
                select(IndexRun)
                .where(IndexRun.repo_id == repo_id)
                .order_by(IndexRun.started_at.desc())
                .limit(20)
            )
        ).all()
    )
    return [IndexRunOut.model_validate(r) for r in runs]


@router.patch("/{repo_id}", response_model=RepoOut)
async def patch_repository(
    repo_id: UUID,
    payload: RepoUpdate,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> RepoOut:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    return await update_repository(
        session,
        repo,
        payload,
        dispatch_fn=index_repository_task.delay,
    )


@router.post("/{repo_id}/reindex", response_model=IndexRunOut, status_code=status.HTTP_202_ACCEPTED)
async def trigger_reindex(
    repo_id: UUID,
    payload: ReindexRequest | None = None,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> IndexRunOut:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    force_full = payload.force_full if payload is not None else False
    run = await enqueue_index_run(
        session,
        repo,
        trigger="reindex",
        force_full=force_full,
        mark_indexing=True,
        refresh_after_dispatch=True,
        dispatch_fn=index_repository_task.delay,
    )
    return IndexRunOut.model_validate(run)


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(
    repo_id: UUID,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    await delete_repository_and_workspace(session, repo)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
