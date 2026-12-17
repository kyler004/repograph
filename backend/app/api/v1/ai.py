from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_admin, require_user
from app.core.rate_limit import rate_limit_by_user
from app.schemas.ai import (
    AICircuitResetRequest,
    AICircuitResetResponse,
    AIStatusResponse,
    ImpactBriefRequest,
    ImpactBriefResponse,
)
from app.services.ai.guardrails import AIRateLimitExceededError, check_ai_rate_limit
from app.services.impact_brief_service import (
    generate_impact_brief_from_context,
    get_ai_status,
    load_impact_brief_context,
    reset_ai_circuit_breakers,
)

router = APIRouter(dependencies=[Depends(require_user)])


@router.get(
    "/status",
    response_model=AIStatusResponse,
    dependencies=[Depends(rate_limit_by_user("api", "API_RATE_LIMIT_PER_MINUTE"))],
)
async def ai_status_endpoint() -> AIStatusResponse:
    return await get_ai_status()


@router.post(
    "/circuit-breaker/reset",
    response_model=AICircuitResetResponse,
    dependencies=[
        Depends(require_admin),
        Depends(rate_limit_by_user("api", "API_RATE_LIMIT_PER_MINUTE")),
    ],
)
async def ai_circuit_breaker_reset_endpoint(
    payload: AICircuitResetRequest | None = None,
    principal: AuthPrincipal = Depends(require_admin),
) -> AICircuitResetResponse:
    return await reset_ai_circuit_breakers(
        payload.provider if payload else None,
        actor_user_id=principal.user.id,
    )


@router.post("/impact-brief", response_model=ImpactBriefResponse)
async def impact_brief_endpoint(
    payload: ImpactBriefRequest,
    principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> ImpactBriefResponse:
    user_id = principal.user.id
    await session.close()

    try:
        await check_ai_rate_limit(user_id)
    except AIRateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI impact brief rate limit exceeded. Please retry later.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc

    try:
        context = await load_impact_brief_context(
            session=session,
            node_id=payload.node_id,
            direction=payload.direction,
            depth=payload.depth,
            max_nodes=payload.max_nodes,
        )
    finally:
        await session.close()

    if context is None:
        raise HTTPException(status_code=404, detail="Target symbol node not found")

    return await generate_impact_brief_from_context(
        context=context,
        change_description=payload.change_description,
        force_refresh=payload.force_refresh,
    )
