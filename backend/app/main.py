from __future__ import annotations

import json
import logging
import socket
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select, text

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, async_engine, sync_engine
from app.core.redis_client import close_shared_redis_client, get_shared_redis_client
from app.core.security import hash_password, normalize_email
from app.models.auth import User
from app.services.ai.guardrails import close_ai_redis_client
from app.services.ai.providers import close_ai_http_client

logger = logging.getLogger(__name__)
settings = get_settings()

_BOOTSTRAP_LOCK_KEY = 72839104
_HOSTNAME = socket.gethostname()


async def _bootstrap_initial_admin() -> None:
    cfg = get_settings()
    if not cfg.BOOTSTRAP_ADMIN_EMAIL or not cfg.BOOTSTRAP_ADMIN_PASSWORD:
        return

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _BOOTSTRAP_LOCK_KEY},
        )
        user_count = await session.scalar(select(func.count(User.id))) or 0
        if user_count == 0:
            email_norm = normalize_email(cfg.BOOTSTRAP_ADMIN_EMAIL)
            session.add(
                User(
                    email=email_norm,
                    display_name="Admin",
                    password_hash=hash_password(cfg.BOOTSTRAP_ADMIN_PASSWORD),
                    role="admin",
                    auth_provider="local",
                    is_active=True,
                )
            )
            await session.commit()
            logger.info("Bootstrapped initial admin user: %s", email_norm)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    cfg.validate_production_secrets()
    if cfg.APP_ENV.lower() != "production" and cfg.JWT_SECRET_KEY.startswith("dev-insecure-"):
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
        await close_shared_redis_client()
        await async_engine.dispose()
        sync_engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.should_enable_docs() else None,
    openapi_url="/openapi.json" if settings.should_enable_docs() else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next) -> Response:
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    start = time.perf_counter()
    status_code = 500
    response: Response | None = None
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Served-By"] = _HOSTNAME
        return response
    finally:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        client_ip = request.client.host if request.client else None
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "served_by": _HOSTNAME,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "latency_ms": latency_ms,
                    "client_ip": client_ip,
                }
            )
        )


app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health/live", tags=["system"])
async def liveness_check() -> dict[str, str]:
    cfg = get_settings()
    return {
        "status": "ok",
        "version": cfg.APP_VERSION,
        "served_by": _HOSTNAME,
    }


async def _check_readiness() -> Response:
    cfg = get_settings()
    db_ok = False
    redis_ok = False

    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    redis_client = get_shared_redis_client(cfg)
    if redis_client is None:
        redis_ok = cfg.CELERY_TASK_ALWAYS_EAGER
    else:
        try:
            await redis_client.ping()
            redis_ok = True
        except Exception:
            redis_ok = False

    overall_ok = db_ok and redis_ok
    payload = {
        "status": "ok" if overall_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "redis": "ok" if redis_ok else "error",
        "version": cfg.APP_VERSION,
        "served_by": _HOSTNAME,
    }
    return JSONResponse(
        content=payload,
        status_code=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@app.get("/health/ready", tags=["system"])
async def readiness_check() -> Response:
    return await _check_readiness()


@app.get("/health", tags=["system"])
async def health_check() -> Response:
    return await _check_readiness()
