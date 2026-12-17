from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from app.schemas.ai import (
    BlastDirection,
    ImpactBriefResponse,
    ImpactedRepoSummary,
    RiskLevel,
)
from app.services.ai.sanitization import sanitize_text_for_llm

_RISK_LEVEL_RANK: dict[RiskLevel, int] = {
    "Low": 0,
    "Medium": 1,
    "High": 2,
    "Critical": 3,
}


def max_risk_level(a: RiskLevel, b: RiskLevel) -> RiskLevel:
    return a if _RISK_LEVEL_RANK[a] >= _RISK_LEVEL_RANK[b] else b


@dataclass(frozen=True)
class SubgraphStats:
    impacted_repositories: list[ImpactedRepoSummary]
    total_impacted_nodes: int
    cross_repo_edges: int
    external_repos: list[str]
    affected_file_count: int
    hop1_count: int
    cross_bridges: list[dict[str, Any]]
    node_by_id: dict[str, dict[str, Any]]


def compute_subgraph_stats(
    target: dict[str, Any],
    subgraph: dict[str, Any],
    direction: BlastDirection,
) -> SubgraphStats:
    nodes: list[dict[str, Any]] = subgraph["nodes"]
    edges: list[dict[str, Any]] = subgraph["edges"]
    metrics: dict[str, Any] = subgraph["metrics"]
    target_id = str(target["id"])

    node_by_id: dict[str, dict[str, Any]] = {str(n["id"]): n for n in nodes}

    by_repo_nodes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_repo_files: dict[str, set[str]] = defaultdict(set)
    for n in nodes:
        if str(n["id"]) == target_id:
            continue
        rname = str(n["repo_name"])
        by_repo_nodes[rname].append(n)
        by_repo_files[rname].add(str(n["file_path"]))

    direct_callers_by_repo: dict[str, int] = defaultdict(int)
    if direction != "downstream":
        seen_caller_ids: set[str] = set()
        for edge in edges:
            src_id = str(edge["source_node_id"])
            tgt_id = str(edge["target_node_id"])
            if tgt_id != target_id or src_id == target_id or src_id in seen_caller_ids:
                continue
            caller = node_by_id.get(src_id)
            if caller is not None:
                seen_caller_ids.add(src_id)
                direct_callers_by_repo[str(caller["repo_name"])] += 1

    impacted_repositories = [
        ImpactedRepoSummary(
            repo_name=rname,
            affected_nodes=len(by_repo_nodes[rname]),
            affected_files=len(by_repo_files[rname]),
            direct_callers=direct_callers_by_repo[rname],
        )
        for rname in sorted(by_repo_nodes.keys())
    ]

    total_other = max(0, len(nodes) - 1)
    cross_edges = int(metrics.get("cross_repo_edges", 0))
    impacted_repo_names = metrics.get("impacted_repos") or sorted(
        {str(n["repo_name"]) for n in nodes}
    )
    external_repos = sorted({str(r) for r in impacted_repo_names if str(r) != str(target["repo_name"])})
    affected_file_count = len({(str(n["repo_name"]), str(n["file_path"])) for n in nodes})
    hop1_count = sum(
        1 for n in nodes if int(n.get("depth", 0)) == 1 and str(n["id"]) != target_id
    )

    raw_cross_bridges = [e for e in edges if e.get("is_cross_repo")]
    cross_bridges = sorted(
        raw_cross_bridges,
        key=lambda e: (
            str((node_by_id.get(str(e["source_node_id"])) or {}).get("repo_name", "")),
            str((node_by_id.get(str(e["source_node_id"])) or {}).get("file_path", "")),
            int(e.get("call_site_line") or 0),
            str((node_by_id.get(str(e["target_node_id"])) or {}).get("name", "")),
            str(e.get("id", "")),
        ),
    )

    return SubgraphStats(
        impacted_repositories=impacted_repositories,
        total_impacted_nodes=total_other,
        cross_repo_edges=cross_edges,
        external_repos=external_repos,
        affected_file_count=affected_file_count,
        hop1_count=hop1_count,
        cross_bridges=cross_bridges,
        node_by_id=node_by_id,
    )


def compute_risk_level(target: dict[str, Any], stats: SubgraphStats) -> RiskLevel:
    """Score blast-radius risk according to app.services.ai.prompts."""
    del target  # Rubric depends on cross-repo/subgraph metrics derived in SubgraphStats
    has_external = len(stats.external_repos) >= 1

    if (has_external and stats.cross_repo_edges >= 2) or (
        has_external and stats.total_impacted_nodes >= 15
    ):
        return "Critical"
    if (
        stats.cross_repo_edges >= 1
        or has_external
        or (stats.total_impacted_nodes >= 8 and stats.affected_file_count >= 3)
    ):
        return "High"
    if stats.total_impacted_nodes >= 3:
        return "Medium"
    return "Low"


