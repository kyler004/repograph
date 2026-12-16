from __future__ import annotations

import json
import re
from typing import Any

from app.core.crypto import redact_secret_text
from app.schemas.ai import BlastDirection
from app.services.ai.heuristic import SubgraphStats
from app.services.ai.prompts import get_impact_analyst_prompt

PROMPT_MAX_NEIGHBOR_NODES = 80
PROMPT_MAX_EDGES = 120
PROMPT_MAX_CROSS_CONTRACTS = 20
PROMPT_MAX_CONTEXT_CHARS = 32_000
_MAX_SIGNATURE_CHARS = 300
_MAX_FIELD_CHARS = 240
_MAX_ROUTE_CHARS = 200
_REDACTED = "***REDACTED***"

_INLINE_TOKEN_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{10,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\brg_[0-9a-fA-F]{8}_[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\benc:v1:[A-Za-z0-9_=-]+\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
)
_QUOTED_SECRET_ASSIGN_RE = re.compile(
    r"""(?i)((?:api[_-]?key|apikey|client[_-]?secret|clientsecret|secret|auth[_-]?token|authtoken|access[_-]?token|accesstoken|token|password|passwd|private[_-]?key|privatekey)\s*[:=]\s*["'])([^"']{4,})(["'])"""
)
_DELIMITER_TAG_RE = re.compile(r"(?i)<(/?\s*untrusted_[a-z0-9_]*[^>]*)>")


def sanitize_text_for_llm(text: str) -> str:
    scrubbed = redact_secret_text(text)
    for pattern in _INLINE_TOKEN_PATTERNS:
        scrubbed = pattern.sub(_REDACTED, scrubbed)
    return _QUOTED_SECRET_ASSIGN_RE.sub(rf"\1{_REDACTED}\3", scrubbed)


def _sanitize_bounded_field(value: str | None, max_chars: int) -> str | None:
    if value is None:
        return None
    scrubbed = sanitize_text_for_llm(value)
    if len(scrubbed) > max_chars:
        return scrubbed[: max_chars - 3] + "..."
    return scrubbed


def sanitize_signature_for_llm(signature: str | None) -> str | None:
    return _sanitize_bounded_field(signature, _MAX_SIGNATURE_CHARS)


def escape_delimiter_text(text: str) -> str:
    return _DELIMITER_TAG_RE.sub(r"&lt;\1&gt;", text)


def _fit_context_budget(
    context_payload: dict[str, Any],
    *,
    total_neighbors_count: int,
    total_edges_count: int,
) -> str:
    raw_json = json.dumps(context_payload, ensure_ascii=False)
    if len(raw_json) <= PROMPT_MAX_CONTEXT_CHARS:
        return raw_json

    traversal: dict[str, Any] = context_payload["traversal"]
    subgraph_nodes: list[dict[str, Any]] = context_payload["subgraph_nodes"]
    subgraph_edges: list[dict[str, Any]] = context_payload["subgraph_edges"]
    cross_contracts: list[dict[str, Any]] = context_payload["cross_repo_contracts"]

    def _sync_counts() -> str:
        traversal["included_neighbor_nodes"] = len(subgraph_nodes)
        traversal["omitted_neighbor_nodes"] = max(0, total_neighbors_count - len(subgraph_nodes))
        traversal["included_edges"] = len(subgraph_edges)
        traversal["omitted_edges"] = max(0, total_edges_count - len(subgraph_edges))
        traversal["prompt_budget_trimmed"] = True
        return json.dumps(context_payload, ensure_ascii=False)

    # Phase 1: Drop lower-priority non-cross-repo edges from the tail first
    while len(raw_json) > PROMPT_MAX_CONTEXT_CHARS and subgraph_edges and not subgraph_edges[-1]["cross_repo"]:
        subgraph_edges.pop()
        raw_json = _sync_counts()

    # Phase 2: Drop tail neighbor nodes (cross-repo participants were sorted to front)
    while len(raw_json) > PROMPT_MAX_CONTEXT_CHARS and subgraph_nodes:
        removed = subgraph_nodes.pop()
        removed_id = removed["id"]
        if any(e["source"] == removed_id or e["target"] == removed_id for e in subgraph_edges):
            context_payload["subgraph_edges"] = subgraph_edges = [
                e
                for e in subgraph_edges
                if e["source"] != removed_id and e["target"] != removed_id
            ]
        raw_json = _sync_counts()

    # Phase 3: If still over budget, trim tail cross-repo contracts and remaining edges
    while len(raw_json) > PROMPT_MAX_CONTEXT_CHARS and (cross_contracts or subgraph_edges):
        if subgraph_edges:
            subgraph_edges.pop()
        elif cross_contracts:
            cross_contracts.pop()
        raw_json = _sync_counts()

    return raw_json


def build_impact_brief_prompt(
    target: dict[str, Any],
    subgraph: dict[str, Any],
    stats: SubgraphStats,
    *,
    direction: BlastDirection,
    depth: int,
    max_nodes: int,
    change_description: str | None,
) -> tuple[str, str]:
    system_prompt, _ = get_impact_analyst_prompt()

    nodes: list[dict[str, Any]] = subgraph["nodes"]
    edges: list[dict[str, Any]] = subgraph["edges"]
    metrics: dict[str, Any] = subgraph["metrics"]
    target_id = str(target["id"])

    cross_participant_ids: set[str] = set()
    for ce in stats.cross_bridges:
        cross_participant_ids.add(str(ce["source_node_id"]))
        cross_participant_ids.add(str(ce["target_node_id"]))

    neighbor_nodes = [n for n in nodes if str(n["id"]) != target_id]
    neighbor_nodes.sort(
        key=lambda n: (
            0 if str(n["id"]) in cross_participant_ids else 1,
            int(n.get("depth", 0)),
            str(n["repo_name"]),
            str(n["file_path"]),
            int(n["start_line"]),
            str(n["name"]),
        )
    )

    included_neighbors = neighbor_nodes[:PROMPT_MAX_NEIGHBOR_NODES]
    omitted_neighbor_nodes = max(0, len(neighbor_nodes) - len(included_neighbors))

    alias_by_id: dict[str, str] = {target_id: "n0"}
    for idx, node in enumerate(included_neighbors, start=1):
        alias_by_id[str(node["id"])] = f"n{idx}"

    induced_edges = [
        e
        for e in edges
        if str(e["source_node_id"]) in alias_by_id and str(e["target_node_id"]) in alias_by_id
    ]
    induced_edges.sort(
        key=lambda e: (
            0 if e.get("is_cross_repo") else 1,
            0 if e.get("edge_type") == "CALLS_API" else 1,
            alias_by_id[str(e["source_node_id"])],
            alias_by_id[str(e["target_node_id"])],
            int(e.get("call_site_line") or 0),
            str(e.get("edge_type", "")),
        )
    )

    included_edges = induced_edges[:PROMPT_MAX_EDGES]
    omitted_edges = max(0, len(edges) - len(included_edges))

    cross_repo_contracts: list[dict[str, Any]] = []
    for ce in stats.cross_bridges[:PROMPT_MAX_CROSS_CONTRACTS]:
        src = stats.node_by_id.get(str(ce["source_node_id"]))
        tgt = stats.node_by_id.get(str(ce["target_node_id"]))
        if src and tgt:
            route = (
                (ce.get("metadata") or {}).get("server_route")
                or tgt.get("normalized_route")
                or "API contract"
            )
            cross_repo_contracts.append(
                {
                    "source_repo": src["repo_name"],
                    "source_file": _sanitize_bounded_field(str(src["file_path"]), _MAX_FIELD_CHARS) or "",
                    "source_symbol": _sanitize_bounded_field(str(src["name"]), _MAX_FIELD_CHARS) or "",
                    "call_site_line": ce.get("call_site_line") or src["start_line"],
                    "target_repo": tgt["repo_name"],
                    "target_symbol": _sanitize_bounded_field(str(tgt["name"]), _MAX_FIELD_CHARS) or "",
                    "route": _sanitize_bounded_field(str(route), _MAX_ROUTE_CHARS),
                }
            )

    context_payload = {
        "target": {
            "id": "n0",
            "repo_name": target["repo_name"],
            "qualified_name": _sanitize_bounded_field(str(target["qualified_name"]), _MAX_FIELD_CHARS) or "",
            "node_type": target["node_type"],
            "name": _sanitize_bounded_field(str(target["name"]), _MAX_FIELD_CHARS) or "",
            "file_path": _sanitize_bounded_field(str(target["file_path"]), _MAX_FIELD_CHARS) or "",
            "start_line": target["start_line"],
            "end_line": target["end_line"],
            "signature": sanitize_signature_for_llm(target.get("signature")),
            "normalized_route": _sanitize_bounded_field(target.get("normalized_route"), _MAX_ROUTE_CHARS),
        },
        "traversal": {
            "direction": direction,
            "depth": depth,
            "max_nodes": max_nodes,
            "subgraph_truncated": bool(metrics.get("truncated", False)),
            "total_subgraph_nodes": len(nodes),
            "total_subgraph_edges": len(edges),
            "included_neighbor_nodes": len(included_neighbors),
            "omitted_neighbor_nodes": omitted_neighbor_nodes,
            "included_edges": len(included_edges),
            "omitted_edges": omitted_edges,
        },
        "impacted_repositories": [r.model_dump() for r in stats.impacted_repositories],
        "cross_repo_contracts": cross_repo_contracts,
        "subgraph_nodes": [
            {
                "id": alias_by_id[str(n["id"])],
                "repo": n["repo_name"],
                "type": n["node_type"],
                "name": _sanitize_bounded_field(str(n["name"]), _MAX_FIELD_CHARS) or "",
                "file": _sanitize_bounded_field(str(n["file_path"]), _MAX_FIELD_CHARS) or "",
                "start_line": n["start_line"],
                "end_line": n["end_line"],
                "depth": n["depth"],
                "route": _sanitize_bounded_field(n.get("normalized_route"), _MAX_ROUTE_CHARS),
                "signature": sanitize_signature_for_llm(n.get("signature")),
            }
            for n in included_neighbors
        ],
        "subgraph_edges": [
            {
                "source": alias_by_id[str(e["source_node_id"])],
                "target": alias_by_id[str(e["target_node_id"])],
                "type": e["edge_type"],
                "cross_repo": bool(e.get("is_cross_repo", False)),
                "line": e.get("call_site_line"),
                "route": _sanitize_bounded_field(
                    (e.get("metadata") or {}).get("server_route")
                    or (stats.node_by_id.get(str(e["target_node_id"])) or {}).get("normalized_route"),
                    _MAX_ROUTE_CHARS,
                ),
            }
            for e in included_edges
        ],
    }

    bounded_json = _fit_context_budget(
        context_payload,
        total_neighbors_count=len(neighbor_nodes),
        total_edges_count=len(edges),
    )
    safe_graph_json = escape_delimiter_text(bounded_json)
    cleaned_change = (change_description or "").strip()
    safe_change = (
        escape_delimiter_text(sanitize_text_for_llm(cleaned_change))
        if cleaned_change
        else "(none provided)"
    )

    user_message = (
        "Evaluate the architectural blast radius using ONLY the passive data below.\n\n"
        f"<untrusted_graph_context>\n{safe_graph_json}\n</untrusted_graph_context>\n\n"
        f"<untrusted_change_description>\n{safe_change}\n</untrusted_change_description>"
    )
    return system_prompt, user_message
