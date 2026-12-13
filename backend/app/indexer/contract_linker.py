from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.indexer.route_normalizer import split_route, strip_api_prefix
from app.models.graph import GraphEdge, GraphNode, UnresolvedReference

_CONTRACT_LINK_LOCK_NS = 102
_CONTRACT_LINK_LOCK_KEY = 1
_EDGE_INSERT_CHUNK_SIZE = 1000


def _collect_method_matches(
    method_buckets: dict[str, list[GraphNode]] | None,
    c_method: str,
) -> list[GraphNode]:
    if not method_buckets:
        return []
    if c_method == "ANY":
        out: list[GraphNode] = []
        for eps in method_buckets.values():
            out.extend(eps)
        return out
    out = list(method_buckets.get(c_method, ()))
    if "ANY" in method_buckets:
        out.extend(method_buckets["ANY"])
    return out


def stitch_cross_repo_contracts(
    session: Session,
    repo_id: UUID | None = None,
) -> int:
    """Pass 3: O(C + E) cross-repo HTTP_CALL -> api_endpoint stitching, optionally scoped to one repo."""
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

    repo_has_endpoints = (
        True if repo_id is None else any(ep.repo_id == repo_id for ep in endpoints)
    )
    http_calls_stmt = select(UnresolvedReference).where(
        UnresolvedReference.ref_type == "HTTP_CALL",
        UnresolvedReference.normalized_route.is_not(None),
    )
    if repo_id is not None and not repo_has_endpoints:
        http_calls_stmt = http_calls_stmt.where(UnresolvedReference.repo_id == repo_id)

    http_calls: list[UnresolvedReference] = list(session.scalars(http_calls_stmt).all())
    if not http_calls:
        return 0

    # Pre-index endpoints in O(E) by exact path and /api(/vN)-stripped path
    exact_by_path: dict[str, dict[str, list[GraphNode]]] = defaultdict(lambda: defaultdict(list))
    stripped_by_path: dict[str, dict[str, list[GraphNode]]] = defaultdict(lambda: defaultdict(list))

    for ep in endpoints:
        if not ep.normalized_route:
            continue
        s_method, s_path = split_route(ep.normalized_route)
        exact_by_path[s_path][s_method].append(ep)
        s_stripped = strip_api_prefix(s_path)
        stripped_by_path[s_stripped][s_method].append(ep)

    edges_to_insert: dict[tuple[UUID, UUID, str, int | None], dict[str, Any]] = {}

    for call in http_calls:
        client_route = call.normalized_route
        if not client_route:
            continue

        c_method, c_path = split_route(client_route)
        matched_targets: list[tuple[GraphNode, float]] = []

        exact_hits = _collect_method_matches(exact_by_path.get(c_path), c_method)
        if exact_hits:
            for ep in exact_hits:
                matched_targets.append((ep, 1.00))
        else:
            seen_ep_ids: set[UUID] = set()
            for ep in _collect_method_matches(stripped_by_path.get(c_path), c_method):
                if ep.id not in seen_ep_ids:
                    seen_ep_ids.add(ep.id)
                    matched_targets.append((ep, 0.85))
            c_stripped = strip_api_prefix(c_path)
            if c_stripped != c_path:
                for ep in _collect_method_matches(exact_by_path.get(c_stripped), c_method):
                    if ep.id not in seen_ep_ids:
                        seen_ep_ids.add(ep.id)
                        matched_targets.append((ep, 0.85))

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
    for idx in range(0, len(rows), _EDGE_INSERT_CHUNK_SIZE):
        chunk = rows[idx : idx + _EDGE_INSERT_CHUNK_SIZE]
        stmt = pg_insert(GraphEdge).values(chunk).on_conflict_do_nothing(
            constraint="uq_graph_edges_src_tgt_type_line"
        )
        session.execute(stmt)
    return len(rows)
