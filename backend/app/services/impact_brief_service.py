from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

import httpx
import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.schemas.ai import BlastDirection
from app.services.ai.heuristic import build_heuristic_brief, compute_subgraph_stats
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


async def generate_impact_brief(
    session: AsyncSession,
    node_id: UUID,
    direction: BlastDirection = "both",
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
    stats = compute_subgraph_stats(target, subgraph, direction)
    heuristic = build_heuristic_brief(target, subgraph, stats, change_description).model_dump()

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
