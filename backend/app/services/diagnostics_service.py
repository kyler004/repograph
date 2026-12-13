from __future__ import annotations

import hashlib
import json
import logging
from collections import defaultdict
from typing import Any
from uuid import UUID

import anyio
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.core.redis_client import get_shared_redis_client
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import Repository
from app.schemas.diagnostics import BridgesResponse, CyclesResponse, OrphansResponse

logger = logging.getLogger(__name__)

_ENTRYPOINT_NAMES = {
    "main",
    "app",
    "__init__",
    "__repr__",
    "__str__",
    "__call__",
    "setup",
    "teardown",
    "lifespan",
}


async def _get_diagnostics_fingerprint(session: AsyncSession) -> str:
    rows = (
        await session.execute(
            select(
                Repository.id,
                Repository.last_indexed_commit,
                Repository.status,
            ).order_by(Repository.id.asc())
        )
    ).all()
    payload = [(str(r[0]), r[1], r[2]) for r in rows]
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


async def _cache_get(
    session: AsyncSession,
    kind: str,
    model_cls: type[BaseModel],
    repo_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[str | None, dict[str, Any] | None]:
    settings = get_settings()
    if settings.DIAGNOSTICS_CACHE_TTL_SECONDS <= 0:
        return None, None
    redis_client = get_shared_redis_client(settings)
    if redis_client is None:
        return None, None

    try:
        fp = await _get_diagnostics_fingerprint(session)
        cache_key = f"diag:v1:{kind}:{fp}:{repo_id or 'all'}:{limit}:{offset}"
        raw = await redis_client.get(cache_key)
        if raw:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            validated = model_cls.model_validate_json(raw)
            return cache_key, validated.model_dump()
        return cache_key, None
    except (RedisError, OSError, TimeoutError, ValidationError, ValueError) as exc:
        logger.debug("Diagnostics Redis cache get skipped: %s", exc)
        return None, None


async def _cache_set(
    cache_key: str | None,
    model_cls: type[BaseModel],
    data: dict[str, Any],
) -> None:
    if not cache_key:
        return
    settings = get_settings()
    if settings.DIAGNOSTICS_CACHE_TTL_SECONDS <= 0:
        return
    redis_client = get_shared_redis_client(settings)
    if redis_client is None:
        return

    try:
        payload = model_cls(**data).model_dump_json()
        await redis_client.setex(cache_key, settings.DIAGNOSTICS_CACHE_TTL_SECONDS, payload)
    except (RedisError, OSError, TimeoutError, ValueError) as exc:
        logger.debug("Diagnostics Redis cache set skipped: %s", exc)


def _compute_tarjan_sccs(
    file_ids: list[UUID],
    edge_pairs: list[tuple[UUID, UUID]],
) -> list[list[UUID]]:
    adj: dict[UUID, list[UUID]] = defaultdict(list)
    for src, tgt in edge_pairs:
        adj[src].append(tgt)

    # Iterative Tarjan's Strongly Connected Components
    index_counter = 0
    indices: dict[UUID, int] = {}
    lowlink: dict[UUID, int] = {}
    stack: list[UUID] = []
    on_stack: set[UUID] = set()
    sccs: list[list[UUID]] = []

    def strongconnect(start_v: UUID) -> None:
        nonlocal index_counter
        call_stack: list[tuple[UUID, int]] = [(start_v, 0)]
        indices[start_v] = lowlink[start_v] = index_counter
        index_counter += 1
        stack.append(start_v)
        on_stack.add(start_v)

        while call_stack:
            v, nbr_idx = call_stack[-1]
            neighbors = adj.get(v, [])
            if nbr_idx < len(neighbors):
                call_stack[-1] = (v, nbr_idx + 1)
                w = neighbors[nbr_idx]
                if w not in indices:
                    indices[w] = lowlink[w] = index_counter
                    index_counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, 0))
                elif w in on_stack:
                    lowlink[v] = min(lowlink[v], indices[w])
            else:
                call_stack.pop()
                if call_stack:
                    parent_v = call_stack[-1][0]
                    lowlink[parent_v] = min(lowlink[parent_v], lowlink[v])
                if lowlink[v] == indices[v]:
                    comp: list[UUID] = []
                    while True:
                        w = stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == v:
                            break
                    if len(comp) >= 2 or (len(comp) == 1 and comp[0] in adj.get(comp[0], [])):
                        sccs.append(comp)

    for vid in file_ids:
        if vid not in indices:
            strongconnect(vid)

    return sccs


