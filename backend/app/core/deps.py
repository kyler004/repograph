from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_async_session
from app.core.redis_client import get_shared_redis_client
from app.core.security import decode_access_token, hash_token
from app.models.auth import ApiKey, User

logger = logging.getLogger(__name__)


@dataclass
class AuthPrincipal:
    user: User
    effective_role: Literal["admin", "viewer"]
    auth_method: Literal["jwt", "api_key"]
    api_key_id: UUID | None = None


def _unauthorized(detail: str = "Authentication required") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _authenticate_api_key(
    raw_key: str,
    session: AsyncSession,
) -> AuthPrincipal:
    key_hash = hash_token(raw_key)
    row = (
        await session.execute(
            select(ApiKey, User)
            .join(User, User.id == ApiKey.user_id)
            .where(ApiKey.key_hash == key_hash)
        )
    ).first()
    if row is None:
        raise _unauthorized("Invalid API key")

    api_key, user = row
    now = datetime.now(timezone.utc)

    if api_key.revoked_at is not None:
        raise _unauthorized("API key has been revoked")
    if api_key.expires_at is not None and api_key.expires_at <= now:
        raise _unauthorized("API key has expired")
    if not user.is_active:
        raise _unauthorized("User account is inactive")

    should_touch = False
    redis_client = get_shared_redis_client(get_settings())
    if redis_client is not None:
        try:
            should_touch = bool(
                await redis_client.set(f"api_key:touch:{api_key.id}", "1", ex=60, nx=True)
            )
        except (RedisError, OSError, TimeoutError) as exc:
            logger.debug("API key Redis touch throttle fallback: %s", exc)
            should_touch = (
                api_key.last_used_at is None
                or (now - api_key.last_used_at) > timedelta(seconds=60)
            )
    else:
        should_touch = (
            api_key.last_used_at is None
            or (now - api_key.last_used_at) > timedelta(seconds=60)
        )

    if should_touch:
        await session.execute(
            update(ApiKey).where(ApiKey.id == api_key.id).values(last_used_at=now)
        )
        await session.commit()

    effective_role: Literal["admin", "viewer"] = (
        "admin" if (user.role == "admin" and api_key.scope_role == "admin") else "viewer"
    )
    return AuthPrincipal(
        user=user,
        effective_role=effective_role,
        auth_method="api_key",
        api_key_id=api_key.id,
    )


async def get_current_principal(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> AuthPrincipal:
    x_api_key = request.headers.get("x-api-key")
    auth_header = request.headers.get("authorization")

    bearer_token: str | None = None
    if auth_header:
        scheme, _, token = auth_header.partition(" ")
        if scheme.lower() == "bearer" and token.strip():
            bearer_token = token.strip()

    if x_api_key and x_api_key.strip():
        return await _authenticate_api_key(x_api_key.strip(), session)

    if bearer_token and bearer_token.startswith("rg_"):
        return await _authenticate_api_key(bearer_token, session)

    if not bearer_token:
        raise _unauthorized("Authentication required")

    try:
        payload = decode_access_token(bearer_token)
        user_id = UUID(str(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise _unauthorized("Invalid or expired access token") from exc

    user = await session.get(User, user_id)
    if user is None:
        raise _unauthorized("User account not found")
    if not user.is_active:
        raise _unauthorized("User account is inactive")

    effective_role: Literal["admin", "viewer"] = (
        "admin" if user.role == "admin" else "viewer"
    )
    return AuthPrincipal(
        user=user,
        effective_role=effective_role,
        auth_method="jwt",
    )


async def require_user(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> AuthPrincipal:
    return principal


async def require_admin(
    principal: AuthPrincipal = Depends(require_user),
) -> AuthPrincipal:
    if principal.effective_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return principal
