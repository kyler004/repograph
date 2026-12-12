from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import Select, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.indexer.git_sync import GitWorkspaceManager
from app.indexer.tasks import index_repository_task
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import IndexRun, Repository
from app.schemas.repo import RepoOut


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


def _repo_counts_query(repo_id: UUID | None = None) -> Select[tuple[Repository, int, int, int]]:
    node_counts_stmt = select(
        GraphNode.repo_id.label("repo_id"),
        func.count(GraphNode.id).label("node_count"),
        func.count(case((GraphNode.node_type == "api_endpoint", GraphNode.id))).label(
            "endpoint_count"
        ),
    )
    if repo_id is not None:
        node_counts_stmt = node_counts_stmt.where(GraphNode.repo_id == repo_id)
    node_counts = node_counts_stmt.group_by(GraphNode.repo_id).subquery()

    edge_counts_stmt = (
        select(
            GraphNode.repo_id.label("repo_id"),
            func.count(GraphEdge.id).label("edge_count"),
        )
        .select_from(GraphEdge)
        .join(GraphNode, GraphNode.id == GraphEdge.source_node_id)
    )
    if repo_id is not None:
        edge_counts_stmt = edge_counts_stmt.where(GraphNode.repo_id == repo_id)
    edge_counts = edge_counts_stmt.group_by(GraphNode.repo_id).subquery()

    stmt = (
        select(
            Repository,
            func.coalesce(node_counts.c.node_count, 0).label("node_count"),
            func.coalesce(edge_counts.c.edge_count, 0).label("edge_count"),
            func.coalesce(node_counts.c.endpoint_count, 0).label("endpoint_count"),
        )
        .outerjoin(node_counts, node_counts.c.repo_id == Repository.id)
        .outerjoin(edge_counts, edge_counts.c.repo_id == Repository.id)
    )
    if repo_id is not None:
        stmt = stmt.where(Repository.id == repo_id)
    else:
        stmt = stmt.order_by(Repository.created_at.asc())
    return stmt


async def list_repositories_with_counts(session: AsyncSession) -> list[RepoOut]:
    rows = (await session.execute(_repo_counts_query())).all()
    return [
        build_repo_out(
            repo,
            node_count=int(node_count),
            edge_count=int(edge_count),
            endpoint_count=int(endpoint_count),
        )
        for repo, node_count, edge_count, endpoint_count in rows
    ]


async def get_repository_out(session: AsyncSession, repo_id: UUID) -> RepoOut | None:
    row = (await session.execute(_repo_counts_query(repo_id=repo_id))).first()
    if row is None:
        return None
    repo, node_count, edge_count, endpoint_count = row
    return build_repo_out(
        repo,
        node_count=int(node_count),
        edge_count=int(edge_count),
        endpoint_count=int(endpoint_count),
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
    run = IndexRun(repo_id=repo.id, trigger=trigger, status="queued")
    session.add(run)
    if mark_indexing:
        repo.status = "indexing"
    await session.commit()
    await session.refresh(run)

    repo_id_val = repo.id
    run_id_val = run.id
    task_dispatch = dispatch_fn or index_repository_task.delay
    task_dispatch(str(repo_id_val), str(run_id_val), force_full)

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
    GitWorkspaceManager().delete_workspace(repo_id)