async def get_orphans(
    session: AsyncSession,
    repo_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    cache_key, cached = await _cache_get(session, "orphans", OrphansResponse, repo_id, limit, offset)
    if cached is not None:
        return cached

    incoming_api_exists = (
        select(1)
        .where(
            GraphEdge.edge_type == "CALLS_API",
            GraphEdge.target_node_id == GraphNode.id,
        )
        .exists()
    )
    ep_filters = [
        GraphNode.node_type == "api_endpoint",
        ~incoming_api_exists,
    ]
    if repo_id is not None:
        ep_filters.append(GraphNode.repo_id == repo_id)

    total_orphaned_endpoints = int(
        (await session.scalar(select(func.count(GraphNode.id)).where(*ep_filters))) or 0
    )

    ep_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(*ep_filters)
        .order_by(Repository.name, GraphNode.file_path, GraphNode.start_line)
        .limit(limit)
        .offset(offset)
    )
    ep_rows = (await session.execute(ep_stmt)).all()
    orphaned_endpoints = [
        {
            "id": n.id,
            "repo_id": n.repo_id,
            "repo_name": rname,
            "name": n.name,
            "qualified_name": n.qualified_name,
            "file_path": n.file_path,
            "start_line": n.start_line,
            "end_line": n.end_line,
            "normalized_route": n.normalized_route,
        }
        for n, rname in ep_rows
    ]

    incoming_calls_exists = (
        select(1)
        .where(
            GraphEdge.edge_type.in_(["CALLS", "CALLS_API"]),
            GraphEdge.target_node_id == GraphNode.id,
        )
        .exists()
    )
    short_name_expr = func.split_part(GraphNode.name, ".", -1)
    fn_filters = [
        GraphNode.node_type.in_(["function", "component"]),
        ~incoming_calls_exists,
        func.coalesce(GraphNode.metadata_["is_exported"].astext, "false") != "true",
        ~short_name_expr.in_(list(_ENTRYPOINT_NAMES)),
        ~func.starts_with(short_name_expr, "test_"),
    ]
    if repo_id is not None:
        fn_filters.append(GraphNode.repo_id == repo_id)

    total_dead_symbols = int(
        (await session.scalar(select(func.count(GraphNode.id)).where(*fn_filters))) or 0
    )

    fn_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(*fn_filters)
        .order_by(Repository.name, GraphNode.file_path, GraphNode.start_line)
        .limit(limit)
        .offset(offset)
    )
    fn_rows = (await session.execute(fn_stmt)).all()
    dead_symbols = [
        {
            "id": n.id,
            "repo_id": n.repo_id,
            "repo_name": rname,
            "node_type": n.node_type,
            "name": n.name,
            "qualified_name": n.qualified_name,
            "file_path": n.file_path,
            "start_line": n.start_line,
            "end_line": n.end_line,
        }
        for n, rname in fn_rows
    ]

    result = {
        "orphaned_endpoints": orphaned_endpoints,
        "dead_symbols": dead_symbols,
        "total_orphaned_endpoints": total_orphaned_endpoints,
        "total_dead_symbols": total_dead_symbols,
        "has_more_endpoints": (offset + len(orphaned_endpoints)) < total_orphaned_endpoints,
        "has_more_dead_symbols": (offset + len(dead_symbols)) < total_dead_symbols,
    }
    await _cache_set(cache_key, OrphansResponse, result)
    return result


