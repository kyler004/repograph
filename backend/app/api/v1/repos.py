from __future__ import annotations

import shutil
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_admin, require_user
from app.indexer.tasks import index_repository_task
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import IndexRun, Repository
from app.schemas.repo import IndexRunOut, ReindexRequest, RepoCreate, RepoOut

router = APIRouter()


async def _build_repo_out(session: AsyncSession, repo: Repository) -> RepoOut:
    node_count = (
        await session.scalar(
            select(func.count(GraphNode.id)).where(GraphNode.repo_id == repo.id)
        )
        or 0
    )
    endpoint_count = (
        await session.scalar(
            select(func.count(GraphNode.id)).where(
                GraphNode.repo_id == repo.id,
                GraphNode.node_type == "api_endpoint",
            )
        )
        or 0
    )
    repo_node_ids = select(GraphNode.id).where(GraphNode.repo_id == repo.id)
    edge_count = (
        await session.scalar(
            select(func.count(GraphEdge.id)).where(
                GraphEdge.source_node_id.in_(repo_node_ids)
            )
        )
        or 0
    )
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
        created_at=repo.created_at,
        updated_at=repo.updated_at,
    )


@router.post("", response_model=RepoOut, status_code=status.HTTP_201_CREATED)
async def register_repository(
    payload: RepoCreate,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> RepoOut:
    existing = await session.scalar(
        select(Repository).where(Repository.name == payload.name.strip())
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{payload.name}' is already registered.",
        )

    repo = Repository(
        name=payload.name.strip(),
        git_url=payload.git_url.strip(),
        default_branch=payload.default_branch.strip(),
        auth_token=encrypt_secret(payload.auth_token),
        webhook_secret=encrypt_secret(payload.webhook_secret),
        status="pending",
    )
    session.add(repo)
    await session.flush()

    run = IndexRun(repo_id=repo.id, trigger="initial", status="queued")
    session.add(run)
    await session.commit()
    await session.refresh(repo)

    repo_id_val = repo.id
    index_repository_task.delay(str(repo_id_val), str(run.id), False)

    # Refresh in case CELERY_TASK_ALWAYS_EAGER executed synchronously
    session.expire_all()
    refreshed = await session.get(Repository, repo_id_val)
    return await _build_repo_out(session, refreshed or repo)


@router.get("", response_model=list[RepoOut])
async def list_repositories(
    _principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[RepoOut]:
    repos = list(
        (await session.scalars(select(Repository).order_by(Repository.created_at.asc()))).all()
    )
    results: list[RepoOut] = []
    for repo in repos:
        results.append(await _build_repo_out(session, repo))
    return results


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
    return [
        IndexRunOut(
            id=r.id,
            repo_id=r.repo_id,
            trigger=r.trigger,
            commit_sha=r.commit_sha,
            status=r.status,
            files_scanned=r.files_scanned,
            files_changed=r.files_changed,
            nodes_upserted=r.nodes_upserted,
            edges_created=r.edges_created,
            error_message=r.error_message,
            started_at=r.started_at,
            finished_at=r.finished_at,
        )
        for r in runs
    ]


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
    run = IndexRun(repo_id=repo.id, trigger="reindex", status="queued")
    session.add(run)
    repo.status = "indexing"
    await session.commit()
    await session.refresh(run)

    run_id_val = run.id
    index_repository_task.delay(str(repo_id), str(run_id_val), force_full)

    session.expire_all()
    refreshed_run = await session.get(IndexRun, run_id_val) or run
    return IndexRunOut(
        id=refreshed_run.id,
        repo_id=refreshed_run.repo_id,
        trigger=refreshed_run.trigger,
        commit_sha=refreshed_run.commit_sha,
        status=refreshed_run.status,
        files_scanned=refreshed_run.files_scanned,
        files_changed=refreshed_run.files_changed,
        nodes_upserted=refreshed_run.nodes_upserted,
        edges_created=refreshed_run.edges_created,
        error_message=refreshed_run.error_message,
        started_at=refreshed_run.started_at,
        finished_at=refreshed_run.finished_at,
    )


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(
    repo_id: UUID,
    _principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    await session.delete(repo)
    await session.commit()

    settings = get_settings()
    repo_dir = Path(settings.REPO_STORAGE_DIR) / str(repo_id)
    if repo_dir.exists():
        shutil.rmtree(repo_dir, ignore_errors=True)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