def build_heuristic_brief(
    target: dict[str, Any],
    subgraph: dict[str, Any],
    stats: SubgraphStats,
    change_description: str | None,
) -> ImpactBriefResponse:
    risk_level = compute_risk_level(target, stats)
    nodes: list[dict[str, Any]] = subgraph["nodes"]
    metrics: dict[str, Any] = subgraph["metrics"]
    target_id = str(target["id"])
    impacted_repo_names = metrics.get("impacted_repos") or [str(target["repo_name"])]

    breaking_risks: list[str] = []
    for ce in stats.cross_bridges[:5]:
        s = stats.node_by_id.get(str(ce["source_node_id"]))
        t = stats.node_by_id.get(str(ce["target_node_id"]))
        raw_route = (
            (ce.get("metadata") or {}).get("server_route")
            or (t or {}).get("normalized_route")
            or "API contract"
        )
        route = sanitize_text_for_llm(str(raw_route))
        if s and t:
            line_no = ce.get("call_site_line") or s["start_line"]
            breaking_risks.append(
                f"Cross-repo contract break on `{route}`: `{s['repo_name']}` "
                f"(`{s['file_path']}:{line_no}`) depends on `{t['repo_name']}` (`{t['name']}`)."
            )

    if target["node_type"] == "api_endpoint":
        target_route = target.get("normalized_route")
        safe_target_route = (
            sanitize_text_for_llm(str(target_route)) if target_route else target["name"]
        )
        breaking_risks.append(
            f"HTTP contract signature or response schema changes to "
            f"`{safe_target_route}` require synchronized client updates."
        )

    if stats.hop1_count > 0:
        breaking_risks.append(
            f"{stats.hop1_count} direct neighbor symbol(s) at hop 1 rely directly on "
            f"`{target['name']}`'s signature or return type."
        )

    if not breaking_risks:
        breaking_risks.append(
            f"No external cross-repo callers detected for `{target['name']}`; "
            f"verify local unit tests in `{target['repo_name']}`."
        )

    cleaned_intent = (
        sanitize_text_for_llm(change_description.strip())
        if change_description and change_description.strip()
        else ""
    )
    intent_clause = f" Intent: {cleaned_intent}." if cleaned_intent else ""
    summary = (
        f"Modifying `{target['qualified_name']}` ({target['node_type']}) impacts "
        f"{stats.total_impacted_nodes} symbol(s) across {len(impacted_repo_names)} repository/ies "
        f"with {stats.cross_repo_edges} cross-repository API contract link(s).{intent_clause}"
    )

    checklist_lines = [
        f"### Migration Checklist for `{target['name']}` ({risk_level} Risk)",
        "",
        (
            f"- [ ] **Origin Symbol:** Review `{target['repo_name']}` "
            f"`{target['file_path']}:{target['start_line']}-{target['end_line']}` (`{target['name']}`)."
        ),
    ]

    seen_node_ids: set[str] = {target_id}
    for ce in stats.cross_bridges[:5]:
        s = stats.node_by_id.get(str(ce["source_node_id"]))
        if s:
            s_id = str(s["id"])
            if s_id not in seen_node_ids:
                seen_node_ids.add(s_id)
                line_no = ce.get("call_site_line") or s["start_line"]
                checklist_lines.append(
                    f"- [ ] **Cross-Repo Consumer ({s['repo_name']}):** Update client call "
                    f"`{s['name']}` in `{s['file_path']}` (line {line_no})."
                )

    remaining_nodes = [n for n in nodes if str(n["id"]) not in seen_node_ids]
    for n in sorted(
        remaining_nodes,
        key=lambda x: (
            int(x.get("depth", 0)),
            str(x["repo_name"]),
            str(x["file_path"]),
            int(x["start_line"]),
            str(x["name"]),
        ),
    )[:8]:
        checklist_lines.append(
            f"- [ ] **Hop {n['depth']} ({n['repo_name']}):** Verify `{n['name']}` "
            f"in `{n['file_path']}:{n['start_line']}`."
        )

    checklist_lines.append(
        "- [ ] **Verification:** Run contract & integration tests across "
        f"{', '.join(str(r) for r in impacted_repo_names)}."
    )

    return ImpactBriefResponse(
        node_id=target["id"],
        qualified_name=target["qualified_name"],
        risk_level=risk_level,
        source_mode="heuristic",
        provider="heuristic",
        model=None,
        summary=summary,
        impacted_repositories=stats.impacted_repositories,
        breaking_risks=breaking_risks,
        migration_checklist_markdown="\n".join(checklist_lines),
        total_impacted_nodes=stats.total_impacted_nodes,
        cross_repo_edges=stats.cross_repo_edges,
        truncated=bool(metrics.get("truncated", False)),
    )
