from __future__ import annotations

import hashlib
import hmac
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import urlencode
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import webhooks as webhooks_api
from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SyncSessionLocal
from app.indexer import git_sync
from app.indexer import pipeline as pipeline_mod
from app.indexer.contract_linker import stitch_cross_repo_contracts
from app.indexer.pipeline import index_repository
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import IndexRun, Repository


def _gh_sig(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_github_webhook_form_encoded_and_branch_filtering(
    admin_client: AsyncClient,
    anon_client: AsyncClient,
    async_session: AsyncSession,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "whsec_phase2_gh"
    reg = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "webhook_secret": secret,
        },
    )
    assert reg.status_code == 201
    repo_id = UUID(reg.json()["id"])

    delay_mock = MagicMock()
    monkeypatch.setattr(webhooks_api.index_repository_task, "delay", delay_mock)

    repo_url = fixture_git_repos["billing_api"].as_uri()

    # 1. Non-default branch push ignored
    feat_body = json.dumps(
        {
            "ref": "refs/heads/feat/abc",
            "repository": {"clone_url": repo_url},
        }
    ).encode("utf-8")
    r_feat = await anon_client.post(
        "/api/v1/webhooks/github",
        content=feat_body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(feat_body, secret),
        },
    )
    assert r_feat.status_code == 202
    assert r_feat.json() == {
        "status": "ignored",
        "reason": "non_default_branch",
        "ref": "refs/heads/feat/abc",
    }

    # 2. Branch deletion push ignored (both deleted=True and zero-SHA after)
    del_body = json.dumps(
        {
            "ref": "refs/heads/main",
            "deleted": True,
            "after": "0" * 40,
            "repository": {"clone_url": repo_url},
        }
    ).encode("utf-8")
    r_del = await anon_client.post(
        "/api/v1/webhooks/github",
        content=del_body,
        headers={
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(del_body, secret),
        },
    )
    assert r_del.status_code == 202
    assert r_del.json() == {"status": "ignored", "reason": "branch_deleted"}

    # 3. Unmerged/non-default pull_request events ignored
    pr_cases = [
        {"action": "opened", "pull_request": {"merged": False, "base": {"ref": "main"}}},
        {"action": "synchronize", "pull_request": {"merged": False, "base": {"ref": "main"}}},
        {"action": "closed", "pull_request": {"merged": False, "base": {"ref": "main"}}},
        {"action": "closed", "pull_request": {"merged": True, "base": {"ref": "develop"}}},
    ]
    for case in pr_cases:
        pr_body = json.dumps({**case, "repository": {"clone_url": repo_url}}).encode("utf-8")
        r_pr = await anon_client.post(
            "/api/v1/webhooks/github",
            content=pr_body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-Hub-Signature-256": _gh_sig(pr_body, secret),
            },
        )
        assert r_pr.status_code == 202
        assert r_pr.json() == {
            "status": "ignored",
            "reason": "pull_request_not_merged_to_default_branch",
        }

    assert delay_mock.call_count == 0
    wh_runs = await async_session.scalar(
        select(func.count(IndexRun.id)).where(
            IndexRun.repo_id == repo_id,
            IndexRun.trigger == "webhook",
        )
    )
    assert int(wh_runs or 0) == 0

    # 4. application/x-www-form-urlencoded delivery with HMAC over raw form body
    form_payload = {
        "ref": "refs/heads/main",
        "repository": {"clone_url": repo_url},
    }
    form_body = urlencode({"payload": json.dumps(form_payload)}).encode("utf-8")

    bad_form = await anon_client.post(
        "/api/v1/webhooks/github",
        content=form_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": "sha256=bad",
        },
    )
    assert bad_form.status_code == 401

    good_form = await anon_client.post(
        "/api/v1/webhooks/github",
        content=form_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": _gh_sig(form_body, secret),
        },
    )
    assert good_form.status_code == 202
    assert good_form.json()["status"] == "queued"
    assert delay_mock.call_count == 1

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None
    assert repo_row.status == "indexing"

    # Reset status to ready and verify merged PR into main triggers indexing
    repo_row.status = "ready"
    await async_session.commit()

    merged_pr_body = json.dumps(
        {
            "action": "closed",
            "pull_request": {"merged": True, "base": {"ref": "main"}},
            "repository": {"clone_url": repo_url},
        }
    ).encode("utf-8")
    r_merged = await anon_client.post(
        "/api/v1/webhooks/github",
        content=merged_pr_body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _gh_sig(merged_pr_body, secret),
        },
    )
    assert r_merged.status_code == 202
    assert r_merged.json()["status"] == "queued"
    assert delay_mock.call_count == 2

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None
    assert repo_row.status == "indexing"


