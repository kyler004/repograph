from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import require_user
from app.core.rate_limit import rate_limit_by_user
from app.schemas.graph import BlastRadiusResponse, OverviewResponse, ShortestPathResponse
from app.services.graph_service import (
    get_blast_radius,
    get_overview_graph,
    get_shortest_path,
)

router = APIRouter(
    dependencies=[
        Depends(require_user),
        Depends(rate_limit_by_user("api", "API_RATE_LIMIT_PER_MINUTE")),
    ]
)


@router.get("/blast-radius", response_model=BlastRadiusResponse)
async def blast_radius_endpoint(
    node_id: UUID = Query(...),
    direction: Literal["upstream", "downstream", "both"] = Query(default="both"),
    depth: int = Query(default=3, ge=1, le=6),
    max_nodes: int = Query(default=250, ge=1, le=2000),
    session: AsyncSession = Depends(get_async_session),
) -> BlastRadiusResponse:
    data = await get_blast_radius(
        session=session,
        node_id=node_id,
        direction=direction,
        depth=depth,
        max_nodes=max_nodes,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Target symbol node not found")
    return BlastRadiusResponse(**data)


@router.get("/shortest-path", response_model=ShortestPathResponse)
async def shortest_path_endpoint(
    source_id: UUID = Query(...),
    target_id: UUID = Query(...),
    max_depth: int = Query(default=10, ge=1, le=20),
    session: AsyncSession = Depends(get_async_session),
) -> ShortestPathResponse:
    data = await get_shortest_path(
        session=session,
        source_id=source_id,
        target_id=target_id,
        max_depth=max_depth,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Source or target node not found")
    return ShortestPathResponse(**data)


@router.get("/overview", response_model=OverviewResponse)
async def overview_graph_endpoint(
    repo_id: UUID | None = Query(default=None),
    limit: int = Query(default=120, ge=1, le=500),
    session: AsyncSession = Depends(get_async_session),
) -> OverviewResponse:
    data = await get_overview_graph(session=session, repo_id=repo_id, limit=limit)
    return OverviewResponse(**data)
