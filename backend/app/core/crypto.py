from __future__ import annotations

import base64
import binascii
import hashlib
import re
from collections.abc import Iterable
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

ENC_PREFIX = "enc:v1:"
_REDACTED_MARKER = "***REDACTED***"
_URL_USERINFO_RE = re.compile(r"(https?://)([^/\s@]+)@")
_AUTH_HEADER_RE = re.compile(r"(?i)(Authorization:\s*(?:Basic|Bearer)\s+)\S+")
_API_KEY_HEADER_RE = re.compile(r"(?i)((?:x-goog-api-key|x-api-key)\s*:\s*)\S+")
_QUERY_KEY_RE = re.compile(r"(?i)([?&](?:key|api_key|token)=)[^&\s'\"]+")


def _get_fernet() -> Fernet:
    settings = get_settings()
    is_prod = settings.APP_ENV.lower() == "production"
    raw_key = settings.SECRET_ENCRYPTION_KEY.strip()
    if raw_key:
        try:
            # Accept an explicit 32-byte urlsafe base64 Fernet key directly
            return Fernet(raw_key.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            if is_prod:
                raise RuntimeError(
                    "SECRET_ENCRYPTION_KEY must be a valid 32-byte urlsafe base64 Fernet key in production"
                ) from exc
            derived = base64.urlsafe_b64encode(hashlib.sha256(raw_key.encode("utf-8")).digest())
            return Fernet(derived)

    if is_prod:
        raise RuntimeError("SECRET_ENCRYPTION_KEY is required in production")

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


def redact_secret_text(text: str, secrets: Iterable[str | None] = ()) -> str:
    if not text:
        return text

    variants: set[str] = set()
    for secret in secrets:
        if not secret:
            continue
        for candidate in (secret, secret.strip()):
            if not candidate:
                continue
            variants.add(candidate)
            variants.add(quote(candidate, safe=""))
            variants.add(
                base64.b64encode(f"x-access-token:{candidate}".encode("utf-8")).decode("ascii")
            )
            variants.add(
                base64.b64encode(f"oauth2:{candidate}".encode("utf-8")).decode("ascii")
            )
            if ":" in candidate:
                variants.add(base64.b64encode(candidate.encode("utf-8")).decode("ascii"))

    scrubbed = text
    for variant in sorted(variants, key=len, reverse=True):
        scrubbed = scrubbed.replace(variant, _REDACTED_MARKER)

    scrubbed = _URL_USERINFO_RE.sub(rf"\1{_REDACTED_MARKER}@", scrubbed)
    scrubbed = _AUTH_HEADER_RE.sub(rf"\1{_REDACTED_MARKER}", scrubbed)
    scrubbed = _API_KEY_HEADER_RE.sub(rf"\1{_REDACTED_MARKER}", scrubbed)
    scrubbed = _QUERY_KEY_RE.sub(rf"\1{_REDACTED_MARKER}", scrubbed)
    return scrubbed