async def get_cycles(
    session: AsyncSession,
    repo_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    cache_key, cached = await _cache_get(session, "cycles", CyclesResponse, repo_id, limit, offset)
    if cached is not None:
        return cached

    node_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(GraphNode.node_type == "file")
    )
    if repo_id is not None:
        node_stmt = node_stmt.where(GraphNode.repo_id == repo_id)

    node_rows = (await session.execute(node_stmt)).all()
    if not node_rows:
        result = {"cycles": [], "total_cycles": 0, "has_more": False}
        await _cache_set(cache_key, CyclesResponse, result)
        return result

    nodes_map: dict[UUID, tuple[GraphNode, str]] = {n.id: (n, rname) for n, rname in node_rows}
    file_ids = list(nodes_map.keys())

    SrcFile = aliased(GraphNode)
    TgtFile = aliased(GraphNode)
    edge_stmt = (
        select(GraphEdge.source_node_id, GraphEdge.target_node_id)
        .join(SrcFile, SrcFile.id == GraphEdge.source_node_id)
        .join(TgtFile, TgtFile.id == GraphEdge.target_node_id)
        .where(
            GraphEdge.edge_type == "IMPORTS",
            SrcFile.node_type == "file",
            TgtFile.node_type == "file",
        )
    )
    if repo_id is not None:
        edge_stmt = edge_stmt.where(
            SrcFile.repo_id == repo_id,
            TgtFile.repo_id == repo_id,
        )

    edge_pairs = [(r[0], r[1]) for r in (await session.execute(edge_stmt)).all()]
    sccs = await anyio.to_thread.run_sync(_compute_tarjan_sccs, file_ids, edge_pairs)

    cycles: list[dict[str, Any]] = []
    for comp in sccs:
        items = []
        repo_name = ""
        for nid in comp:
            entry = nodes_map.get(nid)
            if entry is None:
                continue
            n, rname = entry
            repo_name = rname
            items.append(
                {
                    "id": n.id,
                    "repo_id": n.repo_id,
                    "repo_name": rname,
                    "name": n.name,
                    "qualified_name": n.qualified_name,
                    "file_path": n.file_path,
                }
            )
        if not items:
            continue
        items.sort(key=lambda x: x["file_path"])
        cycles.append({"size": len(items), "repo_name": repo_name, "nodes": items})

    cycles.sort(key=lambda c: (-c["size"], c["repo_name"]))
    total_cycles = len(cycles)
    paged_cycles = cycles[offset : offset + limit]
    result = {
        "cycles": paged_cycles,
        "total_cycles": total_cycles,
        "has_more": (offset + len(paged_cycles)) < total_cycles,
    }
    await _cache_set(cache_key, CyclesResponse, result)
    return result


async def get_cross_repo_bridges(
    session: AsyncSession,
    repo_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    cache_key, cached = await _cache_get(
        session, "bridges", BridgesResponse, repo_id, limit, offset
    )
    if cached is not None:
        return cached

    SrcNode = aliased(GraphNode)
    TgtNode = aliased(GraphNode)
    SrcRepo = aliased(Repository)
    TgtRepo = aliased(Repository)

    filters = [GraphEdge.is_cross_repo.is_(True)]
    if repo_id is not None:
        filters.append(or_(SrcNode.repo_id == repo_id, TgtNode.repo_id == repo_id))

    total_bridges = int(
        (
            await session.scalar(
                select(func.count(GraphEdge.id))
                .join(SrcNode, SrcNode.id == GraphEdge.source_node_id)
                .join(TgtNode, TgtNode.id == GraphEdge.target_node_id)
                .where(*filters)
            )
        )
        or 0
    )

    stmt = (
        select(GraphEdge, SrcNode, SrcRepo.name, TgtNode, TgtRepo.name)
        .join(SrcNode, SrcNode.id == GraphEdge.source_node_id)
        .join(SrcRepo, SrcRepo.id == SrcNode.repo_id)
        .join(TgtNode, TgtNode.id == GraphEdge.target_node_id)
        .join(TgtRepo, TgtRepo.id == TgtNode.repo_id)
        .where(*filters)
        .order_by(SrcRepo.name, TgtRepo.name, SrcNode.file_path, GraphEdge.call_site_line)
        .limit(limit)
        .offset(offset)
    )

    rows = (await session.execute(stmt)).all()
    bridges = []
    for edge, snode, srepo, tnode, trepo in rows:
        meta = edge.metadata_ or {}
        bridges.append(
            {
                "edge_id": edge.id,
                "edge_type": edge.edge_type,
                "call_site_line": edge.call_site_line,
                "confidence": float(edge.confidence),
                "client_route": meta.get("client_route"),
                "server_route": meta.get("server_route") or tnode.normalized_route,
                "source": {
                    "id": snode.id,
                    "repo_id": snode.repo_id,
                    "repo_name": srepo,
                    "node_type": snode.node_type,
                    "name": snode.name,
                    "qualified_name": snode.qualified_name,
                    "file_path": snode.file_path,
                    "start_line": snode.start_line,
                    "normalized_route": snode.normalized_route,
                },
                "target": {
                    "id": tnode.id,
                    "repo_id": tnode.repo_id,
                    "repo_name": trepo,
                    "node_type": tnode.node_type,
                    "name": tnode.name,
                    "qualified_name": tnode.qualified_name,
                    "file_path": tnode.file_path,
                    "start_line": tnode.start_line,
                    "normalized_route": tnode.normalized_route,
                },
            }
        )

    result = {
        "bridges": bridges,
        "total_bridges": total_bridges,
        "has_more": (offset + len(bridges)) < total_bridges,
    }
    await _cache_set(cache_key, BridgesResponse, result)
    return result
