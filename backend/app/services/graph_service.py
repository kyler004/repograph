from __future__ import annotations

import time
import zlib
from typing import Any
from uuid import UUID

import anyio
from sqlalchemy import String, and_, any_, case, cast, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.git_url import build_remote_file_url
from app.indexer.git_sync import GitWorkspaceManager
from app.models.graph import GraphEdge, GraphNode, SourceBlob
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
    max_edges: int = 2500,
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
                ORDER BY is_cross_repo DESC, edge_type ASC, id ASC
                LIMIT :max_edges
                """
            ),
            {"node_ids": node_ids, "max_edges": max_edges},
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
    max_visited: int = 5000,
) -> dict[str, Any] | None:
    if source_id == target_id:
        src_row = (
            await session.execute(
                select(GraphNode, Repository.name)
                .join(Repository, Repository.id == GraphNode.repo_id)
                .where(GraphNode.id == source_id)
            )
        ).first()
        if src_row is None:
            return None
        return {
            "source_id": source_id,
            "target_id": target_id,
            "found": True,
            "hop_count": 0,
            "nodes": [_serialize_node(src_row[0], src_row[1], 0)],
            "edges": [],
        }

    bfs_rows = (
        await session.execute(
            text(
                """
                SELECT step_index, node_id, edge_id
                FROM get_shortest_path_bfs(:source_id, :target_id, :max_depth, :max_visited)
                ORDER BY step_index ASC
                """
            ),
            {
                "source_id": source_id,
                "target_id": target_id,
                "max_depth": max_depth,
                "max_visited": max_visited,
            },
        )
    ).all()

    if not bfs_rows:
        existing_ids = set(
            (
                await session.scalars(
                    select(GraphNode.id).where(GraphNode.id == any_([source_id, target_id]))
                )
            ).all()
        )
        if source_id not in existing_ids or target_id not in existing_ids:
            return None
        return {
            "source_id": source_id,
            "target_id": target_id,
            "found": False,
            "hop_count": 0,
            "nodes": [],
            "edges": [],
        }

    ordered_ids = [r.node_id for r in bfs_rows]
    ordered_edge_ids = [r.edge_id for r in bfs_rows if r.edge_id is not None]

    node_rows = (
        await session.execute(
            select(GraphNode, Repository.name)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id == any_(ordered_ids))
        )
    ).all()
    node_map = {n.id: (n, rname) for n, rname in node_rows}

    edge_map: dict[UUID, GraphEdge] = {}
    if ordered_edge_ids:
        edge_rows = list(
            (
                await session.scalars(
                    select(GraphEdge).where(GraphEdge.id == any_(ordered_edge_ids))
                )
            ).all()
        )
        edge_map = {e.id: e for e in edge_rows}

    nodes_out = [
        _serialize_node(node_map[nid][0], node_map[nid][1], idx)
        for idx, nid in enumerate(ordered_ids)
        if nid in node_map
    ]
    edges_out = [_serialize_edge(edge_map[eid]) for eid in ordered_edge_ids if eid in edge_map]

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

    # 1. Prioritize cross-repo CALLS_API bridge nodes and their neighbors (scoped when repo_id set)
    cross_stmt = select(GraphEdge).where(GraphEdge.is_cross_repo.is_(True))
    if repo_id is not None:
        cross_stmt = cross_stmt.where(
            or_(
                select(GraphNode.id)
                .where(GraphNode.id == GraphEdge.source_node_id, GraphNode.repo_id == repo_id)
                .exists(),
                select(GraphNode.id)
                .where(GraphNode.id == GraphEdge.target_node_id, GraphNode.repo_id == repo_id)
                .exists(),
            )
        )
    cross_edges = list((await session.scalars(cross_stmt.limit(60))).all())
    bridge_seed_ids: list[UUID] = []
    seen_seeds: set[UUID] = set()
    for ce in cross_edges:
        for sid in (ce.source_node_id, ce.target_node_id):
            if sid not in seen_seeds:
                seen_seeds.add(sid)
                bridge_seed_ids.append(sid)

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
        nbr_out = list(
            (
                await session.scalars(
                    select(GraphEdge)
                    .where(GraphEdge.source_node_id == any_(bridge_seed_ids))
                    .limit(100)
                )
            ).all()
        )
        nbr_in = list(
            (
                await session.scalars(
                    select(GraphEdge)
                    .where(GraphEdge.target_node_id == any_(bridge_seed_ids))
                    .limit(100)
                )
            ).all()
        )
        for ne in (*nbr_out, *nbr_in):
            _add_id(ne.source_node_id)
            _add_id(ne.target_node_id)

    # 3. Fill remaining budget with key symbols per indexed node_type bucket
    priority_types = ("api_endpoint", "component", "function", "class")
    for ntype in priority_types:
        remaining = limit - len(selected_ids)
        if remaining <= 0:
            break
        stmt = select(GraphNode.id).where(GraphNode.node_type == ntype)
        if repo_id is not None:
            stmt = stmt.where(GraphNode.repo_id == repo_id)
        stmt = stmt.order_by(GraphNode.name).limit(remaining)
        extra_ids = list((await session.scalars(stmt)).all())
        for nid in extra_ids:
            _add_id(nid)

    if len(selected_ids) < limit:
        remaining = limit - len(selected_ids)
        stmt = select(GraphNode.id).where(
            GraphNode.node_type.notin_(["file", *priority_types])
        )
        if repo_id is not None:
            stmt = stmt.where(GraphNode.repo_id == repo_id)
        stmt = stmt.order_by(GraphNode.name).limit(remaining)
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
            .where(GraphNode.id == any_(selected_ids))
        )
    ).all()
    nodes = [_serialize_node(n, rname, 0) for n, rname in node_rows]

    edge_rows = list(
        (
            await session.scalars(
                select(GraphEdge).where(
                    GraphEdge.source_node_id == any_(selected_ids),
                    GraphEdge.target_node_id == any_(selected_ids),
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


def _slice_source_lines(
    all_lines: list[str],
    start_line: int,
    end_line: int,
    max_full_file_lines: int = 600,
    context_padding: int = 40,
) -> tuple[str, int, int, int]:
    total_lines = max(1, len(all_lines))
    if total_lines <= max_full_file_lines:
        context_start = 1
        context_end = total_lines
    else:
        context_start = max(1, start_line - context_padding)
        context_end = min(total_lines, end_line + context_padding)
    snippet_lines = all_lines[context_start - 1 : context_end]
    return "\n".join(snippet_lines), context_start, context_end, total_lines


def _serialize_search_hit(n: GraphNode, rname: str, score: float) -> dict[str, Any]:
    return {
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
        "score": round(float(score), 3),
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
        if node_type:
            stmt = (
                select(GraphNode, Repository.name)
                .join(Repository, Repository.id == GraphNode.repo_id)
                .where(*filters)
                .order_by(GraphNode.name)
                .limit(limit)
            )
            rows = (await session.execute(stmt)).all()
            return [_serialize_search_hit(n, rname, 1.0) for n, rname in rows]

        priority_types = ("api_endpoint", "component", "function", "class")
        results: list[dict[str, Any]] = []
        seen_ids: set[UUID] = set()
        for ntype in priority_types:
            remaining = limit - len(results)
            if remaining <= 0:
                break
            stmt = (
                select(GraphNode, Repository.name)
                .join(Repository, Repository.id == GraphNode.repo_id)
                .where(*filters, GraphNode.node_type == ntype)
                .order_by(GraphNode.name)
                .limit(remaining)
            )
            for n, rname in (await session.execute(stmt)).all():
                if n.id not in seen_ids:
                    seen_ids.add(n.id)
                    results.append(_serialize_search_hit(n, rname, 1.0))

        if len(results) < limit:
            remaining = limit - len(results)
            stmt = (
                select(GraphNode, Repository.name)
                .join(Repository, Repository.id == GraphNode.repo_id)
                .where(*filters, GraphNode.node_type.notin_(list(priority_types)))
                .order_by(GraphNode.name)
                .limit(remaining)
            )
            for n, rname in (await session.execute(stmt)).all():
                if n.id not in seen_ids:
                    seen_ids.add(n.id)
                    results.append(_serialize_search_hit(n, rname, 1.0))
        return results

    await session.execute(text("SELECT set_config('pg_trgm.similarity_threshold', '0.15', true)"))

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
                and_(
                    GraphNode.normalized_route.is_not(None),
                    GraphNode.normalized_route.ilike(ilike_pat),
                ),
                GraphNode.name.op("%")(query_str),
                GraphNode.qualified_name.op("%")(query_str),
            ),
        )
        .order_by(score_col.desc(), GraphNode.name)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [_serialize_search_hit(n, rname, float(score or 0.0)) for n, rname, score in rows]


async def get_symbol_source(session: AsyncSession, node_id: UUID) -> dict[str, Any] | None:
    row = (
        await session.execute(
            select(GraphNode, Repository)
            .join(Repository, Repository.id == GraphNode.repo_id)
            .where(GraphNode.id == node_id)
        )
    ).first()
    if row is None:
        return None
    node, repo = row

    blob = await session.scalar(
        select(SourceBlob).where(
            SourceBlob.repo_id == node.repo_id,
            SourceBlob.file_path == node.file_path,
        )
    )
    if blob is not None:
        raw_text = zlib.decompress(blob.content_zlib).decode("utf-8", errors="replace")
        code_text, context_start, context_end, total_lines = _slice_source_lines(
            raw_text.splitlines(), node.start_line, node.end_line
        )
    else:
        settings = get_settings()
        workspace = GitWorkspaceManager(storage_dir=settings.REPO_STORAGE_DIR)
        code_snippet, context_start, context_end, total_lines = await anyio.to_thread.run_sync(
            workspace.read_source_snippet,
            node.repo_id,
            node.file_path,
            node.start_line,
            node.end_line,
        )
        if code_snippet is not None:
            code_text = code_snippet
        else:
            code_text = node.signature or f"// Source unavailable on disk for {node.file_path}"

    source_url = build_remote_file_url(
        git_url=repo.git_url,
        ref=repo.last_indexed_commit or repo.default_branch,
        file_path=node.file_path,
        start_line=node.start_line,
        end_line=node.end_line,
    )

    in_counts = (
        await session.execute(
            select(
                func.count().label("total"),
                func.count().filter(GraphEdge.is_cross_repo.is_(True)).label("cross"),
            ).where(GraphEdge.target_node_id == node.id)
        )
    ).one()
    out_counts = (
        await session.execute(
            select(
                func.count().label("total"),
                func.count().filter(GraphEdge.is_cross_repo.is_(True)).label("cross"),
            ).where(GraphEdge.source_node_id == node.id)
        )
    ).one()

    return {
        "id": node.id,
        "repo_id": node.repo_id,
        "repo_name": repo.name,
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
        "caller_count": int(in_counts.total or 0),
        "callee_count": int(out_counts.total or 0),
        "cross_repo_caller_count": int(in_counts.cross or 0),
        "cross_repo_callee_count": int(out_counts.cross or 0),
        "source_url": source_url,
    }
