from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.schemas.ai import BlastDirection, ImpactBriefResponse
from app.services.ai.heuristic import build_heuristic_brief, compute_subgraph_stats
from app.services.ai.providers import AIProviderError, build_provider_chain
from app.services.graph_service import get_blast_radius

logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
def _load_spec_cached(spec_path_str: str) -> tuple[dict[str, Any], str, str]:
    spec_path = Path(spec_path_str)
    if not spec_path.is_file():
        logger.warning(
            "Impact analyst spec not found at %s; using minimal fallback prompt",
            spec_path,
        )
        fallback_instructions = "Evaluate cross-repo blast radius."
        spec_hash = hashlib.sha256(fallback_instructions.encode("utf-8")).hexdigest()[:16]
        return {"model": "gemini-2.5-flash"}, fallback_instructions, spec_hash

    raw = spec_path.read_text(encoding="utf-8", errors="replace")
    spec_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            try:
                parsed_meta = yaml.safe_load(parts[1])
            except yaml.YAMLError as exc:
                logger.warning("Malformed YAML frontmatter in %s: %s", spec_path, exc)
                return {}, parts[2].strip(), spec_hash
            if parsed_meta is None:
                return {}, parts[2].strip(), spec_hash
            if not isinstance(parsed_meta, dict):
                logger.warning(
                    "Non-mapping YAML frontmatter in %s; ignoring metadata",
                    spec_path,
                )
                return {}, parts[2].strip(), spec_hash
            return parsed_meta, parts[2].strip(), spec_hash
    return {}, raw, spec_hash


def _load_impact_analyst_spec() -> tuple[dict[str, Any], str, str]:
    settings = get_settings()
    spec_path = settings.resolve_antigravity_dir() / "subagents" / "impact-analyst.md"
    return _load_spec_cached(str(spec_path.resolve()))


def clear_spec_cache() -> None:
    _load_spec_cached.cache_clear()


def _build_llm_prompts(
    target: dict[str, Any],
    subgraph: dict[str, Any],
    instructions: str,
    change_description: str | None,
) -> tuple[str, dict[str, Any]]:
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
    return system_prompt, prompt_payload


async def generate_impact_brief(
    session: AsyncSession,
    node_id: UUID,
    direction: BlastDirection = "both",
    depth: int = 3,
    change_description: str | None = None,
) -> ImpactBriefResponse | None:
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

    settings = get_settings()
    spec_meta, instructions, _spec_hash = _load_impact_analyst_spec()
    providers = build_provider_chain(settings, spec_meta)
    if not providers:
        return build_heuristic_brief(target, subgraph, stats, change_description)

    system_prompt, prompt_payload = _build_llm_prompts(
        target=target,
        subgraph=subgraph,
        instructions=instructions,
        change_description=change_description,
    )

    for provider in providers:
        try:
            llm_output = await provider.generate(
                system_prompt,
                prompt_payload,
                timeout=settings.AI_TIMEOUT_SECONDS,
            )
            return ImpactBriefResponse(
                node_id=target["id"],
                qualified_name=target["qualified_name"],
                risk_level=llm_output.risk_level,
                source_mode="llm",
                summary=llm_output.summary,
                impacted_repositories=stats.impacted_repositories,
                breaking_risks=llm_output.breaking_risks,
                migration_checklist_markdown=llm_output.migration_checklist_markdown,
                total_impacted_nodes=stats.total_impacted_nodes,
                cross_repo_edges=stats.cross_repo_edges,
            )
        except AIProviderError as exc:
            logger.warning(
                "LLM impact brief generation failed (provider=%s, model=%s, status=%s): %s",
                exc.provider,
                exc.model,
                exc.status_code,
                exc.reason,
            )

    return build_heuristic_brief(target, subgraph, stats, change_description)
