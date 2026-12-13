#!/usr/bin/env python3
"""Seed the running Docker Compose stack with billing-api and web-portal Git fixtures."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT_DIR / "backend" / "tests" / "fixtures"
API_BASE = os.environ.get("REPOGRAPH_API_BASE", "http://localhost:8000/api/v1")
DEFAULT_ADMIN_EMAIL = os.environ.get("REPOGRAPH_ADMIN_EMAIL", "admin@repograph.local")
DEFAULT_ADMIN_PASSWORD = os.environ.get("REPOGRAPH_ADMIN_PASSWORD", "RepoGraphAdmin123!")
API_KEY = os.environ.get("REPOGRAPH_API_KEY", "").strip()


def api_request(
    method: str,
    path: str,
    payload: dict | None = None,
    auth_header: str | None = None,
) -> tuple[int, dict | list | None]:
    url = f"{API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if auth_header:
        headers["Authorization"] = auth_header
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, {"detail": body}


def obtain_auth_header() -> str | None:
    if API_KEY:
        return f"Bearer {API_KEY}"

    code, status_data = api_request("GET", "/auth/status")
    if code != 200 or not isinstance(status_data, dict):
        print(f"Auth status unreachable at {API_BASE}/auth/status (status={code})", file=sys.stderr)
        return None

    if status_data.get("setup_required"):
        code, auth_resp = api_request(
            "POST",
            "/auth/setup",
            {
                "email": DEFAULT_ADMIN_EMAIL,
                "display_name": "RepoGraph Admin",
                "password": DEFAULT_ADMIN_PASSWORD,
            },
        )
        if code not in (200, 201) or not isinstance(auth_resp, dict):
            print(f"[seed] Failed admin setup: {code} {auth_resp}", file=sys.stderr)
            return None
        print(f"[seed] Created initial admin account: {DEFAULT_ADMIN_EMAIL} / {DEFAULT_ADMIN_PASSWORD}")
        return f"Bearer {auth_resp['access_token']}"

    code, auth_resp = api_request(
        "POST",
        "/auth/login",
        {"email": DEFAULT_ADMIN_EMAIL, "password": DEFAULT_ADMIN_PASSWORD},
    )
    if code != 200 or not isinstance(auth_resp, dict):
        print(
            f"[seed] Failed login as {DEFAULT_ADMIN_EMAIL} (status={code}). "
            "Set REPOGRAPH_ADMIN_EMAIL / REPOGRAPH_ADMIN_PASSWORD or REPOGRAPH_API_KEY.",
            file=sys.stderr,
        )
        return None
    return f"Bearer {auth_resp['access_token']}"


def prepare_seed_git_repo(repo_name: str, fixture_subdir: str) -> str:
    local_fixture = FIXTURES_DIR / fixture_subdir
    container_seed_dir = f"/var/data/repograph/repos/_seed/{repo_name}"

    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(ROOT_DIR / "docker-compose.yml"),
            "exec",
            "-T",
            "worker",
            "sh",
            "-c",
            f"rm -rf {container_seed_dir} && mkdir -p {container_seed_dir}",
        ],
        check=True,
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(ROOT_DIR / "docker-compose.yml"),
            "cp",
            f"{local_fixture}/.",
            f"worker:{container_seed_dir}",
        ],
        check=True,
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(ROOT_DIR / "docker-compose.yml"),
            "exec",
            "-T",
            "worker",
            "sh",
            "-c",
            (
                f"git -C {container_seed_dir} init -b main && "
                f"git -C {container_seed_dir} config user.name 'RepoGraph Seed' && "
                f"git -C {container_seed_dir} config user.email 'seed@repograph.local' && "
                f"git -C {container_seed_dir} add . && "
                f"git -C {container_seed_dir} commit -m 'Seed {repo_name} fixture'"
            ),
        ],
        check=True,
    )
    return f"file://{container_seed_dir}"


def main() -> int:
    auth_header = obtain_auth_header()
    if not auth_header:
        return 1

    status, existing = api_request("GET", "/repos", auth_header=auth_header)
    if status != 200 or not isinstance(existing, list):
        print(f"API not reachable at {API_BASE}/repos (status={status})", file=sys.stderr)
        return 1

    existing_names = {r["name"]: r for r in existing}
    targets = [
        ("billing-api", "billing_api"),
        ("web-portal", "web_portal"),
    ]

    for repo_name, fixture_subdir in targets:
        if repo_name in existing_names:
            print(f"[seed] {repo_name} already registered (status={existing_names[repo_name]['status']})")
            continue
        git_url = prepare_seed_git_repo(repo_name, fixture_subdir)
        code, resp = api_request(
            "POST",
            "/repos",
            {"name": repo_name, "git_url": git_url, "default_branch": "main"},
            auth_header=auth_header,
        )
        if code not in (200, 201):
            print(f"[seed] Failed to register {repo_name}: {code} {resp}", file=sys.stderr)
            return 1
        print(f"[seed] Registered {repo_name}: {git_url}")

    deadline = time.time() + 90
    while time.time() < deadline:
        _, repos = api_request("GET", "/repos", auth_header=auth_header)
        if isinstance(repos, list):
            by_name = {r["name"]: r for r in repos}
            ready = [by_name.get(name, {}).get("status") for name, _ in targets]
            if all(s == "ready" for s in ready):
                for name, _ in targets:
                    r = by_name[name]
                    print(
                        f"[seed] READY: {name} | nodes={r['node_count']} edges={r['edge_count']} endpoints={r['endpoint_count']}"
                    )
                _, bridges = api_request("GET", "/diagnostics/bridges", auth_header=auth_header)
                bridge_count = len((bridges or {}).get("bridges", [])) if isinstance(bridges, dict) else 0
                print(f"[seed] Cross-repo CALLS_API bridges: {bridge_count}")
                return 0
            if any(s == "failed" for s in ready):
                print(f"[seed] Indexing failed: {repos}", file=sys.stderr)
                return 1
        time.sleep(1.5)

    print("[seed] Timed out waiting for indexing completion", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
