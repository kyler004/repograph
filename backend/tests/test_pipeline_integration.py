from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SyncSessionLocal
from app.indexer.pipeline import index_repository
from app.models.graph import GraphEdge, GraphNode
from app.models.repository import Repository
from app.services.diagnostics_service import (
    get_cross_repo_bridges,
    get_cycles,
    get_orphans,
)
from app.services.graph_service import get_blast_radius


@pytest.mark.asyncio
async def test_multi_repo_indexing_cross_repo_stitching_and_incremental_sync(
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
) -> None:
    billing_path = fixture_git_repos["billing_api"]
    portal_path = fixture_git_repos["web_portal"]

    with SyncSessionLocal() as sync_sess:
        billing_repo = Repository(
            name="billing-api",
            git_url=billing_path.as_uri(),
            default_branch="main",
        )
        portal_repo = Repository(
            name="web-portal",
            git_url=portal_path.as_uri(),
            default_branch="main",
        )
        sync_sess.add_all([billing_repo, portal_repo])
        sync_sess.commit()
        billing_id = billing_repo.id
        portal_id = portal_repo.id

        run1 = index_repository(sync_sess, billing_id)
        assert run1.status == "succeeded"
        assert run1.files_scanned == 12
        assert run1.files_changed == 12

        run2 = index_repository(sync_sess, portal_id)
        assert run2.status == "succeeded"
        assert run2.files_scanned == 5
        assert run2.files_changed == 5

    # Verify cross-repo CALLS_API bridges
    bridges_res = await get_cross_repo_bridges(async_session)
    bridges = bridges_res["bridges"]
    matched_routes = {b["server_route"] for b in bridges}
    assert "GET /api/v1/invoices" in matched_routes
    assert "POST /api/v1/invoices" in matched_routes
    assert "GET /api/v1/invoices/:param" in matched_routes
    assert "POST /api/v1/invoices/:param/pay" in matched_routes
    assert "GET /api/v1/customers/:param" in matched_routes

    # Verify intra-repo inheritance and @/* alias resolution -> CALLS edges
    inherit_edges = list(
        (
            await async_session.scalars(
                select(GraphEdge).where(GraphEdge.edge_type == "INHERITS")
            )
        ).all()
    )
    assert len(inherit_edges) >= 1

    # Verify blast radius from backend calculate_tax reaches frontend InvoiceList
    calc_tax_node = await async_session.scalar(
        select(GraphNode).where(
            GraphNode.repo_id == billing_id,
            GraphNode.name == "calculate_tax",
        )
    )
    assert calc_tax_node is not None
    br = await get_blast_radius(async_session, calc_tax_node.id, direction="upstream", depth=6)
    assert br is not None
    assert "web-portal" in br["metrics"]["impacted_repos"]
    assert br["metrics"]["cross_repo_edges"] >= 1
    impacted_names = {n["name"] for n in br["nodes"]}
    assert "create_invoice_record" in impacted_names
    assert "create_invoice" in impacted_names
    assert "createInvoice" in impacted_names
    assert "InvoiceList" in impacted_names

    # Verify diagnostics: orphaned endpoint, dead symbols, and circular imports
    orphans = await get_orphans(async_session)
    orphan_routes = {ep["normalized_route"] for ep in orphans["orphaned_endpoints"]}
    assert "DELETE /api/v1/invoices/:param/archive" in orphan_routes
    dead_names = {sym["name"] for sym in orphans["dead_symbols"]}
    assert "_legacy_reconcile" in dead_names
    assert "legacyFormatCents" in dead_names

    cycles = await get_cycles(async_session)
    assert len(cycles["cycles"]) >= 1
    cycle_files = {n["file_path"] for c in cycles["cycles"] for n in c["nodes"]}
    assert "app/services/tax_calculator.py" in cycle_files
    assert "app/services/discount_rules.py" in cycle_files

    # Incremental re-index: modify only 1 file in billing_api, commit, and verify:
    # 1) Only 1 file is re-parsed (files_changed == 1)
    # 2) Incoming CALLS_API edges from web-portal remain intact!
    pay_gw_file = billing_path / "app" / "services" / "payment_gateway.py"
    pay_gw_file.write_text(
        pay_gw_file.read_text() + "\n# Incremental commit touch\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(billing_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(billing_path), "commit", "-m", "Update payment gateway"],
        check=True,
        capture_output=True,
    )

    with SyncSessionLocal() as sync_sess:
        inc_run = index_repository(sync_sess, billing_id)
        assert inc_run.status == "succeeded"
        assert inc_run.files_changed == 1

    async_session.expire_all()
    bridges_after = await get_cross_repo_bridges(async_session)
    assert len(bridges_after["bridges"]) == len(bridges)
