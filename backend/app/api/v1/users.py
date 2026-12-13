from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_admin
from app.core.security import hash_password, normalize_email
from app.models.auth import RefreshToken, User
from app.schemas.auth import UserCreateRequest, UserOut, UserUpdateRequest

router = APIRouter(dependencies=[Depends(require_admin)])


def _serialize_user(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role="admin" if user.role == "admin" else "viewer",
        auth_provider=user.auth_provider,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


async def _count_other_active_admins(session: AsyncSession, exclude_user_id: UUID) -> int:
    count = await session.scalar(
        select(func.count(User.id)).where(
            User.id != exclude_user_id,
            User.role == "admin",
            User.is_active.is_(True),
        )
    )
    return int(count or 0)


@router.get("", response_model=list[UserOut])
async def list_users(
    session: AsyncSession = Depends(get_async_session),
) -> list[UserOut]:
    users = list(
        (await session.scalars(select(User).order_by(User.created_at.asc()))).all()
    )
    return [_serialize_user(u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    session: AsyncSession = Depends(get_async_session),
) -> UserOut:
    email_norm = normalize_email(payload.email)
    existing = await session.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{email_norm}' already exists.",
        )

    pw_hash = await anyio.to_thread.run_sync(hash_password, payload.password)
    user = User(
        email=email_norm,
        display_name=payload.display_name.strip(),
        password_hash=pw_hash,
        role=payload.role,
        auth_provider="local",
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return _serialize_user(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
) -> UserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    next_role = payload.role if payload.role is not None else user.role
    next_active = payload.is_active if payload.is_active is not None else user.is_active

    if user.role == "admin" and user.is_active and (next_role != "admin" or not next_active):
        other_admins = await _count_other_active_admins(session, user.id)
        if other_admins < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote or deactivate the last active admin",
            )

    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password is not None:
        user.password_hash = await anyio.to_thread.run_sync(hash_password, payload.password)

    if payload.is_active is False or payload.password is not None:
        now = datetime.now(timezone.utc)
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    await session.commit()
    await session.refresh(user)
    return _serialize_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    principal: AuthPrincipal = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    if user_id == principal.user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own user account",
        )

    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role == "admin" and user.is_active:
        other_admins = await _count_other_active_admins(session, user.id)
        if other_admins < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete the last active admin",
            )

    await session.delete(user)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
