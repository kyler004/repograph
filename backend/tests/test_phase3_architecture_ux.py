from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SyncSessionLocal
from app.core.git_url import build_remote_file_url, validate_branch_name
from app.indexer.git_sync import GitWorkspaceManager
from app.indexer.pipeline import _load_repo_snapshot, _prepare_index_run, _repo_advisory_lock
from app.models.graph import GraphNode
from app.models.repository import Repository


def test_validate_branch_name_rules() -> None:
    assert validate_branch_name(" main ") == "main"
    assert validate_branch_name("feature/phase-3_ux") == "feature/phase-3_ux"

    for invalid in ["", "   ", "-flag", "/leading", "trailing/", "dot.", "ref.lock", "a..b", "a//b", "bad~1", "bad ref"]:
        with pytest.raises(ValueError):
            validate_branch_name(invalid)


def test_build_remote_file_url_providers_and_safety() -> None:
    assert (
        build_remote_file_url(
            "https://github.com/acme/orders.git",
            "deadbeef1234",
            "src/routes.py",
            start_line=10,
            end_line=25,
        )
        == "https://github.com/acme/orders/blob/deadbeef1234/src/routes.py#L10-L25"
    )
    assert (
        build_remote_file_url(
            "git@github.com:acme/orders.git",
            "main",
            "/src/app.py",
            start_line=42,
            end_line=42,
        )
        == "https://github.com/acme/orders/blob/main/src/app.py#L42"
    )
    # Must strip embedded credentials from git_url
    sanitized = build_remote_file_url(
        "https://x-access-token:ghp_secret@github.com/acme/orders.git",
        "main",
        "app.py",
        start_line=5,
    )
    assert sanitized == "https://github.com/acme/orders/blob/main/app.py#L5"
    assert "ghp_secret" not in sanitized

    assert (
        build_remote_file_url(
            "https://gitlab.internal.example/team/billing.git",
            "main",
            "billing/views.py",
            start_line=5,
            end_line=12,
        )
        == "https://gitlab.internal.example/team/billing/-/blob/main/billing/views.py#L5-12"
    )
    assert (
        build_remote_file_url(
            "https://bitbucket.org/team/billing.git",
            "main",
            "billing/views.py",
            start_line=5,
            end_line=12,
        )
        == "https://bitbucket.org/team/billing/src/main/billing/views.py#lines-5:12"
    )

    assert build_remote_file_url("/tmp/local-repo", "main", "app.py", 1, 5) is None
    assert build_remote_file_url("file:///tmp/local-repo", "main", "app.py", 1, 5) is None
    assert build_remote_file_url("https://github.com/acme/orders.git", None, "app.py", 1, 5) is None
    assert build_remote_file_url("https://github.com/acme/orders.git", "main", "../../etc/passwd", 1, 5) is None


def test_git_workspace_manager_read_snippet_and_delete(tmp_path: Path) -> None:
    repo_id = uuid4()
    manager = GitWorkspaceManager(storage_dir=str(tmp_path))
    repo_root = manager.repo_dir(repo_id)
    repo_root.mkdir(parents=True)
    src_file = repo_root / "mod.py"
    src_file.write_text("line1\nline2\nline3\n", encoding="utf-8")

    outside = tmp_path / "secret.txt"
    outside.write_text("TOP_SECRET", encoding="utf-8")
    escape_link = repo_root / "escape.txt"
    escape_link.symlink_to(outside)

    code, c_start, c_end, total = manager.read_source_snippet(repo_id, "mod.py", 2, 2)
    assert code == "line1\nline2\nline3"
    assert (c_start, c_end, total) == (1, 3, 3)

    # Path traversal and symlinks must be rejected
    assert manager.read_source_snippet(repo_id, "../secret.txt", 1, 1)[0] is None
    assert manager.read_source_snippet(repo_id, "escape.txt", 1, 1)[0] is None

    manager.delete_workspace(repo_id)
    assert not repo_root.exists()
    # Idempotent delete
    manager.delete_workspace(repo_id)


@pytest.mark.asyncio
async def test_pipeline_snapshot_closes_transaction_before_sync(
    clean_db: Path,
    fixture_git_repos: dict[str, Path],
) -> None:
    repo = Repository(
        name="lock-test-repo",
        git_url=str(fixture_git_repos["billing_api"]),
        canonical_git_url=str(fixture_git_repos["billing_api"]),
        default_branch="main",
        status="pending",
    )
    with SyncSessionLocal() as session:
        session.add(repo)
        session.commit()
        repo_id = repo.id

        _, run = _prepare_index_run(session, repo_id, None)
        with _repo_advisory_lock(repo_id):
            snapshot = _load_repo_snapshot(session, repo_id, run.id)
            assert snapshot.repo_id == repo_id
            assert not session.in_transaction()


