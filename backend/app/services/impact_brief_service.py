from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any
from uuid import UUID

import httpx
import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services.graph_service import get_blast_radius

logger = logging.getLogger(__name__)


def _load_impact_analyst_spec() -> tuple[dict[str, Any], str]:
    settings = get_settings()
    spec_path = settings.resolve_antigravity_dir() / "subagents" / "impact-analyst.md"
    if not spec_path.is_file():
        return {"model": "gemini-2.5-flash"}, "Evaluate cross-repo blast radius."
    raw = spec_path.read_text(encoding="utf-8", errors="replace")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            meta = yaml.safe_load(parts[1]) or {}
            return meta, parts[2].strip()
    return {}, raw


def _build_heuristic_brief(
    target: dict[str, Any],
    subgraph: dict[str, Any],
    change_description: str | None,
) -> dict[str, Any]:
    nodes = subgraph["nodes"]
    edges = subgraph["edges"]
    metrics = subgraph["metrics"]
    target_id = str(target["id"])

    by_repo_nodes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_repo_files: dict[str, set[str]] = defaultdict(set)
    direct_callers_by_repo: dict[str, int] = defaultdict(int)

    node_by_id = {str(n["id"]): n for n in nodes}
    for n in nodes:
        if str(n["id"]) == target_id:
            continue
        rname = n["repo_name"]
        by_repo_nodes[rname].append(n)
        by_repo_files[rname].add(n["file_path"])
        if n["depth"] == 1:
            direct_callers_by_repo[rname] += 1

    impacted_repos = []
    for rname in sorted(by_repo_nodes.keys()):
        impacted_repos.append(
            {
                "repo_name": rname,
                "affected_nodes": len(by_repo_nodes[rname]),
                "affected_files": len(by_repo_files[rname]),
                "direct_callers": direct_callers_by_repo[rname],
            }
        )

    total_other = max(0, len(nodes) - 1)
    cross_edges = metrics["cross_repo_edges"]
    external_repos = [r for r in metrics["impacted_repos"] if r != target["repo_name"]]
    hop1_count = sum(1 for n in nodes if n["depth"] == 1)

    # Risk scoring matching .antigravity/subagents/impact-analyst.md rubric
    if (
        (target["node_type"] == "api_endpoint" and cross_edges >= 2)
        or (len(external_repos) >= 1 and total_other >= 10)
        or (cross_edges >= 2 and len(external_repos) >= 1)
        or total_other >= 15
    ):
        risk_level = "Critical"
    elif cross_edges >= 1 or len(external_repos) >= 1 or hop1_count >= 8:
        risk_level = "High"
    elif total_other >= 3 or len({n["file_path"] for n in nodes}) >= 2:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    cross_bridges = [e for e in edges if e["is_cross_repo"]]
    breaking_risks: list[str] = []
    if cross_bridges:
        for ce in cross_bridges[:5]:
            s = node_by_id.get(str(ce["source_node_id"]))
            t = node_by_id.get(str(ce["target_node_id"]))
            route = (ce.get("metadata") or {}).get("server_route") or (t or {}).get("normalized_route") or "API contract"
            if s and t:
                breaking_risks.append(
                    f"Cross-repo contract break on `{route}`: `{s['repo_name']}` (`{s['file_path']}:{ce.get('call_site_line') or s['start_line']}`) depends on `{t['repo_name']}` (`{t['name']}`)."
                )
    if target["node_type"] == "api_endpoint":
        breaking_risks.append(
            f"HTTP contract signature or response schema changes to `{target.get('normalized_route') or target['name']}` require synchronized client updates."
        )
    if hop1_count > 0:
        breaking_risks.append(
            f"{hop1_count} direct neighbor symbol(s) at hop 1 rely directly on `{target['name']}`'s signature or return type."
        )
    if not breaking_risks:
        breaking_risks.append(
            f"No external cross-repo callers detected for `{target['name']}`; verify local unit tests in `{target['repo_name']}`."
        )

    intent_clause = f" Intent: {change_description.strip()}." if change_description else ""
    summary = (
        f"Modifying `{target['qualified_name']}` ({target['node_type']}) impacts "
        f"{total_other} symbol(s) across {len(metrics['impacted_repos'])} repository/ies "
        f"with {cross_edges} cross-repository API contract link(s).{intent_clause}"
    )

    checklist_lines = [
        f"### Migration Checklist for `{target['name']}` ({risk_level} Risk)",
        "",
        f"- [ ] **Origin Symbol:** Review `{target['repo_name']}` `{target['file_path']}:{target['start_line']}-{target['end_line']}` (`{target['name']}`).",
    ]
    for ce in cross_bridges[:5]:
        s = node_by_id.get(str(ce["source_node_id"]))
        if s:
            checklist_lines.append(
                f"- [ ] **Cross-Repo Consumer ({s['repo_name']}):** Update client call `{s['name']}` in `{s['file_path']}` (line {ce.get('call_site_line') or s['start_line']})."
            )
    for n in sorted((x for x in nodes if str(x["id"]) != target_id), key=lambda x: (x["depth"], x["repo_name"]))[:8]:
        checklist_lines.append(
            f"- [ ] **Hop {n['depth']} ({n['repo_name']}):** Verify `{n['name']}` in `{n['file_path']}:{n['start_line']}`."
        )
    checklist_lines.append(
        f"- [ ] **Verification:** Run contract & integration tests across {', '.join(metrics['impacted_repos'])}."
    )

    return {
        "node_id": target["id"],
        "qualified_name": target["qualified_name"],
        "risk_level": risk_level,
        "source_mode": "heuristic",
        "summary": summary,
        "impacted_repositories": impacted_repos,
        "breaking_risks": breaking_risks,
        "migration_checklist_markdown": "\n".join(checklist_lines),
        "total_impacted_nodes": total_other,
        "cross_repo_edges": cross_edges,
    }