@pytest.mark.asyncio
async def test_gitlab_webhook_branch_and_mr_filtering(
    admin_client: AsyncClient,
    anon_client: AsyncClient,
    async_session: AsyncSession,
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "gl_wh_secret_123"
    reg = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "web-portal",
            "git_url": fixture_git_repos["web_portal"].as_uri(),
            "default_branch": "main",
            "webhook_secret": secret,
        },
    )
    assert reg.status_code == 201
    repo_id = UUID(reg.json()["id"])

    delay_mock = MagicMock()
    monkeypatch.setattr(webhooks_api.index_repository_task, "delay", delay_mock)
    repo_url = fixture_git_repos["web_portal"].as_uri()

    # Non-default branch Push Hook ignored
    r_branch = await anon_client.post(
        "/api/v1/webhooks/gitlab",
        json={"ref": "refs/heads/feature/x", "project": {"git_http_url": repo_url}},
        headers={"X-Gitlab-Event": "Push Hook", "X-Gitlab-Token": secret},
    )
    assert r_branch.status_code == 202
    assert r_branch.json()["reason"] == "non_default_branch"

    # Unmerged Merge Request Hook ignored
    r_mr_open = await anon_client.post(
        "/api/v1/webhooks/gitlab",
        json={
            "object_attributes": {"action": "open", "state": "opened", "target_branch": "main"},
            "project": {"git_http_url": repo_url},
        },
        headers={"X-Gitlab-Event": "Merge Request Hook", "X-Gitlab-Token": secret},
    )
    assert r_mr_open.status_code == 202
    assert r_mr_open.json()["reason"] == "merge_request_not_merged_to_default_branch"
    assert delay_mock.call_count == 0

    # Merged Merge Request Hook targeting main queues & sets status=indexing
    r_mr_merged = await anon_client.post(
        "/api/v1/webhooks/gitlab",
        json={
            "object_attributes": {"action": "merge", "state": "merged", "target_branch": "main"},
            "project": {"git_http_url": repo_url},
        },
        headers={"X-Gitlab-Event": "Merge Request Hook", "X-Gitlab-Token": secret},
    )
    assert r_mr_merged.status_code == 202
    assert r_mr_merged.json()["status"] == "queued"
    assert delay_mock.call_count == 1

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None
    assert repo_row.status == "indexing"


