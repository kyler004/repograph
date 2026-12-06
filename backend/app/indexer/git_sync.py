import logging
import subprocess
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from uuid import UUID

from git import GitCommandError, Repo

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx"}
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


def _inject_auth_token(git_url: str, auth_token: str | None) -> str:
    if not auth_token:
        return git_url
    parsed = urlparse(git_url)
    if parsed.scheme not in ("http", "https"):
        return git_url
    if "@" in parsed.netloc:
        return git_url
    netloc = f"x-access-token:{auth_token}@{parsed.netloc}"
    return urlunparse(parsed._replace(netloc=netloc))


def _normalize_git_source(git_url: str) -> str:
    if git_url.startswith("file://"):
        return git_url
    path = Path(git_url)
    if path.exists():
        return str(path.resolve())
    return git_url


def sync_repository(
    repo_id: UUID,
    git_url: str,
    default_branch: str,
    auth_token: str | None,
    storage_dir: str,
) -> tuple[Path, str]:
    base_dir = Path(storage_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    repo_path = base_dir / str(repo_id)

    clean_source = _normalize_git_source(git_url)
    authed_source = _inject_auth_token(clean_source, auth_token)

    if not (repo_path / ".git").exists():
        if repo_path.exists():
            # Ensure clean directory if partial clone left behind
            import shutil

            shutil.rmtree(repo_path)
        logger.info("Cloning repository %s into %s", clean_source, repo_path)
        repo = Repo.clone_from(authed_source, str(repo_path))
        try:
            if authed_source != clean_source:
                repo.remotes.origin.set_url(clean_source)
        except Exception:
            pass
    else:
        repo = Repo(str(repo_path))
        origin = repo.remotes.origin
        try:
            if authed_source != clean_source:
                origin.set_url(authed_source)
            else:
                origin.set_url(clean_source)
            origin.fetch(prune=True)
        finally:
            if authed_source != clean_source:
                origin.set_url(clean_source)

    # Checkout target branch cleanly
    target_ref = f"origin/{default_branch}"
    available_refs = {ref.name for ref in repo.references}

    if target_ref in available_refs:
        repo.git.checkout("-B", default_branch, target_ref)
        repo.git.reset("--hard", target_ref)
    elif default_branch in available_refs:
        repo.git.checkout(default_branch)
    else:
        # Fallback to remote HEAD if requested branch name isn't present
        try:
            repo.git.checkout("HEAD")
        except GitCommandError:
            pass

    commit_sha = repo.head.commit.hexsha
    return repo_path, commit_sha


def _is_ignored(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    return any(part in IGNORED_DIRS for part in parts[:-1])


def discover_files_with_hashes(repo_path: Path) -> dict[str, str]:
    result = subprocess.run(
        ["git", "-C", str(repo_path), "ls-files", "-s"],
        capture_output=True,
        text=True,
        check=True,
    )
    files: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        # Format: "<mode> <sha> <stage>\t<path>"
        meta, _, rel_path = line.partition("\t")
        parts = meta.split()
        if len(parts) < 2 or not rel_path:
            continue
        blob_sha = parts[1]
        p = Path(rel_path)
        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        if _is_ignored(rel_path):
            continue
        if (repo_path / rel_path).is_file():
            files[rel_path] = blob_sha
    return files
