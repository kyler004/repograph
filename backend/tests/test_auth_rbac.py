from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import ENC_PREFIX, decrypt_secret
from app.main import app
from app.models.auth import ApiKey
from app.models.repository import Repository


@pytest.mark.asyncio
async def test_setup_login_refresh_rotation_reuse_and_logout(
    anon_client: AsyncClient,
) -> None:
    # 1. Setup required initially
    st = await anon_client.get("/api/v1/auth/status")
    assert st.status_code == 200
    assert st.json()["setup_required"] is True

    # 2. First admin setup succeeds & sets HttpOnly refresh cookie
    setup_resp = await anon_client.post(
        "/api/v1/auth/setup",
        json={
            "email": "Admin@Example.com",
            "display_name": "Root Admin",
            "password": "StrongPassword123!",
        },
    )
    assert setup_resp.status_code == 201
    setup_data = setup_resp.json()
    assert setup_data["user"]["email"] == "admin@example.com"
    assert setup_data["user"]["role"] == "admin"
    first_refresh_cookie = setup_resp.cookies.get("repograph_refresh_token")
    assert first_refresh_cookie is not None

    # 3. Duplicate setup returns 409 Conflict
    dup_setup = await anon_client.post(
        "/api/v1/auth/setup",
        json={
            "email": "attacker@example.com",
            "display_name": "Attacker",
            "password": "StrongPassword123!",
        },
    )
    assert dup_setup.status_code == 409

    # 4. Status reflects setup completed
    st2 = await anon_client.get("/api/v1/auth/status")
    assert st2.json()["setup_required"] is False

    # 5. Wrong password fails with 401
    bad_login = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # 6. Refresh rotates cookie cleanly
    anon_client.cookies.set("repograph_refresh_token", first_refresh_cookie)
    ref_resp = await anon_client.post("/api/v1/auth/refresh")
    assert ref_resp.status_code == 200
    second_refresh_cookie = ref_resp.cookies.get("repograph_refresh_token")
    assert second_refresh_cookie and second_refresh_cookie != first_refresh_cookie

    # 7. Replay of old (already rotated) refresh token triggers family revocation (401)
    anon_client.cookies.set("repograph_refresh_token", first_refresh_cookie)
    reuse_resp = await anon_client.post("/api/v1/auth/refresh")
    assert reuse_resp.status_code == 401

    # Even the previously valid rotated second token in that family is now revoked!
    anon_client.cookies.set("repograph_refresh_token", second_refresh_cookie)
    revoked_family_resp = await anon_client.post("/api/v1/auth/refresh")
    assert revoked_family_resp.status_code == 401

    # 8. Fresh login + /auth/me + /auth/change-password + /auth/logout
    login_resp = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    access_token = login_resp.json()["access_token"]

    me_resp = await anon_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@example.com"

    # Change password revokes active refresh sessions
    cp_resp = await anon_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {access_token}"},
        json={
            "current_password": "StrongPassword123!",
            "new_password": "NewStrongPassword456!",
        },
    )
    assert cp_resp.status_code == 204
    assert (await anon_client.post("/api/v1/auth/refresh")).status_code == 401

    # Login with new password then logout
    login2 = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "NewStrongPassword456!"},
    )
    assert login2.status_code == 200
    logout_resp = await anon_client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 204
    assert (await anon_client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_rbac_matrix_anonymous_viewer_and_admin(
    anon_client: AsyncClient,
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> None:
    # Anonymous rejected on all protected routes
    for method, path in (
        ("GET", "/api/v1/repos"),
        ("POST", "/api/v1/repos"),
        ("GET", "/api/v1/symbols/search?q=test"),
        ("GET", "/api/v1/graph/overview"),
        ("GET", "/api/v1/diagnostics/orphans"),
        ("GET", "/api/v1/users"),
        ("GET", "/api/v1/api-keys"),
        ("GET", "/api/v1/auth/me"),
    ):
        resp = await anon_client.request(method, path)
        assert resp.status_code == 401, f"Expected 401 for {method} {path}, got {resp.status_code}"

    # Admin creates repo
    create_repo = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert create_repo.status_code == 201
    repo_id = create_repo.json()["id"]

    # Viewer can read repos, symbols, source, graph, diagnostics, AI brief
    assert (await viewer_client.get("/api/v1/repos")).status_code == 200
    assert (await viewer_client.get(f"/api/v1/repos/{repo_id}/runs")).status_code == 200

    search = await viewer_client.get("/api/v1/symbols/search", params={"q": "create_invoice"})
    assert search.status_code == 200
    node_id = next(n["id"] for n in search.json() if n["name"] == "create_invoice")

    assert (await viewer_client.get(f"/api/v1/symbols/{node_id}/source")).status_code == 200
    assert (
        await viewer_client.get("/api/v1/graph/blast-radius", params={"node_id": node_id})
    ).status_code == 200
    assert (await viewer_client.get("/api/v1/graph/overview")).status_code == 200
    assert (await viewer_client.get("/api/v1/diagnostics/orphans")).status_code == 200
    assert (await viewer_client.get("/api/v1/diagnostics/cycles")).status_code == 200
    assert (await viewer_client.get("/api/v1/diagnostics/bridges")).status_code == 200
    assert (
        await viewer_client.post("/api/v1/ai/impact-brief", json={"node_id": node_id})
    ).status_code == 200

    # Viewer gets 403 on all admin mutations & user management
    assert (
        await viewer_client.post(
            "/api/v1/repos",
            json={"name": "nope", "git_url": "https://example.com/nope.git"},
        )
    ).status_code == 403
    assert (await viewer_client.post(f"/api/v1/repos/{repo_id}/reindex")).status_code == 403
    assert (await viewer_client.delete(f"/api/v1/repos/{repo_id}")).status_code == 403
    assert (await viewer_client.get("/api/v1/users")).status_code == 403
    assert (
        await viewer_client.post(
            "/api/v1/users",
            json={
                "email": "u2@example.com",
                "display_name": "U2",
                "password": "Password123!",
                "role": "viewer",
            },
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_api_keys_scoping_downgrade_expiry_and_revocation(
    admin_client: AsyncClient,
    viewer_client: AsyncClient,
    async_session: AsyncSession,
) -> None:
    # Viewer cannot create admin-scoped key
    forbidden_key = await viewer_client.post(
        "/api/v1/api-keys",
        json={"name": "bad-admin-key", "scope_role": "admin"},
    )
    assert forbidden_key.status_code == 403

    # Viewer can create viewer-scoped key
    vkey_resp = await viewer_client.post(
        "/api/v1/api-keys",
        json={"name": "viewer-ci", "scope_role": "viewer", "expires_in_days": 30},
    )
    assert vkey_resp.status_code == 201
    vkey_data = vkey_resp.json()
    vkey_plain = vkey_data["api_key"]
    assert vkey_plain.startswith("rg_")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ci_client:
        # Works via X-API-Key
        ok_read = await ci_client.get("/api/v1/repos", headers={"X-API-Key": vkey_plain})
        assert ok_read.status_code == 200
        # Works via Bearer rg_...
        ok_bearer = await ci_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {vkey_plain}"}
        )
        assert ok_bearer.status_code == 200
        assert ok_bearer.json()["role"] == "viewer"
        # Blocked from admin actions
        assert (
            await ci_client.get("/api/v1/users", headers={"X-API-Key": vkey_plain})
        ).status_code == 403

    # Create second admin, mint admin-scoped API key, verify admin access, then demote user
    u2_resp = await admin_client.post(
        "/api/v1/users",
        json={
            "email": "admin2@repograph.local",
            "display_name": "Admin Two",
            "password": "Admin2Password123!",
            "role": "admin",
        },
    )
    assert u2_resp.status_code == 201
    u2_id = u2_resp.json()["id"]

    async with AsyncClient(transport=transport, base_url="http://test") as a2_client:
        l2 = await a2_client.post(
            "/api/v1/auth/login",
            json={"email": "admin2@repograph.local", "password": "Admin2Password123!"},
        )
        a2_tok = l2.json()["access_token"]
        ak_resp = await a2_client.post(
            "/api/v1/api-keys",
            headers={"Authorization": f"Bearer {a2_tok}"},
            json={"name": "admin2-ci", "scope_role": "admin"},
        )
        assert ak_resp.status_code == 201
        ak_id = ak_resp.json()["id"]
        ak_plain = ak_resp.json()["api_key"]

        # Admin key can access /users
        assert (
            await a2_client.get("/api/v1/users", headers={"X-API-Key": ak_plain})
        ).status_code == 200

        # Primary admin demotes admin2 -> viewer: key's effective_role downgrades immediately!
        demote_resp = await admin_client.patch(
            f"/api/v1/users/{u2_id}", json={"role": "viewer"}
        )
        assert demote_resp.status_code == 200

        assert (
            await a2_client.get("/api/v1/users", headers={"X-API-Key": ak_plain})
        ).status_code == 403
        me_key = await a2_client.get("/api/v1/auth/me", headers={"X-API-Key": ak_plain})
        assert me_key.status_code == 200
        assert me_key.json()["role"] == "viewer"

        # Revoking the key makes it return 401
        rev_resp = await a2_client.delete(
            f"/api/v1/api-keys/{ak_id}", headers={"Authorization": f"Bearer {a2_tok}"}
        )
        assert rev_resp.status_code == 204
        assert (
            await a2_client.get("/api/v1/repos", headers={"X-API-Key": ak_plain})
        ).status_code == 401

    # Expired key returns 401
    key_row = await async_session.get(ApiKey, UUID(vkey_data["id"]))
    assert key_row is not None
    key_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    await async_session.commit()
    async with AsyncClient(transport=transport, base_url="http://test") as exp_client:
        assert (
            await exp_client.get("/api/v1/repos", headers={"X-API-Key": vkey_plain})
        ).status_code == 401


@pytest.mark.asyncio
async def test_last_admin_protection_and_secret_encryption_at_rest(
    admin_client: AsyncClient,
    async_session: AsyncSession,
    fixture_git_repos: dict[str, Path],
) -> None:
    users = (await admin_client.get("/api/v1/users")).json()
    assert len(users) == 1
    sole_admin_id = users[0]["id"]

    # Cannot demote, deactivate, or delete the sole active admin
    assert (
        await admin_client.patch(f"/api/v1/users/{sole_admin_id}", json={"role": "viewer"})
    ).status_code == 400
    assert (
        await admin_client.patch(f"/api/v1/users/{sole_admin_id}", json={"is_active": False})
    ).status_code == 400
    assert (await admin_client.delete(f"/api/v1/users/{sole_admin_id}")).status_code == 400

    # Register repo with auth_token & webhook_secret -> verify encrypted at rest in Postgres
    reg = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api-sec",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "auth_token": "ghp_super_secret_token_123",
            "webhook_secret": "whsec_super_secret_456",
        },
    )
    assert reg.status_code == 201
    repo_id = UUID(reg.json()["id"])

    repo_row = await async_session.scalar(select(Repository).where(Repository.id == repo_id))
    assert repo_row is not None
    assert repo_row.auth_token is not None and repo_row.auth_token.startswith(ENC_PREFIX)
    assert "ghp_super_secret_token_123" not in repo_row.auth_token
    assert decrypt_secret(repo_row.auth_token) == "ghp_super_secret_token_123"

    assert repo_row.webhook_secret is not None and repo_row.webhook_secret.startswith(ENC_PREFIX)
    assert "whsec_super_secret_456" not in repo_row.webhook_secret
    assert decrypt_secret(repo_row.webhook_secret) == "whsec_super_secret_456"
