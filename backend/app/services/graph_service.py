from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import String, case, cast, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import Repository


def _serialize_node(node: GraphNode, repo_name: str, depth: int = 0) -> dict[str, Any]:
    return {
        "id": node.id,
        "repo_id": node.repo_id,
        "repo_name": repo_name,
        "node_type": node.node_type,
        "name": node.name,
        "qualified_name": node.qualified_name,
        "file_path": node.file_path,
        "language": node.language,
        "start_line": node.start_line,
        "end_line": node.end_line,
        "signature": node.signature,
        "normalized_route": node.normalized_route,
        "depth": depth,
        "metadata": node.metadata_ or {},
    }


def _serialize_edge(edge: GraphEdge) -> dict[str, Any]:
    return {
        "id": edge.id,
        "source_node_id": edge.source_node_id,
        "target_node_id": edge.target_node_id,
        "edge_type": edge.edge_type,
        "is_cross_repo": edge.is_cross_repo,
        "call_site_line": edge.call_site_line,
        "confidence": float(edge.confidence),
        "metadata": edge.metadata_ or {},
    }


async def get_blast_radius(
    session: AsyncSession,
    node_id: UUID,
    direction: str = "both",
    depth: int = 3,
    max_nodes: int = 250,
) -> dict[str, Any] | None:
    t0 = time.perf_counter()

    fetch_limit = max(1, min(max_nodes, 2000)) + 1
    bfs_rows = (
        await session.execute(
            text(
                "SELECT node_id, depth FROM get_blast_radius(:target_id, :direction, :max_depth, :max_nodes)"
            ),
            {
                "target_id": node_id,
                "direction": direction,
                "max_depth": depth,
                "max_nodes": fetch_limit,
            },
        )
    ).all()

    if not bfs_rows:
        return None

    truncated = len(bfs_rows) > max_nodes
    if truncated:
        bfs_rows = bfs_rows[:max_nodes]

    depth_by_id: dict[UUID, int] = {row[0]: int(row[1]) for row in bfs_rows}
    node_ids = list(depth_by_id.keys())

    node_rows = (
        await session.execute(
            text(
                """
                SELECT n.id, n.repo_id, r.name AS repo_name, n.node_type, n.name,
                       n.qualified_name, n.file_path, n.language, n.start_line,
                       n.end_line, n.signature, n.normalized_route, n.metadata
                FROM graph_nodes n
                JOIN repositories r ON r.id = n.repo_id
                WHERE n.id = ANY(:node_ids)
                """
            ),
            {"node_ids": node_ids},
        )
    ).mappings().all()

    nodes = [
        {
            "id": row["id"],
            "repo_id": row["repo_id"],
            "repo_name": row["repo_name"],
            "node_type": row["node_type"],
            "name": row["name"],
            "qualified_name": row["qualified_name"],
            "file_path": row["file_path"],
            "language": row["language"],
            "start_line": row["start_line"],
            "end_line": row["end_line"],
            "signature": row["signature"],
            "normalized_route": row["normalized_route"],
            "depth": depth_by_id.get(row["id"], 0),
            "metadata": row["metadata"] or {},
        }
        for row in node_rows
    ]
    nodes.sort(key=lambda item: (item["depth"], item["repo_name"], item["name"]))

    edge_rows = (
        await session.execute(
            text(
                """
                SELECT id, source_node_id, target_node_id, edge_type,
                       is_cross_repo, call_site_line, confidence, metadata
                FROM graph_edges
                WHERE source_node_id = ANY(:node_ids)
                  AND target_node_id = ANY(:node_ids)
                """
            ),
            {"node_ids": node_ids},
        )
    ).mappings().all()
    edges = [
        {
            "id": row["id"],
            "source_node_id": row["source_node_id"],
            "target_node_id": row["target_node_id"],
            "edge_type": row["edge_type"],
            "is_cross_repo": row["is_cross_repo"],
            "call_site_line": row["call_site_line"],
            "confidence": float(row["confidence"]),
            "metadata": row["metadata"] or {},
        }
        for row in edge_rows
    ]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    impacted_repos = sorted({n["repo_name"] for n in nodes})
    cross_repo_edges = sum(1 for e in edges if e["is_cross_repo"])
    max_hop = max((n["depth"] for n in nodes), default=0)

    return {
        "target_node_id": node_id,
        "direction": direction,
        "depth": depth,
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "impacted_repos": impacted_repos,
            "cross_repo_edges": cross_repo_edges,
            "max_hop_reached": max_hop,
            "query_time_ms": elapsed_ms,
            "truncated": truncated,
        },
    }