def test_shallow_single_branch_clone_and_missing_branch_failure(
    clean_db: Path,
    tmp_path: Path,
) -> None:
    remote_dir = tmp_path / "multi_commit_remote"
    remote_dir.mkdir()
    subprocess.run(["git", "-C", str(remote_dir), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(remote_dir), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(remote_dir), "config", "user.email", "t@example.com"], check=True)

    for idx in (1, 2, 3):
        (remote_dir / "mod.py").write_text(f"def step_{idx}():\n    return {idx}\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(remote_dir), "add", "."], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(remote_dir), "commit", "-m", f"commit {idx}"],
            check=True,
            capture_output=True,
        )

    repo_id = uuid4()
    repo_path, sha_3 = git_sync.sync_repository(
        repo_id=repo_id,
        git_url=remote_dir.as_uri(),
        default_branch="main",
        auth_token=None,
        storage_dir=str(clean_db),
    )

    rev_count = subprocess.check_output(
        ["git", "-C", str(repo_path), "rev-list", "--count", "HEAD"],
        text=True,
    ).strip()
    assert rev_count == "1"

    # Push a 4th commit and verify subsequent fetch updates cleanly while staying shallow
    (remote_dir / "mod.py").write_text("def step_4():\n    return 4\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(remote_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(remote_dir), "commit", "-m", "commit 4"],
        check=True,
        capture_output=True,
    )
    repo_path_2, sha_4 = git_sync.sync_repository(
        repo_id=repo_id,
        git_url=remote_dir.as_uri(),
        default_branch="main",
        auth_token=None,
        storage_dir=str(clean_db),
    )
    assert sha_4 != sha_3
    assert "def step_4()" in (repo_path_2 / "mod.py").read_text(encoding="utf-8")
    rev_count_after = subprocess.check_output(
        ["git", "-C", str(repo_path_2), "rev-list", "--count", "HEAD"],
        text=True,
    ).strip()
    assert rev_count_after == "1"

    # Requesting a non-existent branch fails explicitly on both fresh clone and existing clone
    with pytest.raises(RuntimeError):
        git_sync.sync_repository(
            repo_id=uuid4(),
            git_url=remote_dir.as_uri(),
            default_branch="does-not-exist",
            auth_token=None,
            storage_dir=str(clean_db),
        )
    with pytest.raises(RuntimeError):
        git_sync.sync_repository(
            repo_id=repo_id,
            git_url=remote_dir.as_uri(),
            default_branch="does-not-exist",
            auth_token=None,
            storage_dir=str(clean_db),
        )


