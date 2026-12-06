from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.graph import GraphEdge, GraphNode
from app.models.repository import Repository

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


async def get_orphans(
    session: AsyncSession,
    repo_id: UUID | None = None,
) -> dict[str, list[dict[str, Any]]]:
    incoming_api_subq = select(GraphEdge.target_node_id).where(GraphEdge.edge_type == "CALLS_API")
    ep_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(
            GraphNode.node_type == "api_endpoint",
            ~GraphNode.id.in_(incoming_api_subq),
        )
    )
    if repo_id is not None:
        ep_stmt = ep_stmt.where(GraphNode.repo_id == repo_id)
    ep_stmt = ep_stmt.order_by(Repository.name, GraphNode.file_path, GraphNode.start_line)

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

    incoming_calls_subq = select(GraphEdge.target_node_id).where(
        GraphEdge.edge_type.in_(["CALLS", "CALLS_API"])
    )
    fn_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(
            GraphNode.node_type.in_(["function", "component"]),
            ~GraphNode.id.in_(incoming_calls_subq),
        )
    )
    if repo_id is not None:
        fn_stmt = fn_stmt.where(GraphNode.repo_id == repo_id)
    fn_stmt = fn_stmt.order_by(Repository.name, GraphNode.file_path, GraphNode.start_line)

    fn_rows = (await session.execute(fn_stmt)).all()
    dead_symbols: list[dict[str, Any]] = []
    for n, rname in fn_rows:
        meta = n.metadata_ or {}
        if meta.get("is_exported", False):
            continue
        short_name = n.name.split(".")[-1]
        if short_name in _ENTRYPOINT_NAMES or short_name.startswith("test_"):
            continue
        dead_symbols.append(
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
        )

    return {
        "orphaned_endpoints": orphaned_endpoints,
        "dead_symbols": dead_symbols,
    }


async def get_cycles(
    session: AsyncSession,
    repo_id: UUID | None = None,
) -> dict[str, list[dict[str, Any]]]:
    node_stmt = (
        select(GraphNode, Repository.name)
        .join(Repository, Repository.id == GraphNode.repo_id)
        .where(GraphNode.node_type == "file")
    )
    if repo_id is not None:
        node_stmt = node_stmt.where(GraphNode.repo_id == repo_id)

    node_rows = (await session.execute(node_stmt)).all()
    if not node_rows:
        return {"cycles": []}

    nodes_map: dict[UUID, tuple[GraphNode, str]] = {n.id: (n, rname) for n, rname in node_rows}
    file_ids = list(nodes_map.keys())

    edges = list(
        (
            await session.scalars(
                select(GraphEdge).where(
                    GraphEdge.edge_type == "IMPORTS",
                    GraphEdge.source_node_id.in_(file_ids),
                    GraphEdge.target_node_id.in_(file_ids),
                )
            )
        ).all()
    )

    adj: dict[UUID, list[UUID]] = defaultdict(list)
    for e in edges:
        adj[e.source_node_id].append(e.target_node_id)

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

    cycles: list[dict[str, Any]] = []
    for comp in sccs:
        items = []
        repo_name = ""
        for nid in comp:
            n, rname = nodes_map[nid]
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
        items.sort(key=lambda x: x["file_path"])
        cycles.append({"size": len(items), "repo_name": repo_name, "nodes": items})

    cycles.sort(key=lambda c: (-c["size"], c["repo_name"]))
    return {"cycles": cycles}


async def get_cross_repo_bridges(session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
    SrcNode = aliased(GraphNode)
    TgtNode = aliased(GraphNode)
    SrcRepo = aliased(Repository)
    TgtRepo = aliased(Repository)

    stmt = (
        select(GraphEdge, SrcNode, SrcRepo.name, TgtNode, TgtRepo.name)
        .join(SrcNode, SrcNode.id == GraphEdge.source_node_id)
        .join(SrcRepo, SrcRepo.id == SrcNode.repo_id)
        .join(TgtNode, TgtNode.id == GraphEdge.target_node_id)
        .join(TgtRepo, TgtRepo.id == TgtNode.repo_id)
        .where(GraphEdge.is_cross_repo.is_(True))
        .order_by(SrcRepo.name, TgtRepo.name, SrcNode.file_path, GraphEdge.call_site_line)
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
    return {"bridges": bridges}
