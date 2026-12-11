from __future__ import annotations

import base64
import logging
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

from git import GitCommandError, Repo

from app.core.config import get_settings
from app.core.crypto import redact_secret_text
from app.core.git_url import validate_git_url_network, validate_git_url_syntax

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx"}
ALLOWED_GIT_FILE_MODES = {"100644", "100755"}
IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


def _normalize_git_source(git_url: str) -> str:
    return validate_git_url_syntax(git_url)


def _validate_branch_name(branch: str) -> str:
    cleaned = branch.strip()
    if not cleaned:
        raise ValueError("Invalid git branch name.")
    if cleaned.startswith("-") or cleaned.endswith(("/", ".")):
        raise ValueError("Invalid git branch name.")
    if ".." in cleaned or "@{" in cleaned or "\\" in cleaned:
        raise ValueError("Invalid git branch name.")
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in cleaned):
        raise ValueError("Invalid git branch name.")
    return cleaned


def _build_git_env(git_url: str, auth_token: str | None) -> dict[str, str]:
    env: dict[str, str] = {"GIT_TERMINAL_PROMPT": "0"}
    parsed = urlparse(git_url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return env

    env["GIT_HTTP_LOW_SPEED_LIMIT"] = "1000"
    env["GIT_HTTP_LOW_SPEED_TIME"] = "30"

    token = auth_token.strip() if auth_token else ""
    if not token or not parsed.netloc:
        return env

    hostname = (parsed.hostname or "").lower()
    if ":" in token:
        cred = token
    elif "gitlab" in hostname:
        cred = f"oauth2:{token}"
    else:
        cred = f"x-access-token:{token}"

    b64 = base64.b64encode(cred.encode("utf-8")).decode("ascii")
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = f"http.{scheme}://{parsed.netloc}/.extraHeader"
    env["GIT_CONFIG_VALUE_0"] = f"Authorization: Basic {b64}"
    return env


def sync_repository(
    repo_id: UUID,
    git_url: str,
    default_branch: str,
    auth_token: str | None,
    storage_dir: str,
) -> tuple[Path, str]:
    branch = _validate_branch_name(default_branch)
    validate_git_url_network(git_url)
    clean_source = _normalize_git_source(git_url)
    git_env = _build_git_env(clean_source, auth_token)
    timeout = get_settings().GIT_COMMAND_TIMEOUT_SECONDS

    base_dir = Path(storage_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    repo_path = base_dir / str(repo_id)

    try:
        if not (repo_path / ".git").exists():
            if repo_path.exists():
                # Ensure clean directory if partial clone left behind
                shutil.rmtree(repo_path)
            logger.info("Cloning repository %s (branch=%s) into %s", clean_source, branch, repo_path)
            repo = Repo.clone_from(
                clean_source,
                str(repo_path),
                env=git_env,
                branch=branch,
                depth=1,
                single_branch=True,
            )
            clear_keys = {k: None for k in git_env if k.startswith("GIT_CONFIG_")}
            if clear_keys:
                repo.git.update_environment(**clear_keys)
        else:
            repo = Repo(str(repo_path))
            origin = repo.remotes.origin
            origin.set_url(clean_source)
            refspec = f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
            with repo.git.custom_environment(**git_env):
                origin.fetch(
                    refspec=refspec,
                    depth=1,
                    prune=True,
                    kill_after_timeout=timeout,
                )

        target_ref = f"origin/{branch}"
        available_refs = {ref.name for ref in repo.references}

        if target_ref in available_refs:
            repo.git.checkout("-f", "-B", branch, target_ref, kill_after_timeout=timeout)
        elif branch in available_refs:
            repo.git.checkout("-f", branch, kill_after_timeout=timeout)
        else:
            raise RuntimeError(f"Default branch '{branch}' not found in repository")

        commit_sha = repo.head.commit.hexsha
        return repo_path, commit_sha
    except GitCommandError as exc:
        raise RuntimeError(redact_secret_text(str(exc), [auth_token])) from None


def _is_ignored(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    return any(part in IGNORED_DIRS for part in parts[:-1])


def discover_files_with_hashes(repo_path: Path) -> dict[str, str]:
    timeout = get_settings().GIT_COMMAND_TIMEOUT_SECONDS
    result = subprocess.run(
        ["git", "-C", str(repo_path), "ls-files", "-s", "-z"],
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    repo_root = repo_path.resolve()
    files: dict[str, str] = {}
    for entry in result.stdout.split("\0"):
        if not entry:
            continue
        # Format: "<mode> <sha> <stage>\t<path>"
        meta, _, rel_path = entry.partition("\t")
        parts = meta.split()
        if len(parts) < 2 or not rel_path:
            continue
        mode, blob_sha = parts[0], parts[1]
        if mode not in ALLOWED_GIT_FILE_MODES:
            continue
        p = Path(rel_path)
        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        if _is_ignored(rel_path):
            continue
        candidate = repo_path / rel_path
        if candidate.is_symlink() or not candidate.is_file():
            continue
        try:
            if not candidate.resolve().is_relative_to(repo_root):
                continue
        except OSError:
            continue
        files[rel_path] = blob_sha
    return files
