from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import AsyncGenerator

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

# Ensure eager Celery execution in test suite before importing app modules
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://repograph:repograph@localhost:5432/repograph",
)
os.environ.setdefault(
    "SYNC_DATABASE_URL",
    "postgresql+psycopg://repograph:repograph@localhost:5432/repograph",
)

from app.core.celery_app import celery_app  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import AsyncSessionLocal, SyncSessionLocal, async_engine  # noqa: E402
from app.core.rate_limit import reset_rate_limiter_state  # noqa: E402
from app.core.redis_client import reset_shared_redis_client  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai.guardrails import reset_ai_guardrails_state  # noqa: E402
from app.services.impact_brief_service import clear_spec_cache  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def init_git_repo_from_fixture(fixture_name: str, dest_dir: Path) -> Path:
    src = FIXTURES_DIR / fixture_name
    target = dest_dir / fixture_name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(src, target)
    subprocess.run(["git", "-C", str(target), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(target), "config", "user.name", "Test User"], check=True)
    subprocess.run(
        ["git", "-C", str(target), "config", "user.email", "test@repograph.local"], check=True
    )
    subprocess.run(["git", "-C", str(target), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(target), "commit", "-m", "Initial fixture commit"],
        check=True,
        capture_output=True,
    )
    return target


@pytest.fixture(scope="session")
def ensure_schema() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", os.environ["SYNC_DATABASE_URL"])
    command.upgrade(alembic_cfg, "head")


@pytest.fixture
def clean_db(ensure_schema: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    storage_dir = tmp_path / "repos_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("REPO_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("CELERY_TASK_ALWAYS_EAGER", "true")
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "true")
    get_settings.cache_clear()
    clear_spec_cache()
    reset_ai_guardrails_state()
    reset_rate_limiter_state()
    reset_shared_redis_client()
    celery_app.conf.task_always_eager = True

    with SyncSessionLocal() as session:
        session.execute(text("TRUNCATE TABLE repositories, users CASCADE;"))
        session.commit()

    yield storage_dir

    get_settings.cache_clear()
    clear_spec_cache()
    reset_ai_guardrails_state()
    reset_rate_limiter_state()
    reset_shared_redis_client()


@pytest.fixture
def fixture_git_repos(clean_db: Path, tmp_path: Path) -> dict[str, Path]:
    remotes_dir = tmp_path / "git_remotes"
    remotes_dir.mkdir(parents=True, exist_ok=True)
    billing_repo = init_git_repo_from_fixture("billing_api", remotes_dir)
    portal_repo = init_git_repo_from_fixture("web_portal", remotes_dir)
    return {
        "billing_api": billing_repo,
        "web_portal": portal_repo,
    }


@pytest.fixture
async def anon_client(clean_db: Path) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await async_engine.dispose()


@pytest.fixture
async def admin_client(clean_db: Path) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/setup",
            json={
                "email": "admin@repograph.local",
                "display_name": "Admin User",
                "password": "AdminPassword123!",
            },
        )
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield client
    await async_engine.dispose()


@pytest.fixture
async def viewer_client(admin_client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    create_resp = await admin_client.post(
        "/api/v1/users",
        json={
            "email": "viewer@repograph.local",
            "display_name": "Viewer User",
            "password": "ViewerPassword123!",
            "role": "viewer",
        },
    )
    assert create_resp.status_code == 201, create_resp.text

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "viewer@repograph.local",
                "password": "ViewerPassword123!",
            },
        )
        assert login_resp.status_code == 200, login_resp.text
        token = login_resp.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield client


@pytest.fixture
async def async_session(clean_db: Path) -> AsyncGenerator:
    async with AsyncSessionLocal() as session:
        yield session
    await async_engine.dispose()
