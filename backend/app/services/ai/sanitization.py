from __future__ import annotations

import re

from app.core.crypto import redact_secret_text

_MAX_SIGNATURE_CHARS = 300
_MAX_FIELD_CHARS = 240
_MAX_ROUTE_CHARS = 200
_REDACTED = "***REDACTED***"

_INLINE_TOKEN_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{10,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\brg_[0-9a-fA-F]{8}_[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\benc:v1:[A-Za-z0-9_=-]+\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
)
_QUOTED_SECRET_ASSIGN_RE = re.compile(
    r"""(?i)((?:api[_-]?key|apikey|client[_-]?secret|clientsecret|secret|auth[_-]?token|authtoken|access[_-]?token|accesstoken|token|password|passwd|private[_-]?key|privatekey)\s*[:=]\s*["'])([^"']{4,})(["'])"""
)
_DELIMITER_TAG_RE = re.compile(r"(?i)<(/?\s*untrusted_[a-z0-9_]*[^>]*)>")


def sanitize_text_for_llm(text: str) -> str:
    scrubbed = redact_secret_text(text)
    for pattern in _INLINE_TOKEN_PATTERNS:
        scrubbed = pattern.sub(_REDACTED, scrubbed)
    return _QUOTED_SECRET_ASSIGN_RE.sub(rf"\1{_REDACTED}\3", scrubbed)


def sanitize_bounded_field(value: str | None, max_chars: int) -> str | None:
    if value is None:
        return None
    scrubbed = sanitize_text_for_llm(value)
    if len(scrubbed) > max_chars:
        return scrubbed[: max_chars - 3] + "..."
    return scrubbed


def sanitize_signature_for_llm(signature: str | None) -> str | None:
    return sanitize_bounded_field(signature, _MAX_SIGNATURE_CHARS)


def escape_delimiter_text(text: str) -> str:
    return _DELIMITER_TAG_RE.sub(r"&lt;\1&gt;", text)
