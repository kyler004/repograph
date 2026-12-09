from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

ENC_PREFIX = "enc:v1:"


def _get_fernet() -> Fernet:
    settings = get_settings()
    raw_key = settings.SECRET_ENCRYPTION_KEY.strip()
    if raw_key:
        try:
            # Accept an explicit 32-byte urlsafe base64 Fernet key directly
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            derived = base64.urlsafe_b64encode(hashlib.sha256(raw_key.encode("utf-8")).digest())
            return Fernet(derived)

    # Development fallback derived from JWT_SECRET_KEY (production enforces SECRET_ENCRYPTION_KEY)
    derived = base64.urlsafe_b64encode(
        hashlib.sha256(settings.JWT_SECRET_KEY.encode("utf-8")).digest()
    )
    return Fernet(derived)


def encrypt_secret(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.startswith(ENC_PREFIX):
        return stripped
    token = _get_fernet().encrypt(stripped.encode("utf-8")).decode("utf-8")
    return f"{ENC_PREFIX}{token}"


def decrypt_secret(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.startswith(ENC_PREFIX):
        return value
    raw_token = value[len(ENC_PREFIX) :]
    try:
        return _get_fernet().decrypt(raw_token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored secret with configured key") from exc