async def generate_impact_brief(
    session: AsyncSession,
    node_id: UUID,
    direction: str = "both",
    depth: int = 3,
    change_description: str | None = None,
) -> dict[str, Any] | None:
    subgraph = await get_blast_radius(
        session=session,
        node_id=node_id,
        direction=direction,
        depth=depth,
        max_nodes=150,
    )
    if subgraph is None:
        return None

    target = next((n for n in subgraph["nodes"] if n["id"] == node_id), subgraph["nodes"][0])
    heuristic = _build_heuristic_brief(target, subgraph, change_description)

    settings = get_settings()
    if not settings.GEMINI_API_KEY and not settings.OPENAI_API_KEY:
        return heuristic

    meta, instructions = _load_impact_analyst_spec()
    compact_nodes = [
        {
            "repo": n["repo_name"],
            "type": n["node_type"],
            "name": n["name"],
            "file": f"{n['file_path']}:{n['start_line']}",
            "depth": n["depth"],
            "route": n["normalized_route"],
            "signature": n["signature"],
        }
        for n in subgraph["nodes"][:60]
    ]
    prompt_payload = {
        "target": {
            "qualified_name": target["qualified_name"],
            "node_type": target["node_type"],
            "signature": target["signature"],
            "normalized_route": target["normalized_route"],
            "change_description": change_description,
        },
        "metrics": subgraph["metrics"],
        "subgraph_nodes": compact_nodes,
    }

    system_prompt = (
        f"{instructions}\n\n"
        "Respond ONLY with valid JSON matching keys: "
        "risk_level (Low|Medium|High|Critical), summary (string), "
        "breaking_risks (list of strings), migration_checklist_markdown (string)."
    )

    try:
        llm_data: dict[str, Any] | None = None
        if settings.GEMINI_API_KEY:
            model_name = meta.get("model", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    url,
                    params={"key": settings.GEMINI_API_KEY},
                    json={
                        "system_instruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": json.dumps(prompt_payload)}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                resp.raise_for_status()
                text_out = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                llm_data = json.loads(text_out)
        elif settings.OPENAI_API_KEY:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": "gpt-4o-mini",
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(prompt_payload)},
                        ],
                    },
                )
                resp.raise_for_status()
                text_out = resp.json()["choices"][0]["message"]["content"]
                llm_data = json.loads(text_out)

        if llm_data and llm_data.get("risk_level") in ("Low", "Medium", "High", "Critical"):
            return {
                **heuristic,
                "risk_level": llm_data["risk_level"],
                "source_mode": "llm",
                "summary": llm_data.get("summary") or heuristic["summary"],
                "breaking_risks": llm_data.get("breaking_risks") or heuristic["breaking_risks"],
                "migration_checklist_markdown": (
                    llm_data.get("migration_checklist_markdown")
                    or heuristic["migration_checklist_markdown"]
                ),
            }
    except Exception as exc:
        logger.warning("LLM impact brief generation failed; using heuristic fallback: %s", exc)

    return heuristic