@pytest.mark.asyncio
async def test_symbol_source_includes_remote_source_url(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
) -> None:
    resp = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert resp.status_code == 201, resp.text
    repo_id = resp.json()["id"]

    node = (
        await async_session.scalars(
            select(GraphNode).where(
                GraphNode.repo_id == repo_id,
                GraphNode.node_type.in_(["function", "endpoint"]),
            )
        )
    ).first()
    assert node is not None

    # Local filesystem git_url produces source_url=None
    local_source_resp = await admin_client.get(f"/api/v1/symbols/{node.id}/source")
    assert local_source_resp.status_code == 200
    assert local_source_resp.json()["source_url"] is None

    # Remote GitHub URL produces exact blob permalink pinned to last_indexed_commit
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None and repo_row.last_indexed_commit
    repo_row.git_url = "https://github.com/acme/orders-service.git"
    await async_session.commit()

    remote_source_resp = await admin_client.get(f"/api/v1/symbols/{node.id}/source")
    assert remote_source_resp.status_code == 200
    payload = remote_source_resp.json()
    expected_prefix = (
        f"https://github.com/acme/orders-service/blob/{repo_row.last_indexed_commit}/"
    )
    assert payload["source_url"].startswith(expected_prefix)
    assert f"#L{node.start_line}" in payload["source_url"]