async def get_shortest_path(
    session: AsyncSession,
    source_id: UUID,
    target_id: UUID,
    max_depth: int = 10,
) -> dict[str, Any] | None:
    src_row = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id == source_id)
        )
    ).first()
    tgt_row = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id == target_id)
        )
    ).first()
    if src_row is None or tgt_row is None:
        return None

    if source_id == target_id:
        return {
            "source_id": source_id,
            "target_id": target_id,
            "found": True,
            "hop_count": 0,
            "nodes": [_serialize_node(src_row[0], src_row[1], 0)],
            "edges": [],
        }

    parent: dict[UUID, tuple[UUID, GraphEdge]] = {}
    visited: set[UUID] = {source_id}
    frontier: list[UUID] = [source_id]
    found = False

    for _ in range(max_depth):
        if not frontier:
            break
        out_edges = list(
            (
                await session.scalars(
                    select(GraphEdge).where(GraphEdge.source_node_id.in_(frontier))
                )
            ).all()
        )
        next_frontier: list[UUID] = []
        for edge in out_edges:
            nxt = edge.target_node_id
            if nxt in visited:
                continue
            visited.add(nxt)
            parent[nxt] = (edge.source_node_id, edge)
            if nxt == target_id:
                found = True
                break
            next_frontier.append(nxt)
        if found:
            break
        frontier = next_frontier

    if not found:
        return {
            "source_id": source_id,
            "target_id": target_id,
            "found": False,
            "hop_count": 0,
            "nodes": [],
            "edges": [],
        }

    # Reconstruct path
    path_node_ids: deque[UUID] = deque([target_id])
    path_edges: deque[GraphEdge] = deque()
    cur = target_id
    while cur != source_id:
        prev_id, edge = parent[cur]
        path_edges.appendleft(edge)
        path_node_ids.appendleft(prev_id)
        cur = prev_id

    ordered_ids = list(path_node_ids)
    node_rows = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id.in_(ordered_ids))
        )
    ).all()
    node_map = {n.id: (n, rname) for n, rname in node_rows}

    nodes_out = [
        _serialize_node(node_map[nid][0], node_map[nid][1], idx)
        for idx, nid in enumerate(ordered_ids)
        if nid in node_map
    ]
    edges_out = [_serialize_edge(e) for e in path_edges]

    return {
        "source_id": source_id,
        "target_id": target_id,
        "found": True,
        "hop_count": len(edges_out),
        "nodes": nodes_out,
        "edges": edges_out,
    }


