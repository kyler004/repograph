from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_async_session
from app.core.deps import AuthPrincipal, require_user
from app.core.rate_limit import rate_limit_by_ip
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    normalize_email,
    verify_password,
)
from app.models.auth import RefreshToken, User
from app.schemas.auth import (
    AuthStatusOut,
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    SetupAdminRequest,
    UserOut,
)

router = APIRouter()

REFRESH_COOKIE_NAME = "repograph_refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"
_SETUP_LOCK_KEY = 72839104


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


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path=REFRESH_COOKIE_PATH,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )


async def _issue_session_tokens(
    session: AsyncSession,
    response: Response,
    user: User,
    family_id: uuid.UUID | None = None,
) -> AuthTokenResponse:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_token(raw_refresh),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    session.add(refresh_row)
    await session.commit()
    await session.refresh(user)

    access_token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
    )
    _set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=_serialize_user(user),
    )


@router.get("/status", response_model=AuthStatusOut)
async def auth_status(
    session: AsyncSession = Depends(get_async_session),
) -> AuthStatusOut:
    settings = get_settings()
    user_count = await session.scalar(select(func.count(User.id))) or 0
    return AuthStatusOut(
        setup_required=user_count == 0,
        allow_self_registration=settings.ALLOW_SELF_REGISTRATION,
    )


@router.post(
    "/setup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_ip("auth", "AUTH_RATE_LIMIT_PER_MINUTE"))],
)
async def setup_initial_admin(
    payload: SetupAdminRequest,
    response: Response,
    session: AsyncSession = Depends(get_async_session),
) -> AuthTokenResponse:
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _SETUP_LOCK_KEY})
    user_count = await session.scalar(select(func.count(User.id))) or 0
    if user_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Workspace setup is already complete.",
        )

    pw_hash = await anyio.to_thread.run_sync(hash_password, payload.password)
    user = User(
        email=normalize_email(payload.email),
        display_name=payload.display_name.strip(),
        password_hash=pw_hash,
        role="admin",
        auth_provider="local",
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return await _issue_session_tokens(session, response, user)


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_ip("auth", "AUTH_RATE_LIMIT_PER_MINUTE"))],
)
async def register_viewer(
    payload: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_async_session),
) -> AuthTokenResponse:
    settings = get_settings()
    if not settings.ALLOW_SELF_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled. Contact an administrator.",
        )

    user_count = await session.scalar(select(func.count(User.id))) or 0
    if user_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial admin setup must be completed first.",
        )

    email_norm = normalize_email(payload.email)
    existing = await session.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    pw_hash = await anyio.to_thread.run_sync(hash_password, payload.password)
    user = User(
        email=email_norm,
        display_name=payload.display_name.strip(),
        password_hash=pw_hash,
        role="viewer",
        auth_provider="local",
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return await _issue_session_tokens(session, response, user)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_by_ip("auth", "AUTH_RATE_LIMIT_PER_MINUTE"))],
)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_async_session),
) -> AuthTokenResponse:
    email_norm = normalize_email(payload.email)
    user = await session.scalar(select(User).where(User.email == email_norm))
    if user is None or not await anyio.to_thread.run_sync(
        verify_password, payload.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    return await _issue_session_tokens(session, response, user)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_by_ip("auth", "AUTH_RATE_LIMIT_PER_MINUTE"))],
)
async def refresh_session(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_async_session),
) -> AuthTokenResponse:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    row = (
        await session.execute(
            select(RefreshToken, User)
            .join(User, User.id == RefreshToken.user_id)
            .where(RefreshToken.token_hash == hash_token(raw_refresh))
            .with_for_update(of=RefreshToken)
        )
    ).first()
    if row is None:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    token_row, user = row
    now = datetime.now(timezone.utc)

    # Refresh token reuse detection: revoke the entire token family immediately
    if token_row.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == token_row.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await session.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected; session revoked",
        )

    if token_row.expires_at <= now or not user.is_active:
        token_row.revoked_at = now
        await session.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired or account disabled",
        )

    token_row.revoked_at = now
    return await _issue_session_tokens(session, response, user, family_id=token_row.family_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        token_row = await session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
        )
        if token_row is not None:
            now = datetime.now(timezone.utc)
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == token_row.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()

    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
async def get_me(
    principal: AuthPrincipal = Depends(require_user),
) -> UserOut:
    user = principal.user
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=principal.effective_role,
        auth_provider=user.auth_provider,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    principal: AuthPrincipal = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    user = principal.user
    if not await anyio.to_thread.run_sync(
        verify_password, payload.current_password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    user.password_hash = await anyio.to_thread.run_sync(hash_password, payload.new_password)
    now = datetime.now(timezone.utc)
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