@pytest.mark.asyncio
async def test_list_repositories_uses_single_query_and_exposes_credential_booleans(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
) -> None:
    from sqlalchemy import event

    from app.core.database import async_engine
    from app.services.repo_service import list_repositories_with_counts

    r1 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "auth_token": "ghp_test_token_123",
            "webhook_secret": "wh_secret_123",
        },
    )
    assert r1.status_code == 201, r1.text
    b_data = r1.json()
    assert b_data["has_auth_token"] is True
    assert b_data["has_webhook_secret"] is True
    assert "auth_token" not in b_data
    assert "webhook_secret" not in b_data

    r2 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "web-portal",
            "git_url": fixture_git_repos["web_portal"].as_uri(),
            "default_branch": "main",
        },
    )
    assert r2.status_code == 201, r2.text
    w_data = r2.json()
    assert w_data["has_auth_token"] is False
    assert w_data["has_webhook_secret"] is False

    list_resp = await admin_client.get("/api/v1/repos")
    assert list_resp.status_code == 200
    items = {item["name"]: item for item in list_resp.json()}
    assert items["billing-api"]["has_auth_token"] is True
    assert items["billing-api"]["has_webhook_secret"] is True
    assert items["billing-api"]["node_count"] > 0
    assert items["billing-api"]["edge_count"] > 0
    assert items["billing-api"]["endpoint_count"] >= 5
    assert items["web-portal"]["has_auth_token"] is False
    assert items["web-portal"]["has_webhook_secret"] is False

    executed_queries: list[str] = []

    def _capture_sql(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        executed_queries.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", _capture_sql)
    try:
        repos_out = await list_repositories_with_counts(async_session)
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", _capture_sql)

    assert len(repos_out) == 2
    assert len(executed_queries) == 1


@pytest.mark.asyncio
async def test_register_repository_rejects_invalid_branch_name(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> None:
    for bad_branch in ["-evil", "bad..ref", "dir//branch"]:
        resp = await admin_client.post(
            "/api/v1/repos",
            json={
                "name": "invalid-branch-repo",
                "git_url": fixture_git_repos["billing_api"].as_uri(),
                "default_branch": bad_branch,
            },
        )
        assert resp.status_code == 422, f"Expected 422 for {bad_branch}, got {resp.status_code}"


@pytest.mark.asyncio
async def test_patch_repository_rbac_credential_rotation_clearing_and_webhook_effect(
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    anon_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
) -> None:
    import hashlib
    import hmac
    import json

    reg_resp = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    repo_id = reg_resp.json()["id"]
    assert reg_resp.json()["has_auth_token"] is False
    assert reg_resp.json()["has_webhook_secret"] is False

    # RBAC and 404 checks
    assert (
        await anon_client.patch(f"/api/v1/repos/{repo_id}", json={"name": "anon-fail"})
    ).status_code == 401
    assert (
        await viewer_client.patch(f"/api/v1/repos/{repo_id}", json={"name": "viewer-fail"})
    ).status_code == 403
    assert (
        await admin_client.patch(f"/api/v1/repos/{uuid4()}", json={"name": "missing"})
    ).status_code == 404

    # Mutually exclusive flags rejected with 422
    conflict_flag = await admin_client.patch(
        f"/api/v1/repos/{repo_id}",
        json={"auth_token": "tok", "clear_auth_token": True},
    )
    assert conflict_flag.status_code == 422

    # Rotate secrets -> encrypted at rest + exposed via has_* booleans + active webhook HMAC
    rot_resp = await admin_client.patch(
        f"/api/v1/repos/{repo_id}",
        json={
            "auth_token": "ghp_rotated_token_999",
            "webhook_secret": "wh_rotated_secret_999",
        },
    )
    assert rot_resp.status_code == 200, rot_resp.text
    rot_data = rot_resp.json()
    assert rot_data["has_auth_token"] is True
    assert rot_data["has_webhook_secret"] is True
    assert "auth_token" not in rot_data
    assert "webhook_secret" not in rot_data

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None
    assert repo_row.auth_token is not None and repo_row.auth_token.startswith("enc:v1:")
    assert repo_row.webhook_secret is not None and repo_row.webhook_secret.startswith("enc:v1:")

    wh_body = json.dumps(
        {
            "ref": "refs/heads/main",
            "repository": {"clone_url": fixture_git_repos["billing_api"].as_uri()},
        }
    ).encode("utf-8")
    good_sig = "sha256=" + hmac.new(b"wh_rotated_secret_999", wh_body, hashlib.sha256).hexdigest()
    bad_sig = "sha256=" + hmac.new(b"old_wrong_secret", wh_body, hashlib.sha256).hexdigest()

    assert (
        await anon_client.post(
            "/api/v1/webhooks/github",
            content=wh_body,
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": bad_sig},
        )
    ).status_code == 401
    assert (
        await anon_client.post(
            "/api/v1/webhooks/github",
            content=wh_body,
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": good_sig},
        )
    ).status_code == 202

    # Clear credentials -> DB columns None, booleans False, webhooks disabled (403)
    clear_resp = await admin_client.patch(
        f"/api/v1/repos/{repo_id}",
        json={"clear_auth_token": True, "clear_webhook_secret": True},
    )
    assert clear_resp.status_code == 200, clear_resp.text
    clear_data = clear_resp.json()
    assert clear_data["has_auth_token"] is False
    assert clear_data["has_webhook_secret"] is False

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None
    assert repo_row.auth_token is None
    assert repo_row.webhook_secret is None

    assert (
        await anon_client.post(
            "/api/v1/webhooks/github",
            content=wh_body,
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": good_sig},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_patch_repository_rename_ssrf_conflict_and_source_change_reindex(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> None:
    import subprocess

    r1 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert r1.status_code == 201, r1.text
    repo_id = r1.json()["id"]
    first_commit = r1.json()["last_indexed_commit"]
    assert first_commit

    r2 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "web-portal",
            "git_url": fixture_git_repos["web_portal"].as_uri(),
            "default_branch": "main",
        },
    )
    assert r2.status_code == 201, r2.text

    # Rename succeeds
    rename_resp = await admin_client.patch(
        f"/api/v1/repos/{repo_id}",
        json={"name": "billing-core"},
    )
    assert rename_resp.status_code == 200
    assert rename_resp.json()["name"] == "billing-core"

    # Conflicting name or canonical git_url returns 409
    assert (
        await admin_client.patch(
            f"/api/v1/repos/{repo_id}",
            json={"name": "web-portal"},
        )
    ).status_code == 409
    assert (
        await admin_client.patch(
            f"/api/v1/repos/{repo_id}",
            json={"git_url": fixture_git_repos["web_portal"].as_uri()},
        )
    ).status_code == 409

    # SSRF / disallowed URL rejected with 422
    assert (
        await admin_client.patch(
            f"/api/v1/repos/{repo_id}",
            json={"git_url": "http://169.254.169.254/latest/meta-data.git"},
        )
    ).status_code == 422

    # Changing default_branch to a new branch with a new commit + reindex=True re-indexes cleanly
    upstream = fixture_git_repos["billing_api"]
    subprocess.run(["git", "-C", str(upstream), "checkout", "-b", "release/v2"], check=True)
    extra_py = upstream / "v2_health.py"
    extra_py.write_text("def v2_ping() -> str:\n    return 'pong'\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(upstream), "add", "v2_health.py"], check=True)
    subprocess.run(
        ["git", "-C", str(upstream), "commit", "-m", "Add v2_ping on release/v2"],
        check=True,
        capture_output=True,
    )

    branch_patch = await admin_client.patch(
        f"/api/v1/repos/{repo_id}",
        json={"default_branch": "release/v2", "reindex": True},
    )
    assert branch_patch.status_code == 200, branch_patch.text
    updated = branch_patch.json()
    assert updated["default_branch"] == "release/v2"
    assert updated["status"] == "ready"
    assert updated["last_indexed_commit"] is not None
    assert updated["last_indexed_commit"] != first_commit


