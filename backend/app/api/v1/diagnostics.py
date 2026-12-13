from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import require_user
from app.core.rate_limit import rate_limit_by_user
from app.schemas.diagnostics import BridgesResponse, CyclesResponse, OrphansResponse
from app.services.diagnostics_service import (
    get_cross_repo_bridges,
    get_cycles,
    get_orphans,
)

router = APIRouter(
    dependencies=[
        Depends(require_user),
        Depends(rate_limit_by_user("api", "API_RATE_LIMIT_PER_MINUTE")),
    ]
)


@router.get("/orphans", response_model=OrphansResponse)
async def orphans_endpoint(
    repo_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
) -> OrphansResponse:
    data = await get_orphans(session=session, repo_id=repo_id, limit=limit, offset=offset)
    return OrphansResponse(**data)


@router.get("/cycles", response_model=CyclesResponse)
async def cycles_endpoint(
    repo_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
) -> CyclesResponse:
    data = await get_cycles(session=session, repo_id=repo_id, limit=limit, offset=offset)
    return CyclesResponse(**data)


@router.get("/bridges", response_model=BridgesResponse)
async def bridges_endpoint(
    repo_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
) -> BridgesResponse:
    data = await get_cross_repo_bridges(
        session=session, repo_id=repo_id, limit=limit, offset=offset
    )
    return BridgesResponse(**data)
