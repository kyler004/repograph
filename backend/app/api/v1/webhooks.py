from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.database import get_async_session
from app.core.git_url import canonicalize_git_url
from app.core.rate_limit import rate_limit_by_ip
from app.indexer.tasks import index_repository_task  # noqa: F401
from app.models.repository import Repository
from app.services.repo_service import enqueue_index_run

router = APIRouter()

_ZERO_SHA = "0" * 40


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


def _parse_webhook_payload(raw_body: bytes, content_type: str | None) -> dict[str, Any]:
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    if media_type == "application/x-www-form-urlencoded":
        form = parse_qs(raw_body.decode("utf-8"), keep_blank_values=False)
        payload_values = form.get("payload")
        if not payload_values:
            raise ValueError("Missing form payload field")
        payload = json.loads(payload_values[0])
    else:
        payload = json.loads(raw_body.decode("utf-8"))

    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object")
    return payload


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


@router.post(
    "/github",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_by_ip("webhook", "WEBHOOK_RATE_LIMIT_PER_MINUTE"))],
)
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
        payload = _parse_webhook_payload(raw_body, request.headers.get("content-type"))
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

    if event == "push":
        if payload.get("deleted") is True or payload.get("after") == _ZERO_SHA:
            return {"status": "ignored", "reason": "branch_deleted"}
        ref = payload.get("ref")
        if (
            isinstance(ref, str)
            and ref.strip()
            and ref.strip() != f"refs/heads/{repo.default_branch}"
        ):
            return {
                "status": "ignored",
                "reason": "non_default_branch",
                "ref": ref.strip(),
            }

    if event == "pull_request":
        pr_obj = (
            payload.get("pull_request")
            if isinstance(payload.get("pull_request"), dict)
            else {}
        )
        base_obj = pr_obj.get("base") if isinstance(pr_obj.get("base"), dict) else {}
        base_ref = base_obj.get("ref")
        if not (
            payload.get("action") == "closed"
            and pr_obj.get("merged") is True
            and base_ref == repo.default_branch
        ):
            return {
                "status": "ignored",
                "reason": "pull_request_not_merged_to_default_branch",
            }

    run = await enqueue_index_run(
        session,
        repo,
        trigger="webhook",
        force_full=False,
        mark_indexing=True,
        refresh_after_dispatch=False,
        dispatch_fn=index_repository_task.delay,
    )
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}


@router.post(
    "/gitlab",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_by_ip("webhook", "WEBHOOK_RATE_LIMIT_PER_MINUTE"))],
)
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
        payload = _parse_webhook_payload(raw_body, request.headers.get("content-type"))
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

    if event == "Push Hook":
        if payload.get("after") == _ZERO_SHA:
            return {"status": "ignored", "reason": "branch_deleted"}
        ref = payload.get("ref")
        if (
            isinstance(ref, str)
            and ref.strip()
            and ref.strip() != f"refs/heads/{repo.default_branch}"
        ):
            return {
                "status": "ignored",
                "reason": "non_default_branch",
                "ref": ref.strip(),
            }

    if event == "Merge Request Hook":
        attrs = (
            payload.get("object_attributes")
            if isinstance(payload.get("object_attributes"), dict)
            else {}
        )
        is_merged = attrs.get("action") == "merge" or attrs.get("state") == "merged"
        target_branch = attrs.get("target_branch")
        if not (is_merged and target_branch == repo.default_branch):
            return {
                "status": "ignored",
                "reason": "merge_request_not_merged_to_default_branch",
            }

    run = await enqueue_index_run(
        session,
        repo,
        trigger="webhook",
        force_full=False,
        mark_indexing=True,
        refresh_after_dispatch=False,
        dispatch_fn=index_repository_task.delay,
    )
    return {"status": "queued", "repo_id": str(repo.id), "run_id": str(run.id)}
