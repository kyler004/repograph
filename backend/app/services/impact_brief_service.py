from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.repository import Repository
from app.schemas.ai import (
    AICircuitResetResponse,
    AIProviderStatus,
    AIStatusResponse,
    BlastDirection,
    ImpactBriefResponse,
    RiskLevel,
)
from app.services.ai.guardrails import (
    AIConcurrencyLimitError,
    acquire_llm_slot,
    build_brief_cache_key,
    coalesce_brief_generation,
    get_cached_brief,
    get_provider_circuit_state,
    is_provider_circuit_open,
    record_provider_failure,
    record_provider_success,
    set_cached_brief,
)
from app.services.ai.heuristic import (
    build_heuristic_brief,
    compute_risk_level,
    compute_subgraph_stats,
    max_risk_level,
)
from app.services.ai.prompt_builder import build_impact_brief_prompt
from app.services.ai.prompts import PROMPT_VERSION, get_impact_analyst_prompt
from app.services.ai.providers import AIProviderError, TokenUsage, build_provider_chain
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


def _log_ai_brief_event(
    *,
    node_id: UUID,
    direction: BlastDirection,
    depth: int,
    max_nodes: int,
    response: ImpactBriefResponse,
    subgraph: dict[str, Any],
    rubric_risk_level: RiskLevel,
    latency_ms: float,
    cache_hit: bool,
    coalesced: bool,
    fallback_reason: str | None,
    usage: TokenUsage | None = None,
    risk_level_floored: bool = False,
) -> None:
    payload = {
        "event": "ai_impact_brief",
        "node_id": str(node_id),
        "direction": direction,
        "depth": depth,
        "max_nodes": max_nodes,
        "source_mode": response.source_mode,
        "provider": response.provider,
        "model": response.model,
        "cache_hit": cache_hit,
        "coalesced": coalesced,
        "fallback_reason": fallback_reason,
        "truncated": response.truncated,
        "subgraph_nodes": len(subgraph["nodes"]),
        "subgraph_edges": len(subgraph["edges"]),
        "rubric_risk_level": rubric_risk_level,
        "risk_level_floored": risk_level_floored,
        "latency_ms": round(latency_ms, 2),
        "prompt_tokens": usage.prompt_tokens if usage else None,
        "completion_tokens": usage.completion_tokens if usage else None,
        "total_tokens": usage.total_tokens if usage else None,
    }
    logger.info(json.dumps(payload, separators=(",", ":")))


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
    *,
    force_refresh: bool = False,
) -> ImpactBriefResponse:
    started_at = time.perf_counter()
    target = context.target
    subgraph = context.subgraph
    stats = compute_subgraph_stats(target, subgraph, context.direction)
    rubric_risk_level = compute_risk_level(target, stats)

    settings = get_settings()
    _instructions, prompt_hash = get_impact_analyst_prompt()
    providers = build_provider_chain(settings)
    if not providers:
        response = build_heuristic_brief(target, subgraph, stats, change_description)
        _log_ai_brief_event(
            node_id=context.node_id,
            direction=context.direction,
            depth=context.depth,
            max_nodes=context.max_nodes,
            response=response,
            subgraph=subgraph,
            rubric_risk_level=rubric_risk_level,
            latency_ms=(time.perf_counter() - started_at) * 1000.0,
            cache_hit=False,
            coalesced=False,
            fallback_reason="no_provider_configured",
        )
        return response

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
    if not force_refresh:
        cached = await get_cached_brief(cache_key)
        if cached is not None:
            cached_resp = cached.model_copy(update={"cached": True})
            _log_ai_brief_event(
                node_id=context.node_id,
                direction=context.direction,
                depth=context.depth,
                max_nodes=context.max_nodes,
                response=cached_resp,
                subgraph=subgraph,
                rubric_risk_level=rubric_risk_level,
                latency_ms=(time.perf_counter() - started_at) * 1000.0,
                cache_hit=True,
                coalesced=False,
                fallback_reason=None,
            )
            return cached_resp

    usage_holder: list[TokenUsage] = []
    fallback_reason_holder: list[str | None] = [None]
    risk_floored_holder: list[bool] = [False]

    async def _execute_llm_or_fallback() -> ImpactBriefResponse:
        skipped_circuit = False
        eligible_providers = []
        for provider in providers:
            if await is_provider_circuit_open(provider.name):
                skipped_circuit = True
                logger.warning(
                    "Skipping AI provider %s (%s): circuit breaker is open",
                    provider.name,
                    provider.model,
                )
                continue
            eligible_providers.append(provider)

        if not eligible_providers:
            fallback_reason_holder[0] = "circuit_open"
            return build_heuristic_brief(target, subgraph, stats, change_description)

        system_prompt, user_message = build_impact_brief_prompt(
            target=target,
            subgraph=subgraph,
            stats=stats,
            direction=context.direction,
            depth=context.depth,
            max_nodes=context.max_nodes,
            change_description=change_description,
        )

        attempted_provider = False
        try:
            async with acquire_llm_slot(
                wait_timeout=_LLM_SLOT_WAIT_TIMEOUT,
                provider_count=len(eligible_providers),
            ):
                for provider in eligible_providers:
                    if await is_provider_circuit_open(provider.name):
                        skipped_circuit = True
                        logger.warning(
                            "Skipping AI provider %s (%s): circuit breaker is open",
                            provider.name,
                            provider.model,
                        )
                        continue

                    attempted_provider = True
                    try:
                        generate_meta = getattr(provider, "generate_with_metadata", None)
                        if callable(generate_meta):
                            gen_result = await generate_meta(
                                system_prompt,
                                user_message,
                                timeout=settings.AI_TIMEOUT_SECONDS,
                            )
                            llm_output = gen_result.output
                            usage_holder.append(gen_result.usage)
                        else:
                            llm_output = await provider.generate(
                                system_prompt,
                                user_message,
                                timeout=settings.AI_TIMEOUT_SECONDS,
                            )
                        await record_provider_success(provider.name)
                        effective_risk_level = max_risk_level(
                            rubric_risk_level,
                            llm_output.risk_level,
                        )
                        if effective_risk_level != llm_output.risk_level:
                            risk_floored_holder[0] = True
                            logger.warning(
                                "Floored LLM risk_level from %s to rubric minimum %s (provider=%s, model=%s)",
                                llm_output.risk_level,
                                effective_risk_level,
                                provider.name,
                                provider.model,
                            )
                        response = ImpactBriefResponse(
                            node_id=target["id"],
                            qualified_name=target["qualified_name"],
                            risk_level=effective_risk_level,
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
                            cached=False,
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
                        if getattr(exc, "retryable", False) or exc.status_code in {401, 403}:
                            opened = await record_provider_failure(provider.name)
                            if opened:
                                logger.warning(
                                    "Opened AI circuit breaker for provider %s after consecutive failures",
                                    provider.name,
                                )
        except AIConcurrencyLimitError:
            logger.warning(
                "AI LLM concurrency cap reached (max=%s); falling back to heuristic brief",
                settings.AI_MAX_CONCURRENT_REQUESTS,
            )
            fallback_reason_holder[0] = "concurrency_limit"
            return build_heuristic_brief(target, subgraph, stats, change_description)

        if skipped_circuit and not attempted_provider:
            fallback_reason_holder[0] = "circuit_open"
        else:
            fallback_reason_holder[0] = "provider_error"
        return build_heuristic_brief(target, subgraph, stats, change_description)

    if force_refresh:
        response = await _execute_llm_or_fallback()
        coalesced = False
    else:
        response, coalesced = await coalesce_brief_generation(
            cache_key,
            _execute_llm_or_fallback,
        )

    fallback_reason = (
        None
        if response.source_mode == "llm"
        else (
            fallback_reason_holder[0]
            or ("coalesced_fallback" if coalesced else "provider_error")
        )
    )
    _log_ai_brief_event(
        node_id=context.node_id,
        direction=context.direction,
        depth=context.depth,
        max_nodes=context.max_nodes,
        response=response,
        subgraph=subgraph,
        rubric_risk_level=rubric_risk_level,
        latency_ms=(time.perf_counter() - started_at) * 1000.0,
        cache_hit=False,
        coalesced=coalesced,
        fallback_reason=fallback_reason,
        usage=usage_holder[0] if usage_holder else None,
        risk_level_floored=risk_floored_holder[0],
    )
    return response


async def get_ai_status() -> AIStatusResponse:
    settings = get_settings()
    providers = build_provider_chain(settings)
    provider_statuses: list[AIProviderStatus] = []
    for provider in providers:
        if provider.name in ("gemini", "openai"):
            circuit_open, retry_after = await get_provider_circuit_state(provider.name)
            provider_statuses.append(
                AIProviderStatus(
                    provider=provider.name,
                    model=provider.model,
                    circuit_open=circuit_open,
                    circuit_retry_after_seconds=retry_after,
                )
            )
    return AIStatusResponse(
        mode=settings.AI_PROVIDER,
        effective_mode="llm" if provider_statuses else "heuristic",
        configured_providers=provider_statuses,
        fallback_mode="heuristic",
        prompt_version=PROMPT_VERSION,
        max_nodes_default=250,
        rate_limit_per_minute=settings.AI_RATE_LIMIT_PER_MINUTE,
        max_concurrent_requests=settings.AI_MAX_CONCURRENT_REQUESTS,
        cache_ttl_seconds=settings.AI_CACHE_TTL_SECONDS,
    )


async def reset_ai_circuit_breakers(
    provider: Literal["gemini", "openai"] | None = None,
    *,
    actor_user_id: UUID | None = None,
) -> AICircuitResetResponse:
    targets: list[Literal["gemini", "openai"]] = (
        [provider] if provider is not None else ["gemini", "openai"]
    )
    for target_provider in targets:
        await record_provider_success(target_provider)
    logger.info(
        json.dumps(
            {
                "event": "ai_circuit_breaker_reset",
                "admin_user_id": str(actor_user_id) if actor_user_id else None,
                "reset_providers": targets,
            },
            separators=(",", ":"),
        )
    )
    return AICircuitResetResponse(
        reset_providers=targets,
        status=await get_ai_status(),
    )


async def generate_impact_brief(
    session: AsyncSession,
    node_id: UUID,
    direction: BlastDirection = "both",
    depth: int = 3,
    change_description: str | None = None,
    max_nodes: int = 250,
    *,
    force_refresh: bool = False,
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
        force_refresh=force_refresh,
    )