async def get_overview_graph(
    session: AsyncSession,
    repo_id: UUID | None = None,
    limit: int = 120,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    selected_ids: list[UUID] = []
    seen: set[UUID] = set()

    def _add_id(nid: UUID) -> None:
        if nid not in seen and len(selected_ids) < limit:
            seen.add(nid)
            selected_ids.append(nid)

    # 1. Always prioritize cross-repo CALLS_API bridge nodes and their neighbors
    cross_edges = list(
        (
            await session.scalars(
                select(GraphEdge).where(GraphEdge.is_cross_repo.is_(True)).limit(60)
            )
        ).all()
    )
    bridge_seed_ids: set[UUID] = set()
    for ce in cross_edges:
        bridge_seed_ids.add(ce.source_node_id)
        bridge_seed_ids.add(ce.target_node_id)

    if repo_id is not None:
        # Include nodes from requested repo plus bridge partners
        repo_nodes = list(
            (
                await session.scalars(
                    select(GraphNode.id)
                    .where(
                        GraphNode.repo_id == repo_id,
                        GraphNode.node_type != "file",
                    )
                    .limit(limit)
                )
            ).all()
        )
        for nid in repo_nodes:
            _add_id(nid)
        for nid in bridge_seed_ids:
            _add_id(nid)
    else:
        for nid in bridge_seed_ids:
            _add_id(nid)

    # 2. Expand 1 hop around bridge seeds so callers/handlers show context
    if bridge_seed_ids and len(selected_ids) < limit and repo_id is None:
        nbr_edges = list(
            (
                await session.scalars(
                    select(GraphEdge)
                    .where(
                        or_(
                            GraphEdge.source_node_id.in_(bridge_seed_ids),
                            GraphEdge.target_node_id.in_(bridge_seed_ids),
                        )
                    )
                    .limit(200)
                )
            ).all()
        )
        for ne in nbr_edges:
            _add_id(ne.source_node_id)
            _add_id(ne.target_node_id)

    # 3. Fill remaining budget with key symbols (endpoints, components, functions, classes)
    if len(selected_ids) < limit:
        stmt = select(GraphNode.id).where(GraphNode.node_type != "file")
        if repo_id is not None:
            stmt = stmt.where(GraphNode.repo_id == repo_id)
        priority_order = case(
            (GraphNode.node_type == "api_endpoint", 0),
            (GraphNode.node_type == "component", 1),
            (GraphNode.node_type == "function", 2),
            (GraphNode.node_type == "class", 3),
            else_=4,
        )
        stmt = stmt.order_by(priority_order, GraphNode.name).limit(limit)
        extra_ids = list((await session.scalars(stmt)).all())
        for nid in extra_ids:
            _add_id(nid)

    # 4. Fallback to file nodes if repo only has file nodes
    if not selected_ids:
        stmt = select(GraphNode.id)
        if repo_id is not None:
            stmt = stmt.where(GraphNode.repo_id == repo_id)
        selected_ids = list((await session.scalars(stmt.limit(limit))).all())

    if not selected_ids:
        return {
            "nodes": [],
            "edges": [],
            "metrics": {
                "total_nodes": 0,
                "total_edges": 0,
                "impacted_repos": [],
                "cross_repo_edges": 0,
                "max_hop_reached": 0,
                "query_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "truncated": False,
            },
        }

    node_rows = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id.in_(selected_ids))
        )
    ).all()
    nodes = [_serialize_node(n, rname, 0) for n, rname in node_rows]

    edge_rows = list(
        (
            await session.scalars(
                select(GraphEdge).where(
                    GraphEdge.source_node_id.in_(selected_ids),
                    GraphEdge.target_node_id.in_(selected_ids),
                )
            )
        ).all()
    )
    edges = [_serialize_edge(e) for e in edge_rows]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "impacted_repos": sorted({n["repo_name"] for n in nodes}),
            "cross_repo_edges": sum(1 for e in edges if e["is_cross_repo"]),
            "max_hop_reached": 0,
            "query_time_ms": elapsed_ms,
            "truncated": len(selected_ids) >= limit,
        },
    }


