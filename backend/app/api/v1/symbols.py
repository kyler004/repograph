from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import require_user
from app.core.rate_limit import rate_limit_by_user
from app.schemas.graph import SymbolSearchItem, SymbolSourceOut
from app.services.graph_service import get_symbol_source, search_symbols

router = APIRouter(
    dependencies=[
        Depends(require_user),
        Depends(rate_limit_by_user("api", "API_RATE_LIMIT_PER_MINUTE")),
    ]
)


@router.get("/search", response_model=list[SymbolSearchItem])
async def search_symbols_endpoint(
    q: str = Query(default=""),
    repo_id: UUID | None = Query(default=None),
    node_type: str | None = Query(default=None, alias="type"),
    limit: int = Query(default=25, ge=1, le=100),
    session: AsyncSession = Depends(get_async_session),
) -> list[SymbolSearchItem]:
    items = await search_symbols(
        session=session,
        q=q,
        repo_id=repo_id,
        node_type=node_type,
        limit=limit,
    )
    return [SymbolSearchItem(**item) for item in items]


@router.get("/{node_id}/source", response_model=SymbolSourceOut)
async def get_symbol_source_endpoint(
    node_id: UUID,
    session: AsyncSession = Depends(get_async_session),
) -> SymbolSourceOut:
    data = await get_symbol_source(session=session, node_id=node_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Symbol node not found")
    return SymbolSourceOut(**data)
