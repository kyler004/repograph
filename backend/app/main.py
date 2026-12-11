from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy import func, select, text

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, async_engine
from app.core.security import hash_password, normalize_email
from app.models.auth import User
from app.services.ai.guardrails import close_ai_redis_client
from app.services.ai.providers import close_ai_http_client

logger = logging.getLogger(__name__)
settings = get_settings()

_BOOTSTRAP_LOCK_KEY = 72839104


async def _bootstrap_initial_admin() -> None:
    if not settings.BOOTSTRAP_ADMIN_EMAIL or not settings.BOOTSTRAP_ADMIN_PASSWORD:
        return

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _BOOTSTRAP_LOCK_KEY},
        )
        user_count = await session.scalar(select(func.count(User.id))) or 0
        if user_count == 0:
            email_norm = normalize_email(settings.BOOTSTRAP_ADMIN_EMAIL)
            session.add(
                User(
                    email=email_norm,
                    display_name="Admin",
                    password_hash=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                    role="admin",
                    auth_provider="local",
                    is_active=True,
                )
            )
            await session.commit()
            logger.info("Bootstrapped initial admin user: %s", email_norm)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_secrets()
    if settings.APP_ENV.lower() != "production" and settings.JWT_SECRET_KEY.startswith(
        "dev-insecure-"
    ):
        logger.warning(
            "Using development JWT/encryption fallback keys; set JWT_SECRET_KEY and "
            "SECRET_ENCRYPTION_KEY in production."
        )
    try:
        await _bootstrap_initial_admin()
    except Exception as exc:
        logger.warning("Skipped bootstrap admin check on startup: %s", exc)
    try:
        yield
    finally:
        await close_ai_http_client()
        await close_ai_redis_client()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["system"])
async def health_check() -> dict:
    db_ok = False
    redis_ok = False

    async with async_engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
        db_ok = True

    if settings.CELERY_TASK_ALWAYS_EAGER:
        redis_ok = True
    else:
        try:
            r = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
            await r.ping()
            await r.aclose()
            redis_ok = True
        except Exception:
            redis_ok = False

    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "database": "ok" if db_ok else "error",
        "redis": "ok" if redis_ok else "error",
        "version": settings.APP_VERSION,
    }