async def search_symbols(
    session: AsyncSession,
    q: str = "",
    repo_id: UUID | None = None,
    node_type: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    query_str = q.strip()
    filters = []
    if repo_id is not None:
        filters.append(GraphNode.repo_id == repo_id)
    if node_type:
        filters.append(GraphNode.node_type == node_type)

    if not query_str:
        priority = case(
            (GraphNode.node_type == "api_endpoint", 0),
            (GraphNode.node_type == "component", 1),
            (GraphNode.node_type == "function", 2),
            (GraphNode.node_type == "class", 3),
            else_=4,
        )
        stmt = (
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(*filters)
            .order_by(priority, GraphNode.name)
            .limit(limit)
        )
        rows = (await session.execute(stmt)).all()
        return [
            {
                "id": n.id,
                "repo_id": n.repo_id,
                "repo_name": rname,
                "node_type": n.node_type,
                "name": n.name,
                "qualified_name": n.qualified_name,
                "file_path": n.file_path,
                "language": n.language,
                "start_line": n.start_line,
                "end_line": n.end_line,
                "signature": n.signature,
                "normalized_route": n.normalized_route,
                "score": 1.0,
            }
            for n, rname in rows
        ]

    ilike_pat = f"%{query_str}%"
    prefix_pat = f"{query_str}%"
    sim_expr = func.greatest(
        func.similarity(GraphNode.name, query_str),
        func.similarity(GraphNode.qualified_name, query_str),
        func.coalesce(func.similarity(cast(GraphNode.normalized_route, String), query_str), 0.0),
    )
    rank_boost = case(
        (func.lower(GraphNode.name) == query_str.lower(), 3.0),
        (GraphNode.name.ilike(prefix_pat), 2.0),
        (GraphNode.name.ilike(ilike_pat), 1.2),
        else_=0.0,
    )
    score_col = (sim_expr + rank_boost).label("score")

    stmt = (
        select(GraphNode, Repository.name, score_col)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(
            *filters,
            or_(
                GraphNode.name.ilike(ilike_pat),
                GraphNode.qualified_name.ilike(ilike_pat),
                GraphNode.normalized_route.ilike(ilike_pat),
                func.similarity(GraphNode.name, query_str) > 0.15,
                func.similarity(GraphNode.qualified_name, query_str) > 0.15,
            ),
        )
        .order_by(score_col.desc(), GraphNode.name)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [
        {
            "id": n.id,
            "repo_id": n.repo_id,
            "repo_name": rname,
            "node_type": n.node_type,
            "name": n.name,
            "qualified_name": n.qualified_name,
            "file_path": n.file_path,
            "language": n.language,
            "start_line": n.start_line,
            "end_line": n.end_line,
            "signature": n.signature,
            "normalized_route": n.normalized_route,
            "score": round(float(score or 0.0), 3),
        }
        for n, rname, score in rows
    ]


async def get_symbol_source(session: AsyncSession, node_id: UUID) -> dict[str, Any] | None:
    row = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id == node_id)
        )
    ).first()
    if row is None:
        return None
    node, repo_name = row

    settings = get_settings()
    repo_root = (Path(settings.REPO_STORAGE_DIR) / str(node.repo_id)).resolve()
    target_path = (repo_root / node.file_path).resolve()

    code_text = ""
    context_start = node.start_line
    context_end = node.end_line
    total_lines = node.end_line

    if target_path.is_relative_to(repo_root) and target_path.is_file():
        all_lines = target_path.read_text(encoding="utf-8", errors="replace").splitlines()
        total_lines = max(1, len(all_lines))
        if total_lines <= 600:
            context_start = 1
            context_end = total_lines
        else:
            context_start = max(1, node.start_line - 40)
            context_end = min(total_lines, node.end_line + 40)
        snippet_lines = all_lines[context_start - 1 : context_end]
        code_text = "\n".join(snippet_lines)
    else:
        code_text = node.signature or f"// Source unavailable on disk for {node.file_path}"

    in_edges = list(
        (
            await session.scalars(
                select(GraphEdge).where(GraphEdge.target_node_id == node.id)
            )
        ).all()
    )
    out_edges = list(
        (
            await session.scalars(
                select(GraphEdge).where(GraphEdge.source_node_id == node.id)
            )
        ).all()
    )

    return {
        "id": node.id,
        "repo_id": node.repo_id,
        "repo_name": repo_name,
        "node_type": node.node_type,
        "name": node.name,
        "qualified_name": node.qualified_name,
        "file_path": node.file_path,
        "language": node.language,
        "start_line": node.start_line,
        "end_line": node.end_line,
        "signature": node.signature,
        "normalized_route": node.normalized_route,
        "context_start_line": context_start,
        "context_end_line": context_end,
        "total_file_lines": total_lines,
        "code": code_text,
        "caller_count": len(in_edges),
        "callee_count": len(out_edges),
        "cross_repo_caller_count": sum(1 for e in in_edges if e.is_cross_repo),
        "cross_repo_callee_count": sum(1 for e in out_edges if e.is_cross_repo),
    }
