from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import require_user
from app.schemas.ai import ImpactBriefRequest, ImpactBriefResponse
from app.services.impact_brief_service import generate_impact_brief

router = APIRouter(dependencies=[Depends(require_user)])


@router.post("/impact-brief", response_model=ImpactBriefResponse)
async def impact_brief_endpoint(
    payload: ImpactBriefRequest,
    session: AsyncSession = Depends(get_async_session),
) -> ImpactBriefResponse:
    data = await generate_impact_brief(
        session=session,
        node_id=payload.node_id,
        direction=payload.direction,
        depth=payload.depth,
        change_description=payload.change_description,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Target symbol node not found")
    return ImpactBriefResponse(**data)
