from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import socket
import subprocess
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import quote

import pytest
from cryptography.fernet import Fernet
from git import GitCommandError, Repo
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import repos as repos_api
from app.api.v1 import webhooks as webhooks_api
from app.core.celery_app import _validate_worker_secrets
from app.core.config import get_settings
from app.core.crypto import (
    ENC_PREFIX,
    decrypt_secret,
    encrypt_secret,
    redact_secret_text,
)
from app.core.database import SyncSessionLocal
from app.core.git_url import (
    canonicalize_git_url,
    validate_git_url_network,
    validate_git_url_syntax,
)
from app.indexer import git_sync
from app.indexer.pipeline import index_repository
from app.models.graph import GraphNode
from app.models.repository import IndexRun, Repository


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

    # COOKIE_SECURE=false forbidden in production
    monkeypatch.setenv("ALLOW_LOCAL_GIT_URLS", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        get_settings().validate_production_secrets()

    # Valid production config passes on both Settings and worker_init
    monkeypatch.setenv("COOKIE_SECURE", "true")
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


def test_build_git_env_origin_scoped_headers() -> None:
    gh_env = git_sync._build_git_env("https://github.com/org/repo.git", "ghp_tok123")
    assert gh_env["GIT_TERMINAL_PROMPT"] == "0"
    assert gh_env["GIT_CONFIG_COUNT"] == "1"
    assert gh_env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
    expected_gh = base64.b64encode(b"x-access-token:ghp_tok123").decode("ascii")
    assert gh_env["GIT_CONFIG_VALUE_0"] == f"Authorization: Basic {expected_gh}"

    gl_env = git_sync._build_git_env("https://gitlab.example.com/org/repo.git", "glpat_abc")
    expected_gl = base64.b64encode(b"oauth2:glpat_abc").decode("ascii")
    assert gl_env["GIT_CONFIG_KEY_0"] == "http.https://gitlab.example.com/.extraHeader"
    assert gl_env["GIT_CONFIG_VALUE_0"] == f"Authorization: Basic {expected_gl}"

    custom_env = git_sync._build_git_env("https://git.corp.example/org/repo.git", "svc:pw99")
    expected_custom = base64.b64encode(b"svc:pw99").decode("ascii")
    assert custom_env["GIT_CONFIG_VALUE_0"] == f"Authorization: Basic {expected_custom}"

    file_env = git_sync._build_git_env("file:///tmp/local_repo", "ghp_tok123")
    assert file_env == {"GIT_TERMINAL_PROMPT": "0"}


def test_failed_clone_redacts_auth_token_and_leaves_clean_git_config(
    clean_db: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    real_clone_from = Repo.clone_from
    secret_tok = "ghp_ultra_secret_999"
    b64_hdr = base64.b64encode(f"x-access-token:{secret_tok}".encode("utf-8")).decode("ascii")

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda _h, _p, type=None: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.121.4", 443))],
    )

    def _failing_clone(*_args, **_kwargs):
        raise GitCommandError(
            ["git", "clone", f"https://x-access-token:{secret_tok}@github.com/org/private.git"],
            128,
            stderr=f"fatal: Authentication failed Authorization: Basic {b64_hdr}".encode("utf-8"),
        )

    monkeypatch.setattr(git_sync.Repo, "clone_from", _failing_clone)

    with SyncSessionLocal() as sync_sess:
        repo = Repository(
            name="private-fail-repo",
            git_url="https://github.com/org/private.git",
            default_branch="main",
            auth_token=encrypt_secret(secret_tok),
        )
        sync_sess.add(repo)
        sync_sess.commit()
        repo_id = repo.id

        with caplog.at_level(logging.ERROR):
            with pytest.raises(RuntimeError) as exc_info:
                index_repository(sync_sess, repo_id)

        assert secret_tok not in str(exc_info.value)
        assert b64_hdr not in str(exc_info.value)

        sync_sess.expire_all()
        repo_row = sync_sess.get(Repository, repo_id)
        assert repo_row is not None
        assert repo_row.status == "failed"
        assert repo_row.last_error is not None
        assert secret_tok not in repo_row.last_error
        assert b64_hdr not in repo_row.last_error

        run_row = sync_sess.scalar(select(IndexRun).where(IndexRun.repo_id == repo_id))
        assert run_row is not None
        assert run_row.status == "failed"
        assert run_row.error_message is not None
        assert secret_tok not in run_row.error_message
        assert b64_hdr not in run_row.error_message

    assert secret_tok not in caplog.text
    assert b64_hdr not in caplog.text

    # Also verify a successful clone writes zero token/extraHeader entries to .git/config
    src_repo = tmp_path / "clean_remote"
    src_repo.mkdir()
    subprocess.run(["git", "-C", str(src_repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(src_repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(src_repo), "config", "user.email", "t@example.com"], check=True)
    (src_repo / "app.py").write_text("def hello():\n    return 'ok'\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(src_repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(src_repo), "commit", "-m", "init"], check=True, capture_output=True)

    monkeypatch.setattr(
        git_sync.Repo,
        "clone_from",
        lambda _url, to_path, **kw: real_clone_from(src_repo.as_uri(), to_path, **kw),
    )
    with SyncSessionLocal() as sync_sess:
        ok_repo = Repository(
            name="clean-config-repo",
            git_url="https://github.com/org/clean-config.git",
            default_branch="main",
            auth_token=encrypt_secret(secret_tok),
        )
        sync_sess.add(ok_repo)
        sync_sess.commit()
        repo_path, _sha = git_sync.sync_repository(
            repo_id=ok_repo.id,
            git_url=ok_repo.git_url,
            default_branch=ok_repo.default_branch,
            auth_token=secret_tok,
            storage_dir=str(clean_db),
        )
    git_cfg = (repo_path / ".git" / "config").read_text(encoding="utf-8")
    assert secret_tok not in git_cfg
    assert b64_hdr not in git_cfg
    assert "extraHeader" not in git_cfg


def test_indexer_blocks_committed_file_and_dir_symlinks(
    clean_db: Path,
    tmp_path: Path,
) -> None:
    outside_dir = tmp_path / "outside_secrets"
    outside_dir.mkdir()
    outside_py = outside_dir / "secret.py"
    outside_py.write_text("def secret_external_fn():\n    return 42\n", encoding="utf-8")
    (outside_dir / "hidden.py").write_text("def hidden_dir_fn():\n    return 99\n", encoding="utf-8")

    sym_repo = tmp_path / "symlink_repo"
    sym_repo.mkdir()
    subprocess.run(["git", "-C", str(sym_repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(sym_repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(sym_repo), "config", "user.email", "t@example.com"], check=True)
    (sym_repo / "ok.py").write_text("def legit_fn():\n    return 1\n", encoding="utf-8")
    (sym_repo / "leak.py").symlink_to(outside_py)
    (sym_repo / "ext_dir").symlink_to(outside_dir, target_is_directory=True)
    subprocess.run(["git", "-C", str(sym_repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(sym_repo), "commit", "-m", "symlinks"], check=True, capture_output=True)

    with SyncSessionLocal() as sync_sess:
        repo = Repository(
            name="symlink-repo",
            git_url=sym_repo.as_uri(),
            default_branch="main",
        )
        sync_sess.add(repo)
        sync_sess.commit()
        run = index_repository(sync_sess, repo.id)
        assert run.status == "succeeded"
        assert run.files_scanned == 1

        nodes = list(
            sync_sess.scalars(select(GraphNode).where(GraphNode.repo_id == repo.id)).all()
        )
        names = {n.name for n in nodes}
        paths = {n.file_path for n in nodes}
        assert "legit_fn" in names
        assert "secret_external_fn" not in names
        assert "hidden_dir_fn" not in names
        assert "leak.py" not in paths
        assert all(not p.startswith("ext_dir") for p in paths)


@pytest.mark.asyncio
async def test_webhooks_require_secret_canonical_match_hmac_and_size_limit(
    admin_client: AsyncClient,
    anon_client: AsyncClient,
    async_session: AsyncSession,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(webhooks_api.index_repository_task, "delay", MagicMock())

    # 1. Register repo WITHOUT webhook_secret
    no_sec_resp = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "web-portal",
            "git_url": fixture_git_repos["web_portal"].as_uri(),
            "default_branch": "main",
        },
    )
    assert no_sec_resp.status_code == 201
    no_sec_id = no_sec_resp.json()["id"]

    # Register repo WITH webhook_secret
    sec_resp = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "webhook_secret": "whsec_phase1_secret",
        },
    )
    assert sec_resp.status_code == 201
    sec_id = sec_resp.json()["id"]

    # Helper to sign GitHub payloads
    def _gh_sig(body: bytes, secret: str) -> str:
        return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

    # Repo without webhook_secret rejects GitHub & GitLab webhooks with 403
    no_sec_gh_body = json.dumps(
        {"repository": {"name": "web-portal", "clone_url": fixture_git_repos["web_portal"].as_uri()}}
    ).encode("utf-8")
    r_no_sec_gh = await anon_client.post(
        "/api/v1/webhooks/github",
        content=no_sec_gh_body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(no_sec_gh_body, "anything"),
        },
    )
    assert r_no_sec_gh.status_code == 403

    no_sec_gl_body = json.dumps(
        {"project": {"name": "web-portal", "git_http_url": fixture_git_repos["web_portal"].as_uri()}}
    ).encode("utf-8")
    r_no_sec_gl = await anon_client.post(
        "/api/v1/webhooks/gitlab",
        content=no_sec_gl_body,
        headers={
            "X-Gitlab-Event": "Push Hook",
            "X-Gitlab-Token": "anything",
        },
    )
    assert r_no_sec_gl.status_code == 403

    runs_for_no_sec = await async_session.scalar(
        select(func.count(IndexRun.id)).where(
            IndexRun.repo_id == no_sec_id,
            IndexRun.trigger == "webhook",
        )
    )
    assert int(runs_for_no_sec or 0) == 0

    # Missing X-GitHub-Event -> 400; missing X-Hub-Signature-256 -> 401
    sec_gh_body = json.dumps(
        {
            "repository": {
                "name": "billing-api",
                "clone_url": fixture_git_repos["billing_api"].as_uri(),
            }
        }
    ).encode("utf-8")
    assert (
        await anon_client.post(
            "/api/v1/webhooks/github",
            content=sec_gh_body,
            headers={"X-Hub-Signature-256": _gh_sig(sec_gh_body, "whsec_phase1_secret")},
        )
    ).status_code == 400
    assert (
        await anon_client.post(
            "/api/v1/webhooks/github",
            content=sec_gh_body,
            headers={"X-GitHub-Event": "push"},
        )
    ).status_code == 401

    # ping event requires valid HMAC signature
    bad_ping = await anon_client.post(
        "/api/v1/webhooks/github",
        content=sec_gh_body,
        headers={"X-GitHub-Event": "ping", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert bad_ping.status_code == 401

    good_ping = await anon_client.post(
        "/api/v1/webhooks/github",
        content=sec_gh_body,
        headers={
            "X-GitHub-Event": "ping",
            "X-Hub-Signature-256": _gh_sig(sec_gh_body, "whsec_phase1_secret"),
        },
    )
    assert good_ping.status_code == 202
    assert good_ping.json() == {"status": "pong", "repo_id": sec_id}

    # Cross-org short-name collision must NOT match billing-api
    spoof_body = json.dumps(
        {
            "repository": {
                "name": "billing-api",
                "clone_url": "https://github.com/attacker/billing-api.git",
            }
        }
    ).encode("utf-8")
    spoof_resp = await anon_client.post(
        "/api/v1/webhooks/github",
        content=spoof_body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(spoof_body, "whsec_phase1_secret"),
        },
    )
    assert spoof_resp.status_code == 202
    assert spoof_resp.json() == {"status": "ignored", "reason": "repository_not_registered"}

    # Oversized payload rejected with 413
    monkeypatch.setenv("WEBHOOK_MAX_PAYLOAD_BYTES", "512")
    get_settings.cache_clear()
    huge_body = json.dumps({"pad": "x" * 1024}).encode("utf-8")
    huge_resp = await anon_client.post(
        "/api/v1/webhooks/github",
        content=huge_body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(huge_body, "whsec_phase1_secret"),
        },
    )
    assert huge_resp.status_code == 413


