from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_user
from app.core.security import generate_api_key
from app.models.auth import ApiKey
from app.schemas.auth import ApiKeyCreatedOut, ApiKeyCreateRequest, ApiKeyOut

router = APIRouter()


def _serialize_key(row: ApiKey) -> ApiKeyOut:
    return ApiKeyOut(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        key_prefix=row.key_prefix,
        scope_role="admin" if row.scope_role == "admin" else "viewer",
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
    )


@router.get("", response_model=list[ApiKeyOut])
async def list_my_api_keys(
    principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[ApiKeyOut]:
    rows = list(
        (
            await session.scalars(
                select(ApiKey)
                .where(ApiKey.user_id == principal.user.id)
                .order_by(ApiKey.created_at.desc())
            )
        ).all()
    )
    return [_serialize_key(r) for r in rows]


@router.post("", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreateRequest,
    principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> ApiKeyCreatedOut:
    if payload.scope_role == "admin" and principal.effective_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin principals can create admin-scoped API keys.",
        )

    plaintext, prefix, key_hash = generate_api_key()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days is not None
        else None
    )

    row = ApiKey(
        user_id=principal.user.id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scope_role=payload.scope_role,
        expires_at=expires_at,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)

    base = _serialize_key(row)
    return ApiKeyCreatedOut(**base.model_dump(), api_key=plaintext)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: UUID,
    principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    row = await session.get(ApiKey, key_id)
    if row is None:
        raise HTTPException(status_code=404, detail="API key not found")

    if row.user_id != principal.user.id and principal.effective_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only revoke your own API keys",
        )

    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        await session.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