def test_branch_validation_non_ascii_files_and_timeouts(
    clean_db: Path,
    tmp_path: Path,
) -> None:
    for bad_branch in ("", "  ", "--evil", "feat..bad", "bad@{1}", "trail/", "trail.", "bad branch"):
        with pytest.raises(ValueError):
            git_sync._validate_branch_name(bad_branch)

    assert git_sync._validate_branch_name("release/v1.0") == "release/v1.0"

    https_env = git_sync._build_git_env("https://github.com/org/repo.git", None)
    assert https_env["GIT_TERMINAL_PROMPT"] == "0"
    assert https_env["GIT_HTTP_LOW_SPEED_LIMIT"] == "1000"
    assert https_env["GIT_HTTP_LOW_SPEED_TIME"] == "30"

    settings = get_settings()
    assert celery_app.conf.task_soft_time_limit == settings.INDEX_TASK_SOFT_TIME_LIMIT_SECONDS
    assert celery_app.conf.task_time_limit == settings.INDEX_TASK_TIME_LIMIT_SECONDS

    # Non-ASCII filename discovery & AST indexing (requires git ls-files -s -z)
    remote_dir = tmp_path / "non_ascii_remote"
    (remote_dir / "src").mkdir(parents=True)
    subprocess.run(["git", "-C", str(remote_dir), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(remote_dir), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(remote_dir), "config", "user.email", "t@example.com"], check=True)
    (remote_dir / "src" / "café_utils.py").write_text(
        "def brew_espresso():\n    return 'ok'\n", encoding="utf-8"
    )
    subprocess.run(["git", "-C", str(remote_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(remote_dir), "commit", "-m", "non-ascii"], check=True, capture_output=True)

    with SyncSessionLocal() as sync_sess:
        repo = Repository(
            name="non-ascii-repo",
            git_url=remote_dir.as_uri(),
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
        assert any(n.name == "brew_espresso" for n in nodes)
        assert any(n.file_path == "src/café_utils.py" for n in nodes)


def test_unchanged_commit_short_circuits_and_force_full_runs(
    fixture_git_repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with SyncSessionLocal() as sync_sess:
        repo = Repository(
            name="billing-api",
            git_url=fixture_git_repos["billing_api"].as_uri(),
            default_branch="main",
        )
        sync_sess.add(repo)
        sync_sess.commit()
        repo_id = repo.id

        run1 = index_repository(sync_sess, repo_id)
        assert run1.status == "succeeded"
        assert run1.edges_created > 0

        resolve_calls = 0
        stitch_calls = 0
        real_resolve = pipeline_mod.resolve_intra_repo_references
        real_stitch = pipeline_mod.stitch_cross_repo_contracts

        def _spy_resolve(*args, **kwargs):
            nonlocal resolve_calls
            resolve_calls += 1
            return real_resolve(*args, **kwargs)

        def _spy_stitch(*args, **kwargs):
            nonlocal stitch_calls
            stitch_calls += 1
            return real_stitch(*args, **kwargs)

        monkeypatch.setattr(pipeline_mod, "resolve_intra_repo_references", _spy_resolve)
        monkeypatch.setattr(pipeline_mod, "stitch_cross_repo_contracts", _spy_stitch)

        # Unchanged commit with force_full=False skips Pass 1/2/3
        run2 = index_repository(sync_sess, repo_id, force_full=False)
        assert run2.status == "succeeded"
        assert run2.files_changed == 0
        assert run2.nodes_upserted == 0
        assert run2.edges_created == run1.edges_created
        assert resolve_calls == 0
        assert stitch_calls == 0

        # force_full=True bypasses short-circuit and runs Pass 2 & Pass 3
        run3 = index_repository(sync_sess, repo_id, force_full=True)
        assert run3.status == "succeeded"
        assert run3.edges_created == run1.edges_created
        assert resolve_calls == 1
        assert stitch_calls == 1


def test_scoped_stitch_cross_repo_contracts_preserves_other_repo_edges(
    fixture_git_repos: dict[str, Path],
    tmp_path: Path,
) -> None:
    helper_dir = tmp_path / "helper_svc"
    helper_dir.mkdir()
    subprocess.run(["git", "-C", str(helper_dir), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(helper_dir), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(helper_dir), "config", "user.email", "t@example.com"], check=True)
    (helper_dir / "helper.py").write_text("def helper_fn():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(helper_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(helper_dir), "commit", "-m", "init"], check=True, capture_output=True)

    with SyncSessionLocal() as sync_sess:
        billing = Repository(
            name="billing-api",
            git_url=fixture_git_repos["billing_api"].as_uri(),
            default_branch="main",
        )
        portal = Repository(
            name="web-portal",
            git_url=fixture_git_repos["web_portal"].as_uri(),
            default_branch="main",
        )
        helper = Repository(
            name="helper-svc",
            git_url=helper_dir.as_uri(),
            default_branch="main",
        )
        sync_sess.add_all([billing, portal, helper])
        sync_sess.commit()

        assert index_repository(sync_sess, billing.id).status == "succeeded"
        assert index_repository(sync_sess, portal.id).status == "succeeded"

        before_ids = {
            row
            for row in sync_sess.scalars(
                select(GraphEdge.id).where(GraphEdge.edge_type == "CALLS_API")
            ).all()
        }
        assert len(before_ids) >= 5

        assert index_repository(sync_sess, helper.id).status == "succeeded"
        stitch_cross_repo_contracts(sync_sess, repo_id=helper.id)
        sync_sess.commit()

        after_ids = {
            row
            for row in sync_sess.scalars(
                select(GraphEdge.id).where(GraphEdge.edge_type == "CALLS_API")
            ).all()
        }
        assert after_ids == before_ids


def test_concurrent_index_repository_serializes_cleanly(
    fixture_git_repos: dict[str, Path],
) -> None:
    with SyncSessionLocal() as sync_sess:
        billing = Repository(
            name="billing-api-concurrent",
            git_url=fixture_git_repos["billing_api"].as_uri(),
            default_branch="main",
        )
        sync_sess.add(billing)
        sync_sess.commit()
        repo_id = billing.id

    def _run_worker() -> tuple[str, int, int]:
        with SyncSessionLocal() as worker_sess:
            run = index_repository(worker_sess, repo_id, force_full=True)
            return run.status, run.nodes_upserted, run.edges_created

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_worker)
        f2 = pool.submit(_run_worker)
        res1 = f1.result(timeout=30)
        res2 = f2.result(timeout=30)

    assert res1[0] == "succeeded"
    assert res2[0] == "succeeded"
    assert res1[1] == res2[1] and res1[1] > 0
    assert res1[2] == res2[2] and res1[2] > 0

    with SyncSessionLocal() as verify_sess:
        node_count = verify_sess.scalar(
            select(func.count(GraphNode.id)).where(GraphNode.repo_id == repo_id)
        )
        assert int(node_count or 0) == res1[1]


