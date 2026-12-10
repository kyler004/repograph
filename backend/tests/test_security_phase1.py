from __future__ import annotations

import base64
from urllib.parse import quote

import pytest
from cryptography.fernet import Fernet

from app.core.celery_app import _validate_worker_secrets
from app.core.config import get_settings
from app.core.crypto import (
    ENC_PREFIX,
    decrypt_secret,
    encrypt_secret,
    redact_secret_text,
)


def test_encrypt_secret_does_not_bypass_enc_prefix(clean_db) -> None:
    spoofed = f"{ENC_PREFIX}not-actually-ciphertext"
    stored = encrypt_secret(spoofed)
    assert stored is not None
    assert stored != spoofed
    assert stored.startswith(ENC_PREFIX)
    assert decrypt_secret(stored) == spoofed


def test_production_secret_validation_api_and_worker(
    clean_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    valid_jwt = "a" * 32
    valid_fernet = Fernet.generate_key().decode("utf-8")

    # Missing SECRET_ENCRYPTION_KEY in production fails
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", valid_jwt)
    monkeypatch.setenv("SECRET_ENCRYPTION_KEY", "")
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="SECRET_ENCRYPTION_KEY"):
        get_settings().validate_production_secrets()
    with pytest.raises(RuntimeError, match="SECRET_ENCRYPTION_KEY"):
        _validate_worker_secrets()

    # Malformed (non-Fernet) SECRET_ENCRYPTION_KEY in production fails
    monkeypatch.setenv("SECRET_ENCRYPTION_KEY", "not-a-valid-fernet-key")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Fernet"):
        get_settings().validate_production_secrets()
    with pytest.raises(RuntimeError, match="Fernet"):
        _validate_worker_secrets()
    with pytest.raises(RuntimeError, match="Fernet"):
        encrypt_secret("ghp_test")

    # ALLOW_LOCAL_GIT_URLS=true forbidden in production
    monkeypatch.setenv("SECRET_ENCRYPTION_KEY", valid_fernet)
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "true")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="ALLOW_LOCAL_GIT_URLS"):
        get_settings().validate_production_secrets()

    # Valid production config passes on both Settings and worker_init
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "false")
    get_settings.cache_clear()
    get_settings().validate_production_secrets()
    _validate_worker_secrets()


def test_redact_secret_text_scrubs_raw_encoded_basic_and_userinfo() -> None:
    secret = "ghp_My/Sec@ret:123"
    encoded = quote(secret, safe="")
    gh_b64 = base64.b64encode(f"x-access-token:{secret}".encode("utf-8")).decode("ascii")
    gl_b64 = base64.b64encode(f"oauth2:{secret}".encode("utf-8")).decode("ascii")
    raw_b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")

    sample = (
        f"Cmd failed: git -c http.extraHeader='Authorization: Basic {gh_b64}' "
        f"clone https://x-access-token:{secret}@github.com/org/repo.git "
        f"urlenc={encoded} gitlab={gl_b64} rawb64={raw_b64} "
        f"bearer='Authorization: Bearer secret_bearer_xyz'"
    )
    redacted = redact_secret_text(sample, [secret])

    assert secret not in redacted
    assert encoded not in redacted
    assert gh_b64 not in redacted
    assert gl_b64 not in redacted
    assert raw_b64 not in redacted
    assert "secret_bearer_xyz" not in redacted
    assert "https://***REDACTED***@github.com/org/repo.git" in redacted
