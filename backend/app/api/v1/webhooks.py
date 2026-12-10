from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.database import get_async_session
from app.core.git_url import canonicalize_git_url
from app.indexer.tasks import index_repository_task
from app.models.repository import IndexRun, Repository

router = APIRouter()


async def _read_bounded_body(request: Request, max_bytes: int) -> bytes:
    content_length_hdr = request.headers.get("content-length")
    if content_length_hdr is not None:
        try:
            content_length = int(content_length_hdr)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header",
            ) from exc
        if content_length < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header",
            )
        if content_length > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Webhook payload exceeds maximum allowed size",
            )

    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Webhook payload exceeds maximum allowed size",
            )
    return bytes(buf)


async def _find_matching_repo(
    session: AsyncSession,
    candidate_urls: list[str],
) -> Repository | None:
    canonical_keys = {
        canonicalize_git_url(u)
        for u in candidate_urls
        if isinstance(u, str) and u.strip()
    }
    canonical_keys.discard("")
    if not canonical_keys:
        return None
    return await session.scalar(
        select(Repository).where(Repository.canonical_git_url.in_(canonical_keys))
    )


@router.post("/github", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(
    request: Request,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
    session: AsyncSession = Depends(get_async_session),
) -> dict[str, Any]:
    if not x_github_event or not x_github_event.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-GitHub-Event header",
        )
    if not x_hub_signature_256 or not x_hub_signature_256.startswith("sha256="):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing webhook signature",
        )

    settings = get_settings()
    raw_body = await _read_bounded_body(request, settings.WEBHOOK_MAX_PAYLOAD_BYTES)

    try:
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from exc

    repo_info = payload.get("repository")
    if not isinstance(repo_info, dict):
        repo_info = {}
    candidates = [
        repo_info.get("clone_url", ""),
        repo_info.get("html_url", ""),
        repo_info.get("ssh_url", ""),
        repo_info.get("git_url", ""),
    ]
    repo = await _find_matching_repo(session, candidates)
    if repo is None:
        return {"status": "ignored", "reason": "repository_not_registered"}

    try:
        secret = decrypt_secret(repo.webhook_secret)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stored webhook secret could not be decrypted",
        ) from exc

    if not secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhooks are disabled for this repository (no webhook secret configured)",
        )

    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, x_hub_signature_256):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    event = x_github_event.strip()
    if event == "ping":
        return {"status": "pong", "repo_id": str(repo.id)}

    if event not in ("push", "pull_request"):
        return {"status": "ignored", "event": event}

    if event == "pull_request" and payload.get("action") not in (
        "opened",
        "synchronize",
        "reopened",
    ):
        return {"status": "ignored", "action": payload.get("action")}

    run = IndexRun(repo_id=repo.id, trigger="webhook", status="queued")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    index_repository_task.delay(str(repo.id), str(run.id), False)
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}


@router.post("/gitlab", status_code=status.HTTP_202_ACCEPTED)
async def gitlab_webhook(
    request: Request,
    x_gitlab_event: str | None = Header(default=None),
    x_gitlab_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_async_session),
) -> dict[str, Any]:
    if not x_gitlab_event or not x_gitlab_event.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-Gitlab-Event header",
        )
    if not x_gitlab_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing GitLab webhook token",
        )

    settings = get_settings()
    raw_body = await _read_bounded_body(request, settings.WEBHOOK_MAX_PAYLOAD_BYTES)

    try:
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from exc

    proj = payload.get("project")
    if not isinstance(proj, dict):
        proj = {}
    candidates = [
        proj.get("git_http_url", ""),
        proj.get("git_ssh_url", ""),
        proj.get("http_url", ""),
        proj.get("web_url", ""),
    ]
    repo = await _find_matching_repo(session, candidates)
    if repo is None:
        return {"status": "ignored", "reason": "repository_not_registered"}

    try:
        secret = decrypt_secret(repo.webhook_secret)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stored webhook secret could not be decrypted",
        ) from exc

    if not secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhooks are disabled for this repository (no webhook secret configured)",
        )

    if not hmac.compare_digest(secret.encode("utf-8"), x_gitlab_token.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitLab webhook token",
        )

    event = x_gitlab_event.strip()
    if event not in ("Push Hook", "Merge Request Hook"):
        return {"status": "ignored", "event": event}

    run = IndexRun(repo_id=repo.id, trigger="webhook", status="queued")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    index_repository_task.delay(str(repo.id), str(run.id), False)
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}
