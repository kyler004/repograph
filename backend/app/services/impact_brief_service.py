from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.repository import Repository
from app.schemas.ai import BlastDirection, ImpactBriefResponse
from app.services.ai.guardrails import (
    AIConcurrencyLimitError,
    acquire_llm_slot,
    build_brief_cache_key,
    get_cached_brief,
    set_cached_brief,
)
from app.services.ai.heuristic import build_heuristic_brief, compute_subgraph_stats
from app.services.ai.prompt_builder import build_impact_brief_prompt
from app.services.ai.prompts import get_impact_analyst_prompt
from app.services.ai.providers import AIProviderError, build_provider_chain
from app.services.graph_service import get_blast_radius

logger = logging.getLogger(__name__)

_LLM_SLOT_WAIT_TIMEOUT = 2.0


@dataclass(frozen=True)
class ImpactBriefContext:
    node_id: UUID
    direction: BlastDirection
    depth: int
    target: dict[str, Any]
    subgraph: dict[str, Any]
    repo_fingerprint: list[tuple[str, str | None, str | None]]
    max_nodes: int = 250


async def load_impact_brief_context(
    session: AsyncSession,
    node_id: UUID,
    direction: BlastDirection = "both",
    depth: int = 3,
    max_nodes: int = 250,
) -> ImpactBriefContext | None:
    subgraph = await get_blast_radius(
        session=session,
        node_id=node_id,
        direction=direction,
        depth=depth,
        max_nodes=max_nodes,
    )
    if subgraph is None:
        return None

    target = next((n for n in subgraph["nodes"] if n["id"] == node_id), subgraph["nodes"][0])
    repo_ids = sorted({n["repo_id"] for n in subgraph["nodes"]}, key=str)
    repo_fingerprint: list[tuple[str, str | None, str | None]] = []
    if repo_ids:
        repo_rows = (
            await session.execute(
                select(
                    Repository.id,
                    Repository.last_indexed_commit,
                    Repository.status,
                ).where(Repository.id.in_(repo_ids))
            )
        ).all()
        repo_fingerprint = sorted(
            [
                (
                    str(r_id),
                    commit_sha,
                    repo_status,
                )
                for r_id, commit_sha, repo_status in repo_rows
            ],
            key=lambda item: item[0],
        )

    return ImpactBriefContext(
        node_id=node_id,
        direction=direction,
        depth=depth,
        target=target,
        subgraph=subgraph,
        repo_fingerprint=repo_fingerprint,
        max_nodes=max_nodes,
    )


async def generate_impact_brief_from_context(
    context: ImpactBriefContext,
    change_description: str | None = None,
) -> ImpactBriefResponse:
    target = context.target
    subgraph = context.subgraph
    stats = compute_subgraph_stats(target, subgraph, context.direction)

    settings = get_settings()
    _instructions, prompt_hash = get_impact_analyst_prompt()
    providers = build_provider_chain(settings)
    if not providers:
        return build_heuristic_brief(target, subgraph, stats, change_description)

    cache_key = build_brief_cache_key(
        node_id=context.node_id,
        direction=context.direction,
        depth=context.depth,
        max_nodes=context.max_nodes,
        change_description=change_description,
        repo_fingerprint=context.repo_fingerprint,
        provider_targets=[(p.name, p.model) for p in providers],
        spec_hash=prompt_hash,
    )
    cached = await get_cached_brief(cache_key)
    if cached is not None:
        return cached

    system_prompt, user_message = build_impact_brief_prompt(
        target=target,
        subgraph=subgraph,
        stats=stats,
        direction=context.direction,
        depth=context.depth,
        max_nodes=context.max_nodes,
        change_description=change_description,
    )

    try:
        async with acquire_llm_slot(
            wait_timeout=_LLM_SLOT_WAIT_TIMEOUT,
            provider_count=len(providers),
        ):
            for provider in providers:
                try:
                    llm_output = await provider.generate(
                        system_prompt,
                        user_message,
                        timeout=settings.AI_TIMEOUT_SECONDS,
                    )
                    response = ImpactBriefResponse(
                        node_id=target["id"],
                        qualified_name=target["qualified_name"],
                        risk_level=llm_output.risk_level,
                        source_mode="llm",
                        provider=provider.name,
                        model=provider.model,
                        summary=llm_output.summary,
                        impacted_repositories=stats.impacted_repositories,
                        breaking_risks=llm_output.breaking_risks,
                        migration_checklist_markdown=llm_output.migration_checklist_markdown,
                        total_impacted_nodes=stats.total_impacted_nodes,
                        cross_repo_edges=stats.cross_repo_edges,
                        truncated=bool(subgraph["metrics"].get("truncated", False)),
                    )
                    await set_cached_brief(cache_key, response)
                    return response
                except AIProviderError as exc:
                    logger.warning(
                        "LLM impact brief generation failed (provider=%s, model=%s, status=%s): %s",
                        exc.provider,
                        exc.model,
                        exc.status_code,
                        exc.reason,
                    )
    except AIConcurrencyLimitError:
        logger.warning(
            "AI LLM concurrency cap reached (max=%s); falling back to heuristic brief",
            settings.AI_MAX_CONCURRENT_REQUESTS,
        )

    return build_heuristic_brief(target, subgraph, stats, change_description)


async def generate_impact_brief(
    session: AsyncSession,
    node_id: UUID,
    direction: BlastDirection = "both",
    depth: int = 3,
    change_description: str | None = None,
    max_nodes: int = 250,
) -> ImpactBriefResponse | None:
    context = await load_impact_brief_context(
        session=session,
        node_id=node_id,
        direction=direction,
        depth=depth,
        max_nodes=max_nodes,
    )
    if context is None:
        return None
    return await generate_impact_brief_from_context(
        context=context,
        change_description=change_description,
    )
