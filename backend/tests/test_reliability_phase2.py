from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import urlencode
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import webhooks as webhooks_api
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
