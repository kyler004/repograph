from __future__ import annotations

import base64
import socket
from unittest.mock import MagicMock
from urllib.parse import quote

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient

from app.api.v1 import repos as repos_api
from app.core.celery_app import _validate_worker_secrets
from app.core.config import get_settings
from app.core.crypto import (
    ENC_PREFIX,
    decrypt_secret,
    encrypt_secret,
    redact_secret_text,
)
from app.core.git_url import (
    canonicalize_git_url,
    validate_git_url_network,
    validate_git_url_syntax,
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


def test_git_url_syntax_and_ssrf_validation(
    clean_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "false")
    monkeypatch.setenv("ALLOW_PRIVATE_GIT_HOSTS", "false")
    get_settings.cache_clear()

    bad_urls = [
        "file:///etc/passwd",
        "/etc/passwd",
        "--upload-pack=evil",
        "ssh://git@github.com/org/repo.git",
        "git@github.com:org/repo.git",
        "ext::sh -c touch% /tmp/pwned",
        "http://github.com/org/repo.git",
        "https://ghp_tok@github.com/org/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "https://127.0.0.1/org/repo.git",
        "https://10.0.0.1/org/repo.git",
        "https://[::1]/org/repo.git",
        "https://localhost/org/repo.git",
        "https://github.com/org/repo.git?token=1",
    ]
    for bad in bad_urls:
        with pytest.raises(ValueError):
            validate_git_url_syntax(bad)

    # DNS resolution returning private / metadata IPs is rejected even for public-looking domain
    for bad_ip in ("169.254.169.254", "127.0.0.1", "10.0.0.5", "fe80::1"):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda _h, _p, type=None, ip=bad_ip: [
                (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
            ],
        )
        with pytest.raises(ValueError, match="disallowed"):
            validate_git_url_network("https://rebind.attacker.example/org/repo.git")

    # Canonicalization aligns HTTPS, SCP, SSH, and trailing slashes/.git
    assert canonicalize_git_url("https://github.com/Org/Repo.git") == "github.com/org/repo"
    assert canonicalize_git_url("https://github.com/org/repo/") == "github.com/org/repo"
    assert canonicalize_git_url("git@github.com:Org/Repo.git") == "github.com/org/repo"
    assert canonicalize_git_url("ssh://git@github.com:22/Org/Repo.git") == "github.com/org/repo"


@pytest.mark.asyncio
async def test_register_repo_rejects_ssrf_and_duplicate_canonical_url(
    admin_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Syntax & literal SSRF blocked with 422 via POST /api/v1/repos
    for bad in (
        "https://ghp_secret@github.com/org/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "http://github.com/org/repo.git",
        "--upload-pack=id",
    ):
        resp = await admin_client.post(
            "/api/v1/repos",
            json={"name": "bad-repo", "git_url": bad, "default_branch": "main"},
        )
        assert resp.status_code == 422, f"Expected 422 for {bad}, got {resp.status_code}: {resp.text}"

    # DNS-resolved private IP blocked with 422
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda _h, _p, type=None: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.20.30.40", 443))],
    )
    dns_bad = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "dns-rebind",
            "git_url": "https://internal.example.com/org/repo.git",
            "default_branch": "main",
        },
    )
    assert dns_bad.status_code == 422

    # Public IP succeeds and duplicate canonical URL under a different name fails with 409
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda _h, _p, type=None: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.121.4", 443))],
    )
    monkeypatch.setattr(repos_api.index_repository_task, "delay", MagicMock())

    first = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "my-service-one",
            "git_url": "https://github.com/org/repo.git",
            "default_branch": "main",
        },
    )
    assert first.status_code == 201, first.text

    dup = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "my-service-two",
            "git_url": "https://github.com/Org/Repo",
            "default_branch": "main",
        },
    )
    assert dup.status_code == 409, dup.text
