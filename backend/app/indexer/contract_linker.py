from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.indexer.route_normalizer import routes_match
from app.models.graph import GraphEdge, GraphNode, UnresolvedReference

_CONTRACT_LINK_LOCK_NS = 102
_CONTRACT_LINK_LOCK_KEY = 1


def stitch_cross_repo_contracts(
    session: Session,
    repo_id: UUID | None = None,
) -> int:
    """Pass 3: Match HTTP_CALL references against api_endpoint nodes, optionally scoped to one repo."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, :key)"),
        {"ns": _CONTRACT_LINK_LOCK_NS, "key": _CONTRACT_LINK_LOCK_KEY},
    )

    if repo_id is None:
        session.execute(delete(GraphEdge).where(GraphEdge.edge_type == "CALLS_API"))
    else:
        repo_node_ids = select(GraphNode.id).where(GraphNode.repo_id == repo_id)
        session.execute(
            delete(GraphEdge).where(
                GraphEdge.edge_type == "CALLS_API",
                or_(
                    GraphEdge.source_node_id.in_(repo_node_ids),
                    GraphEdge.target_node_id.in_(repo_node_ids),
                ),
            )
        )

    endpoints: list[GraphNode] = list(
        session.scalars(
            select(GraphNode).where(
                GraphNode.node_type == "api_endpoint",
                GraphNode.normalized_route.is_not(None),
            )
        ).all()
    )
    if not endpoints:
        return 0

    http_calls: list[UnresolvedReference] = list(
        session.scalars(
            select(UnresolvedReference).where(
                UnresolvedReference.ref_type == "HTTP_CALL",
                UnresolvedReference.normalized_route.is_not(None),
            )
        ).all()
    )
    if not http_calls:
        return 0

    # Index endpoints by exact normalized_route for O(1) lookup, plus list for /api/vN fallback
    exact_map: dict[str, list[GraphNode]] = {}
    for ep in endpoints:
        if ep.normalized_route:
            exact_map.setdefault(ep.normalized_route, []).append(ep)

    edges_to_insert: dict[tuple[UUID, UUID, str, int | None], dict[str, Any]] = {}

    for call in http_calls:
        client_route = call.normalized_route
        if not client_route:
            continue

        matched_targets: list[tuple[GraphNode, float]] = []
        exact_hits = exact_map.get(client_route)
        if exact_hits:
            for ep in exact_hits:
                matched_targets.append((ep, 1.00))
        else:
            for ep in endpoints:
                if not ep.normalized_route:
                    continue
                ok, conf = routes_match(client_route, ep.normalized_route)
                if ok:
                    matched_targets.append((ep, conf))

        for ep, conf in matched_targets:
            if repo_id is not None and call.repo_id != repo_id and ep.repo_id != repo_id:
                continue
            if call.source_node_id == ep.id:
                continue
            is_cross = call.repo_id != ep.repo_id
            key = (call.source_node_id, ep.id, "CALLS_API", call.call_site_line)
            if key not in edges_to_insert:
                edges_to_insert[key] = {
                    "source_node_id": call.source_node_id,
                    "target_node_id": ep.id,
                    "edge_type": "CALLS_API",
                    "is_cross_repo": is_cross,
                    "call_site_line": call.call_site_line,
                    "confidence": Decimal(f"{conf:.2f}"),
                    "metadata": {
                        "client_route": client_route,
                        "server_route": ep.normalized_route,
                        "raw_target": call.raw_target,
                    },
                }

    if not edges_to_insert:
        return 0

    rows = list(edges_to_insert.values())
    stmt = pg_insert(GraphEdge).values(rows).on_conflict_do_nothing(
        constraint="uq_graph_edges_src_tgt_type_line"
    )
    session.execute(stmt)
    return len(rows)
