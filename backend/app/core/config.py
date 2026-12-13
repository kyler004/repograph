import binascii
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_DEV_JWT_SECRET = "dev-insecure-jwt-secret-change-me-in-production-32bytes"
_AI_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_ai_model_name(value: Any, *, field_name: str = "model") -> str:
    if not isinstance(value, str):
        raise ValueError(f"Invalid AI {field_name} name")
    stripped = value.strip()
    if not stripped or ".." in stripped or not _AI_MODEL_NAME_RE.fullmatch(stripped):
        raise ValueError(f"Invalid AI {field_name} name")
    return stripped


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
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=200)
    SYNC_DB_POOL_SIZE: int = Field(default=3, ge=1, le=50)
    SYNC_DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=100)
    REDIS_URL: str = "redis://localhost:6379/0"

    REPO_STORAGE_DIR: str = "/var/data/repograph/repos"
    ANTIGRAVITY_DIR: str = ""

    ALLOW_LOCAL_GIT_URLS: bool = False
    ALLOW_PRIVATE_GIT_HOSTS: bool = False
    WEBHOOK_MAX_PAYLOAD_BYTES: int = 5_242_880
    GIT_COMMAND_TIMEOUT_SECONDS: int = 120
    INDEX_TASK_SOFT_TIME_LIMIT_SECONDS: int = 300
    INDEX_TASK_TIME_LIMIT_SECONDS: int = 360
    INDEX_MAX_FILE_BYTES: int = Field(default=524_288, ge=1024, le=10_485_760)
    STALE_RUN_GRACE_SECONDS: int = Field(default=60, ge=10, le=3600)
    REFRESH_TOKEN_RETENTION_DAYS: int = Field(default=7, ge=1, le=365)
    INDEX_RUN_RETENTION_DAYS: int = Field(default=30, ge=1, le=365)
    INDEX_RUN_KEEP_MIN_PER_REPO: int = Field(default=20, ge=1, le=500)

    CELERY_TASK_ALWAYS_EAGER: bool = False
    GEMINI_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    AI_PROVIDER: Literal["auto", "gemini", "openai", "heuristic"] = "auto"
    GEMINI_MODEL: str | None = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    AI_TIMEOUT_SECONDS: float = Field(default=20.0, ge=1.0, le=120.0)
    AI_MAX_CONCURRENT_REQUESTS: int = Field(default=10, ge=1, le=100)
    AI_RATE_LIMIT_PER_MINUTE: int = Field(default=20, ge=1, le=1000)
    AI_CACHE_TTL_SECONDS: int = Field(default=900, ge=0, le=86400)

    JWT_SECRET_KEY: str = _DEFAULT_DEV_JWT_SECRET
    SECRET_ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    ALLOW_SELF_REGISTRATION: bool = False
    BOOTSTRAP_ADMIN_EMAIL: str | None = None
    BOOTSTRAP_ADMIN_PASSWORD: str | None = None
    ENABLE_API_DOCS: bool | None = None

    AUTH_RATE_LIMIT_PER_MINUTE: int = Field(default=30, ge=1, le=10_000)
    WEBHOOK_RATE_LIMIT_PER_MINUTE: int = Field(default=120, ge=1, le=10_000)
    API_RATE_LIMIT_PER_MINUTE: int = Field(default=300, ge=1, le=100_000)
    DIAGNOSTICS_CACHE_TTL_SECONDS: int = Field(default=60, ge=0, le=3600)

    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://localhost:5173"]

    def should_enable_docs(self) -> bool:
        if self.ENABLE_API_DOCS is not None:
            return self.ENABLE_API_DOCS
        return self.APP_ENV.lower() != "production"

    @field_validator("AI_PROVIDER", mode="before")
    @classmethod
    def _normalize_ai_provider(cls, value: Any) -> Any:
        if value is None:
            return "auto"
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped or "auto"
        return value

    @field_validator("GEMINI_MODEL", mode="before")
    @classmethod
    def _validate_gemini_model(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            return validate_ai_model_name(stripped, field_name="Gemini model")
        return validate_ai_model_name(value, field_name="Gemini model")

    @field_validator("OPENAI_MODEL", mode="before")
    @classmethod
    def _validate_openai_model(cls, value: Any) -> str:
        if value is None:
            return "gpt-4o-mini"
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return "gpt-4o-mini"
            return validate_ai_model_name(stripped, field_name="OpenAI model")
        return validate_ai_model_name(value, field_name="OpenAI model")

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
            if not self.COOKIE_SECURE:
                raise RuntimeError(
                    "APP_ENV=production requires COOKIE_SECURE=true."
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
