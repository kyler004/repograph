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


from app.core.git_url import validate_branch_name


def _normalize_git_source(git_url: str) -> str:
    return validate_git_url_syntax(git_url)


def _validate_branch_name(branch: str) -> str:
    return validate_branch_name(branch)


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


def _is_ignored(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    return any(part in IGNORED_DIRS for part in parts[:-1])


class GitWorkspaceManager:
    """Manages on-disk repository clones, file discovery, source snippet reads, and cleanup."""

    def __init__(self, storage_dir: str | None = None) -> None:
        self.base_dir = Path(storage_dir or get_settings().REPO_STORAGE_DIR)

    def repo_dir(self, repo_id: UUID) -> Path:
        return self.base_dir / str(repo_id)

    def sync(
        self,
        repo_id: UUID,
        git_url: str,
        default_branch: str,
        auth_token: str | None = None,
    ) -> tuple[Path, str]:
        branch = validate_branch_name(default_branch)
        validate_git_url_network(git_url)
        clean_source = _normalize_git_source(git_url)
        git_env = _build_git_env(clean_source, auth_token)
        timeout = get_settings().GIT_COMMAND_TIMEOUT_SECONDS

        self.base_dir.mkdir(parents=True, exist_ok=True)
        repo_path = self.repo_dir(repo_id)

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
                    kill_after_timeout=timeout,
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

    def discover_files(self, repo_path: Path) -> dict[str, str]:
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

    def read_source_snippet(
        self,
        repo_id: UUID,
        file_path: str,
        start_line: int,
        end_line: int,
        max_full_file_lines: int = 600,
        context_padding: int = 40,
    ) -> tuple[str | None, int, int, int]:
        repo_root = self.repo_dir(repo_id).resolve()
        raw_target = repo_root / file_path
        if raw_target.is_symlink():
            return None, start_line, end_line, end_line
        try:
            target_path = raw_target.resolve()
        except OSError:
            return None, start_line, end_line, end_line

        if not target_path.is_relative_to(repo_root) or not target_path.is_file():
            return None, start_line, end_line, end_line

        try:
            all_lines = target_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return None, start_line, end_line, end_line

        total_lines = max(1, len(all_lines))
        if total_lines <= max_full_file_lines:
            context_start = 1
            context_end = total_lines
        else:
            context_start = max(1, start_line - context_padding)
            context_end = min(total_lines, end_line + context_padding)
        snippet_lines = all_lines[context_start - 1 : context_end]
        return "\n".join(snippet_lines), context_start, context_end, total_lines

    def delete_workspace(self, repo_id: UUID) -> None:
        repo_path = self.repo_dir(repo_id)
        if repo_path.exists():
            shutil.rmtree(repo_path, ignore_errors=True)


def sync_repository(
    repo_id: UUID,
    git_url: str,
    default_branch: str,
    auth_token: str | None,
    storage_dir: str,
) -> tuple[Path, str]:
    manager = GitWorkspaceManager(storage_dir=storage_dir)
    return manager.sync(
        repo_id=repo_id,
        git_url=git_url,
        default_branch=default_branch,
        auth_token=auth_token,
    )


def discover_files_with_hashes(repo_path: Path) -> dict[str, str]:
    return GitWorkspaceManager().discover_files(repo_path)

