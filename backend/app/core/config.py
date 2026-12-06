from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RepoGraph API"
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://repograph:repograph@localhost:5432/repograph"
    SYNC_DATABASE_URL: str = "postgresql+psycopg://repograph:repograph@localhost:5432/repograph"
    REDIS_URL: str = "redis://localhost:6379/0"

    REPO_STORAGE_DIR: str = "/var/data/repograph/repos"
    ANTIGRAVITY_DIR: str = ""

    CELERY_TASK_ALWAYS_EAGER: bool = False
    GEMINI_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None

    CORS_ORIGINS: list[str] = ["*"]

    def resolve_antigravity_dir(self) -> Path:
        if self.ANTIGRAVITY_DIR:
            candidate = Path(self.ANTIGRAVITY_DIR)
            if candidate.exists():
                return candidate
        app_candidate = Path("/app/.antigravity")
        if app_candidate.exists():
            return app_candidate
        # Fallback relative to repository root (backend/app/core/config.py -> ../../..)
        repo_root = Path(__file__).resolve().parents[3]
        return repo_root / ".antigravity"


@lru_cache
def get_settings() -> Settings:
    return Settings()
