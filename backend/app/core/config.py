import binascii
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_DEV_JWT_SECRET = "dev-insecure-jwt-secret-change-me-in-production-32bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RepoGraph API"
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"
    APP_ENV: str = "development"  # development | production

    DATABASE_URL: str = "postgresql+asyncpg://repograph:repograph@localhost:5432/repograph"
    SYNC_DATABASE_URL: str = "postgresql+psycopg://repograph:repograph@localhost:5432/repograph"
    REDIS_URL: str = "redis://localhost:6379/0"

    REPO_STORAGE_DIR: str = "/var/data/repograph/repos"
    ANTIGRAVITY_DIR: str = ""

    ALLOW_LOCAL_GIT_URLS: bool = False
    ALLOW_PRIVATE_GIT_HOSTS: bool = False
    WEBHOOK_MAX_PAYLOAD_BYTES: int = 5_242_880
    GIT_COMMAND_TIMEOUT_SECONDS: int = 120
    INDEX_TASK_SOFT_TIME_LIMIT_SECONDS: int = 300
    INDEX_TASK_TIME_LIMIT_SECONDS: int = 360

    CELERY_TASK_ALWAYS_EAGER: bool = False
    GEMINI_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None

    JWT_SECRET_KEY: str = _DEFAULT_DEV_JWT_SECRET
    SECRET_ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    ALLOW_SELF_REGISTRATION: bool = False
    BOOTSTRAP_ADMIN_EMAIL: str | None = None
    BOOTSTRAP_ADMIN_PASSWORD: str | None = None

    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://localhost:5173"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(v).strip() for v in parsed if str(v).strip()]
            return [part.strip() for part in stripped.split(",") if part.strip()]
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return ["http://localhost:3000", "http://localhost:5173"]

    def validate_production_secrets(self) -> None:
        if self.APP_ENV.lower() == "production":
            if self.JWT_SECRET_KEY == _DEFAULT_DEV_JWT_SECRET or len(self.JWT_SECRET_KEY) < 32:
                raise RuntimeError(
                    "APP_ENV=production requires JWT_SECRET_KEY to be set (>= 32 characters)."
                )
            enc_key = self.SECRET_ENCRYPTION_KEY.strip()
            if not enc_key:
                raise RuntimeError(
                    "APP_ENV=production requires SECRET_ENCRYPTION_KEY to be set."
                )
            try:
                Fernet(enc_key.encode("utf-8"))
            except (ValueError, binascii.Error) as exc:
                raise RuntimeError(
                    "APP_ENV=production requires SECRET_ENCRYPTION_KEY to be a valid "
                    "32-byte urlsafe base64 Fernet key."
                ) from exc
            if self.ALLOW_LOCAL_GIT_URLS:
                raise RuntimeError(
                    "APP_ENV=production forbids ALLOW_LOCAL_GIT_URLS=true."
                )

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
