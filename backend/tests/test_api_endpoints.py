from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_full_rest_api_workflow(
    admin_client: AsyncClient,
    anon_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
) -> None:
    health_resp = await anon_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    # 1. Register billing-api and web-portal via POST /api/v1/repos (admin)
    r1 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "billing-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "webhook_secret": "topsecret",
        },
    )
    assert r1.status_code == 201
    billing = r1.json()
    assert billing["status"] == "ready"
    assert billing["endpoint_count"] >= 5

    r2 = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "web-portal",
            "git_url": fixture_git_repos["web_portal"].as_uri(),
            "default_branch": "main",
        },
    )
    assert r2.status_code == 201
    portal = r2.json()
    assert portal["status"] == "ready"

    # 2. List repos & runs
    repos_resp = await admin_client.get("/api/v1/repos")
    assert repos_resp.status_code == 200
    assert len(repos_resp.json()) == 2

    runs_resp = await admin_client.get(f"/api/v1/repos/{billing['id']}/runs")
    assert runs_resp.status_code == 200
    assert runs_resp.json()[0]["status"] == "succeeded"

    # 3. Fuzzy symbol search
    search_resp = await admin_client.get("/api/v1/symbols/search", params={"q": "create_inv"})
    assert search_resp.status_code == 200
    results = search_resp.json()
    assert len(results) > 0
    create_ep = next(item for item in results if item["name"] == "create_invoice")

    # 4. Source code inspector
    src_resp = await admin_client.get(f"/api/v1/symbols/{create_ep['id']}/source")
    assert src_resp.status_code == 200
    src_data = src_resp.json()
    assert "def create_invoice" in src_data["code"]
    assert src_data["cross_repo_caller_count"] >= 1

    # 5. Blast radius & overview & shortest path
    br_resp = await admin_client.get(
        "/api/v1/graph/blast-radius",
        params={"node_id": create_ep["id"], "direction": "both", "depth": 4},
    )
    assert br_resp.status_code == 200
    br_data = br_resp.json()
    assert br_data["metrics"]["cross_repo_edges"] >= 1
    assert set(br_data["metrics"]["impacted_repos"]) == {"billing-api", "web-portal"}

    overview_resp = await admin_client.get("/api/v1/graph/overview")
    assert overview_resp.status_code == 200
    assert overview_resp.json()["metrics"]["cross_repo_edges"] >= 4

    # Shortest path from InvoiceList component -> charge_card
    list_search = await admin_client.get("/api/v1/symbols/search", params={"q": "InvoiceList"})
    inv_list_id = next(i for i in list_search.json() if i["name"] == "InvoiceList")["id"]
    pay_search = await admin_client.get("/api/v1/symbols/search", params={"q": "charge_card"})
    charge_id = next(i for i in pay_search.json() if i["name"] == "charge_card")["id"]

    sp_resp = await admin_client.get(
        "/api/v1/graph/shortest-path",
        params={"source_id": inv_list_id, "target_id": charge_id},
    )
    assert sp_resp.status_code == 200
    sp_data = sp_resp.json()
    assert sp_data["found"] is True
    assert sp_data["hop_count"] >= 3

    # 6. Diagnostics endpoints
    assert (await admin_client.get("/api/v1/diagnostics/orphans")).status_code == 200
    assert (await admin_client.get("/api/v1/diagnostics/cycles")).status_code == 200
    assert len((await admin_client.get("/api/v1/diagnostics/bridges")).json()["bridges"]) >= 4

    # 7. AI Impact Brief endpoint
    brief_resp = await admin_client.post(
        "/api/v1/ai/impact-brief",
        json={"node_id": create_ep["id"], "direction": "both", "depth": 4},
    )
    assert brief_resp.status_code == 200
    brief = brief_resp.json()
    assert brief["risk_level"] in ("High", "Critical")
    assert "Migration Checklist" in brief["migration_checklist_markdown"]

    # 8. Webhook signature validation & trigger (unauthenticated client, HMAC-verified)
    wh_body = json.dumps(
        {
            "ref": "refs/heads/main",
            "repository": {
                "name": "billing-api",
                "clone_url": fixture_git_repos["billing_api"].as_uri(),
            },
        }
    ).encode("utf-8")
    sig = "sha256=" + hmac.new(b"topsecret", wh_body, hashlib.sha256).hexdigest()
    bad_wh = await anon_client.post(
        "/api/v1/webhooks/github",
        content=wh_body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": "sha256=bad"},
    )
    assert bad_wh.status_code == 401
    good_wh = await anon_client.post(
        "/api/v1/webhooks/github",
        content=wh_body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": sig},
    )
    assert good_wh.status_code == 202

    # 9. Reindex & Delete (admin)
    reidx = await admin_client.post(f"/api/v1/repos/{portal['id']}/reindex")
    assert reidx.status_code == 202

    del_resp = await admin_client.delete(f"/api/v1/repos/{portal['id']}")
    assert del_resp.status_code == 204
