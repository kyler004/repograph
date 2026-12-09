from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_secret
from app.core.database import get_async_session
from app.indexer.tasks import index_repository_task
from app.models.repository import IndexRun, Repository

router = APIRouter()


def _normalize_git_url(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").lower()


async def _find_matching_repo(
    session: AsyncSession,
    candidate_urls: list[str],
    repo_name: str | None = None,
) -> Repository | None:
    repos = list((await session.scalars(select(Repository))).all())
    normalized_cands = {_normalize_git_url(u) for u in candidate_urls if u}
    for repo in repos:
        if _normalize_git_url(repo.git_url) in normalized_cands:
            return repo
    if repo_name:
        for repo in repos:
            if repo.name == repo_name:
                return repo
    return None


@router.post("/github", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default="push"),
    x_hub_signature_256: str | None = Header(default=None),
    session: AsyncSession = Depends(get_async_session),
) -> dict[str, Any]:
    raw_body = await request.body()
    if x_github_event == "ping":
        return {"status": "pong"}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    if x_github_event not in ("push", "pull_request"):
        return {"status": "ignored", "event": x_github_event}

    if x_github_event == "pull_request" and payload.get("action") not in (
        "opened",
        "synchronize",
        "reopened",
    ):
        return {"status": "ignored", "action": payload.get("action")}

    repo_info = payload.get("repository") or {}
    candidates = [
        repo_info.get("clone_url", ""),
        repo_info.get("html_url", ""),
        repo_info.get("ssh_url", ""),
        repo_info.get("git_url", ""),
    ]
    repo = await _find_matching_repo(session, candidates, repo_info.get("name"))
    if repo is None:
        return {"status": "ignored", "reason": "repository_not_registered"}

    secret = decrypt_secret(repo.webhook_secret)
    if secret:
        if not x_hub_signature_256 or not x_hub_signature_256.startswith("sha256="):
            raise HTTPException(status_code=401, detail="Missing webhook signature")
        expected = "sha256=" + hmac.new(
            secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, x_hub_signature_256):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    run = IndexRun(repo_id=repo.id, trigger="webhook", status="queued")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    index_repository_task.delay(str(repo.id), str(run.id), False)
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}


@router.post("/gitlab", status_code=status.HTTP_202_ACCEPTED)
async def gitlab_webhook(
    request: Request,
    x_gitlab_event: str = Header(default="Push Hook"),
    x_gitlab_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_async_session),
) -> dict[str, Any]:
    if x_gitlab_event not in ("Push Hook", "Merge Request Hook"):
        return {"status": "ignored", "event": x_gitlab_event}

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    proj = payload.get("project") or {}
    candidates = [
        proj.get("git_http_url", ""),
        proj.get("git_ssh_url", ""),
        proj.get("http_url", ""),
        proj.get("web_url", ""),
    ]
    repo = await _find_matching_repo(session, candidates, proj.get("name"))
    if repo is None:
        return {"status": "ignored", "reason": "repository_not_registered"}

    secret = decrypt_secret(repo.webhook_secret)
    if secret:
        if not x_gitlab_token or not hmac.compare_digest(secret, x_gitlab_token):
            raise HTTPException(status_code=401, detail="Invalid GitLab webhook token")

    run = IndexRun(repo_id=repo.id, trigger="webhook", status="queued")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    index_repository_task.delay(str(repo.id), str(run.id), False)
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}
