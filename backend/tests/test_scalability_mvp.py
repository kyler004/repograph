from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from httpx import AsyncClient
from sqlalchemy import event, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import repos as repos_api
from app.api.v1 import webhooks as webhooks_api
from app.core.config import get_settings
from app.core.database import SyncSessionLocal, async_engine
from app.core.rate_limit import reset_rate_limiter_state
from app.core.redis_client import set_shared_redis_client
from app.core.security import hash_password, hash_token
from app.indexer.contract_linker import stitch_cross_repo_contracts
from app.indexer.pipeline import prune_expired_records, reap_stale_index_runs
from app.indexer.resolver import resolve_intra_repo_references
from app.models.auth import RefreshToken, User
from app.models.graph import GraphEdge, GraphNode, SourceBlob, UnresolvedReference
from app.models.repository import IndexRun, Repository
from app.services.diagnostics_service import get_cycles
from app.services.graph_service import get_blast_radius, get_shortest_path, search_symbols
from app.services.repo_service import list_repositories_with_counts


def test_bulk_edge_resolution_over_10k_edges_chunked(
    clean_db: Path,
    tmp_path: Path,
) -> None:
    """Resolve >10,000 edges in a single pass without hitting PostgreSQL's 65,535 bind-param limit."""
    repo_id = uuid.uuid4()
    total_nodes = 150
    total_refs = 10_500

    with SyncSessionLocal() as session:
        repo = Repository(
            id=repo_id,
            name="bulk-edges-repo",
            git_url="https://example.com/bulk-edges.git",
            canonical_git_url="example.com/bulk-edges",
            default_branch="main",
            status="ready",
        )
        session.add(repo)
        session.flush()

        file_node = GraphNode(
            repo_id=repo_id,
            node_type="file",
            name="mod.py",
            qualified_name="bulk:src/mod.py",
            file_path="src/mod.py",
            language="python",
            start_line=1,
            end_line=500,
            blob_sha="0" * 40,
        )
        session.add(file_node)

        fn_nodes = [
            GraphNode(
                repo_id=repo_id,
                node_type="function",
                name=f"fn_{i}",
                qualified_name=f"bulk:src/mod.py:fn_{i}",
                file_path="src/mod.py",
                language="python",
                start_line=i + 1,
                end_line=i + 2,
                blob_sha="0" * 40,
            )
            for i in range(total_nodes)
        ]
        session.add_all(fn_nodes)
        session.flush()

        refs = []
        for idx in range(total_refs):
            src_idx = idx % total_nodes
            round_idx = idx // total_nodes
            tgt_idx = (src_idx + 1 + round_idx) % total_nodes
            if tgt_idx == src_idx:
                tgt_idx = (tgt_idx + 1) % total_nodes
            refs.append(
                UnresolvedReference(
                    repo_id=repo_id,
                    source_node_id=fn_nodes[src_idx].id,
                    ref_type="CALL",
                    raw_target=f"fn_{tgt_idx}",
                    call_site_line=round_idx + 1,
                )
            )
        session.add_all(refs)
        session.commit()

        empty_repo_dir = tmp_path / "empty_checkout"
        empty_repo_dir.mkdir(parents=True, exist_ok=True)
        inserted = resolve_intra_repo_references(session, repo_id, empty_repo_dir)
        session.commit()

        persisted = int(
            session.scalar(
                select(func.count(GraphEdge.id))
                .join(GraphNode, GraphNode.id == GraphEdge.source_node_id)
                .where(GraphNode.repo_id == repo_id)
            )
            or 0
        )

    assert inserted >= 10_000
    assert persisted >= 10_000


@pytest.mark.asyncio
async def test_stateless_source_inspection_reads_from_source_blobs_without_disk(
    admin_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
    clean_db: Path,
) -> None:
    """API serves full source inspection exclusively from compressed PostgreSQL source_blobs."""
    reg = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "stateless-billing",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
        },
    )
    assert reg.status_code == 201, reg.text
    repo_id = uuid.UUID(reg.json()["id"])

    blob_count = int(
        (
            await async_session.scalar(
                select(func.count()).select_from(SourceBlob).where(SourceBlob.repo_id == repo_id)
            )
        )
        or 0
    )
    assert blob_count > 0

    node = (
        await async_session.scalars(
            select(GraphNode).where(
                GraphNode.repo_id == repo_id,
                GraphNode.node_type.in_(["function", "api_endpoint"]),
            )
        )
    ).first()
    assert node is not None

    # Remove all local cloned repositories from disk (simulating a stateless API container)
    shutil.rmtree(clean_db, ignore_errors=True)
    clean_db.mkdir(parents=True, exist_ok=True)

    resp = await admin_client.get(f"/api/v1/symbols/{node.id}/source")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert "// Source unavailable on disk" not in payload["code"]
    assert len(payload["code"].splitlines()) >= 1
    assert payload["total_file_lines"] >= 1
    assert isinstance(payload["caller_count"], int)
    assert isinstance(payload["callee_count"], int)


@pytest.mark.asyncio
async def test_skewed_hub_query_plans_and_latencies(
    clean_db: Path,
    async_session: AsyncSession,
) -> None:
    """Verify <50ms blast radius, bounded shortest-path, GIN trigram index plans, 1-query repo list, and JOIN cycles."""
    sync_dsn = os.environ["SYNC_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    repo1_id = uuid.uuid4()
    repo2_id = uuid.uuid4()

    total_nodes = 25_000
    hub_fanout = 5_000
    node_ids = [uuid.uuid4() for _ in range(total_nodes)]
    partner_ep_id = uuid.uuid4()
    isolated_node_id = node_ids[24_999]

    with psycopg.connect(sync_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO repositories (
                    id, name, git_url, canonical_git_url, default_branch, status,
                    node_count, edge_count, endpoint_count
                ) VALUES
                    (%s, 'hub-mono', 'https://example.com/hub.git', 'example.com/hub', 'main', 'ready', %s, 0, 29),
                    (%s, 'partner-svc', 'https://example.com/partner.git', 'example.com/partner', 'main', 'ready', 1, 0, 1)
                """,
                (repo1_id, total_nodes, repo2_id),
            )

            with cur.copy(
                "COPY graph_nodes (id, repo_id, node_type, name, qualified_name, file_path, language, start_line, end_line, normalized_route, blob_sha) FROM STDIN"
            ) as copy:
                for i, nid in enumerate(node_ids):
                    if i == 0:
                        copy.write_row(
                            (
                                nid,
                                repo1_id,
                                "function",
                                "hub_orchestrator",
                                "hub-mono:src/hub.py:hub_orchestrator",
                                "src/hub.py",
                                "python",
                                1,
                                50,
                                None,
                                "0" * 40,
                            )
                        )
                    elif 1 <= i <= 20:
                        copy.write_row(
                            (
                                nid,
                                repo1_id,
                                "file",
                                f"mod_{i}.py",
                                f"hub-mono:src/mod_{i}.py",
                                f"src/mod_{i}.py",
                                "python",
                                1,
                                100,
                                None,
                                "0" * 40,
                            )
                        )
                    elif 21 <= i <= 49:
                        copy.write_row(
                            (
                                nid,
                                repo1_id,
                                "api_endpoint",
                                f"endpoint_{i}",
                                f"hub-mono:src/routes.py:endpoint_{i}",
                                "src/routes.py",
                                "python",
                                i,
                                i + 5,
                                f"GET /orders/ep_{i}",
                                "0" * 40,
                            )
                        )
                    else:
                        copy.write_row(
                            (
                                nid,
                                repo1_id,
                                "function",
                                f"fn_{i}",
                                f"hub-mono:src/mod_{i // 100}.py:fn_{i}",
                                f"src/mod_{i // 100}.py",
                                "python",
                                (i % 200) + 1,
                                (i % 200) + 10,
                                None,
                                "0" * 40,
                            )
                        )

                copy.write_row(
                    (
                        partner_ep_id,
                        repo2_id,
                        "api_endpoint",
                        "charge_card",
                        "partner-svc:app/payments.py:charge_card",
                        "app/payments.py",
                        "python",
                        10,
                        40,
                        "POST /payments/charge",
                        "0" * 40,
                    )
                )

            edge_rows: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, str, bool, int]] = []
            seen_edges: set[tuple[uuid.UUID, uuid.UUID, str]] = set()

            def add_edge(src: uuid.UUID, tgt: uuid.UUID, etype: str, cross: bool, line: int) -> None:
                key = (src, tgt, etype)
                if src != tgt and key not in seen_edges:
                    seen_edges.add(key)
                    edge_rows.append((uuid.uuid4(), src, tgt, etype, cross, line))

            # Cross-repo CALLS_API bridge on skewed hub + 5,000 internal hub edges
            add_edge(node_ids[0], partner_ep_id, "CALLS_API", True, 12)
            for k in range(50, 50 + hub_fanout):
                add_edge(node_ids[0], node_ids[k], "CALLS", False, k)

            # 3-file import cycle
            add_edge(node_ids[1], node_ids[2], "IMPORTS", False, 1)
            add_edge(node_ids[2], node_ids[3], "IMPORTS", False, 1)
            add_edge(node_ids[3], node_ids[1], "IMPORTS", False, 1)

            # Fill to >100,000 edges (keep isolated_node_id unreachable)
            for i in range(50, total_nodes - 1):
                for offset in (1, 7, 53, 311):
                    j = 50 + ((i - 50 + offset) % (total_nodes - 51))
                    add_edge(node_ids[i], node_ids[j], "CALLS", False, (i % 50) + 1)
                    if len(edge_rows) >= 100_000:
                        break
                if len(edge_rows) >= 100_000:
                    break

            with cur.copy(
                "COPY graph_edges (id, source_node_id, target_node_id, edge_type, is_cross_repo, call_site_line) FROM STDIN"
            ) as copy:
                for row in edge_rows:
                    copy.write_row(row)

            cur.execute(
                "UPDATE repositories SET edge_count = %s WHERE id = %s",
                (len(edge_rows), repo1_id),
            )
            cur.execute("SELECT gin_clean_pending_list('idx_nodes_name_trgm');")
            cur.execute("SELECT gin_clean_pending_list('idx_nodes_qname_trgm');")
            cur.execute("SELECT gin_clean_pending_list('idx_nodes_normalized_route_trgm');")
            cur.execute("ANALYZE repositories;")
            cur.execute("ANALYZE graph_nodes;")
            cur.execute("ANALYZE graph_edges;")
        conn.commit()

    # 1. Skewed hub blast_radius stays < 50ms and preserves cross-repo CALLS_API edge under truncation
    await get_blast_radius(async_session, node_ids[0], direction="both", depth=3, max_nodes=50)
    t0 = time.perf_counter()
    blast = await get_blast_radius(
        async_session, node_ids[0], direction="both", depth=3, max_nodes=50
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert blast is not None
    assert elapsed_ms < 50.0, f"Hub blast_radius took {elapsed_ms:.2f}ms"
    blast_node_ids = {n["id"] for n in blast["nodes"]}
    assert partner_ep_id in blast_node_ids

    # 2. Shortest-path DB BFS succeeds on bridge and terminates cleanly when unreachable
    sp_found = await get_shortest_path(async_session, node_ids[0], partner_ep_id, max_depth=5)
    assert sp_found is not None and sp_found["found"] is True and sp_found["hop_count"] == 1
    sp_miss = await get_shortest_path(
        async_session, node_ids[0], isolated_node_id, max_depth=3, max_visited=100
    )
    assert sp_miss is not None and sp_miss["found"] is False

    # 3. search_symbols uses trigram index scans (exact & typo) rather than Seq Scan on graph_nodes
    search_hits = await search_symbols(async_session, q="hub_orchestrator", limit=10)
    assert any(hit["id"] == node_ids[0] for hit in search_hits)
    typo_hits = await search_symbols(async_session, q="hub_orchestator", limit=10)
    assert any(hit["id"] == node_ids[0] for hit in typo_hits)

    await async_session.execute(
        text("SELECT set_config('pg_trgm.similarity_threshold', '0.25', true)")
    )
    explain_rows = (
        await async_session.execute(
            text(
                """
                EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                SELECT gn.id, r.name,
                       GREATEST(
                           similarity(gn.name, :q),
                           similarity(gn.qualified_name, :q),
                           COALESCE(similarity(gn.normalized_route::text, :q), 0.0)
                       ) AS score
                FROM graph_nodes gn
                JOIN repositories r ON r.id = gn.repo_id
                WHERE (
                    gn.name ILIKE :pat
                    OR gn.qualified_name ILIKE :pat
                    OR (gn.normalized_route IS NOT NULL AND gn.normalized_route ILIKE :pat)
                    OR gn.name % :q
                )
                ORDER BY score DESC, gn.name
                LIMIT 25
                """
            ),
            {"q": "hub_orchestrator", "pat": "%hub_orchestrator%"},
        )
    ).scalars().all()
    plan_text = "\n".join(explain_rows)
    assert "Seq Scan on graph_nodes" not in plan_text, f"Unexpected Seq Scan:\n{plan_text}"
    assert "Bitmap Index Scan" in plan_text, f"Expected Bitmap Index Scan:\n{plan_text}"

    # 4. list_repositories_with_counts runs in 1 query using denormalized columns
    repo_queries: list[str] = []

    def _capture_repo_sql(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        repo_queries.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", _capture_repo_sql)
    try:
        repos_out = await list_repositories_with_counts(async_session)
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", _capture_repo_sql)
    assert len(repo_queries) == 1
    hub_out = next(r for r in repos_out if r.name == "hub-mono")
    assert hub_out.node_count == total_nodes
    assert hub_out.edge_count == len(edge_rows)

    # 5. get_cycles fetches IMPORTS via SQL JOIN (no giant IN (...)) and paginates
    cycle_queries: list[str] = []

    def _capture_cycle_sql(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        cycle_queries.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", _capture_cycle_sql)
    try:
        cycles_out = await get_cycles(async_session, repo_id=repo1_id, limit=10, offset=0)
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", _capture_cycle_sql)

    assert len(cycles_out["cycles"]) == 1
    assert cycles_out["cycles"][0]["size"] == 3
    assert cycles_out["total_cycles"] == 1
    assert cycles_out["has_more"] is False
    assert all("IN (" not in q for q in cycle_queries), f"Unexpected IN (...) in get_cycles SQL"


@pytest.mark.asyncio
async def test_health_ready_returns_503_when_redis_degraded(
    anon_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Liveness stays 200 while readiness probes return HTTP 503 when Redis fails."""

    class _FailingRedis:
        async def ping(self) -> bool:
            raise ConnectionError("Redis unreachable")

    monkeypatch.setenv("CELERY_TASK_ALWAYS_EAGER", "false")
    get_settings.cache_clear()
    set_shared_redis_client(_FailingRedis())

    try:
        live_resp = await anon_client.get("/health/live")
        assert live_resp.status_code == 200
        assert live_resp.json()["status"] == "ok"

        ready_resp = await anon_client.get("/health/ready")
        assert ready_resp.status_code == 503
        ready_data = ready_resp.json()
        assert ready_data["status"] == "degraded"
        assert ready_data["database"] == "ok"
        assert ready_data["redis"] == "error"

        health_resp = await anon_client.get("/health")
        assert health_resp.status_code == 503
        assert health_resp.json()["redis"] == "error"
    finally:
        set_shared_redis_client(None)


@pytest.mark.asyncio
async def test_auth_rate_limit_broker_failure_rollback_and_webhook_coalescing(
    admin_client: AsyncClient,
    anon_client: AsyncClient,
    fixture_git_repos: dict[str, Path],
    async_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify auth 429 rate limits, 503 broker-failure rollback, and queued webhook coalescing."""
    # 1. Auth IP rate limiting -> 429 with Retry-After
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    reset_rate_limiter_state()

    for _ in range(3):
        resp = await anon_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@repograph.local", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    limited = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@repograph.local", "password": "wrong-password"},
    )
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers.keys()}

    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "100")
    get_settings.cache_clear()
    reset_rate_limiter_state()

    # Register fixture repo in eager mode first
    reg = await admin_client.post(
        "/api/v1/repos",
        json={
            "name": "coalesce-api",
            "git_url": fixture_git_repos["billing_api"].as_uri(),
            "default_branch": "main",
            "webhook_secret": "wh_coalesce_secret",
        },
    )
    assert reg.status_code == 201, reg.text
    repo_id = uuid.UUID(reg.json()["id"])

    # 2. Broker outage -> 503 + IndexRun & Repository rolled to failed
    monkeypatch.setenv("CELERY_TASK_ALWAYS_EAGER", "false")
    get_settings.cache_clear()

    def _failing_delay(_repo_id: str, _run_id: str, _force: bool) -> None:
        raise ConnectionError("Broker connection refused")

    monkeypatch.setattr(repos_api.index_repository_task, "delay", _failing_delay)
    fail_resp = await admin_client.post(f"/api/v1/repos/{repo_id}/reindex")
    assert fail_resp.status_code == 503

    async_session.expire_all()
    repo_row = await async_session.get(Repository, repo_id)
    assert repo_row is not None and repo_row.status == "failed"
    latest_run = await async_session.scalar(
        select(IndexRun)
        .where(IndexRun.repo_id == repo_id)
        .order_by(IndexRun.started_at.desc())
        .limit(1)
    )
    assert latest_run is not None
    assert latest_run.status == "failed"
    assert "Broker connection refused" in (latest_run.error_message or "")

    # 3. Webhook coalescing when a queued run already exists
    dispatched: list[tuple[str, str, bool]] = []

    def _recording_delay(r_id: str, run_id: str, force: bool) -> None:
        dispatched.append((r_id, run_id, force))

    monkeypatch.setattr(webhooks_api.index_repository_task, "delay", _recording_delay)
    wh_body = json.dumps(
        {
            "ref": "refs/heads/main",
            "repository": {"clone_url": fixture_git_repos["billing_api"].as_uri()},
        }
    ).encode("utf-8")
    sig = "sha256=" + hmac.new(b"wh_coalesce_secret", wh_body, hashlib.sha256).hexdigest()

    r1 = await anon_client.post(
        "/api/v1/webhooks/github",
        content=wh_body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": sig},
    )
    r2 = await anon_client.post(
        "/api/v1/webhooks/github",
        content=wh_body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": sig},
    )
    assert r1.status_code == 202
    assert r2.status_code == 202
    assert r1.json()["run_id"] == r2.json()["run_id"]
    assert len(dispatched) == 1


def test_stale_run_reaper_and_record_pruner(clean_db: Path) -> None:
    """Reap timed-out indexing runs and prune expired refresh tokens while retaining min history."""
    now = datetime.now(timezone.utc)
    repo_id = uuid.uuid4()

    with SyncSessionLocal() as session:
        user = User(
            email="pruner@repograph.local",
            display_name="Pruner User",
            password_hash=hash_password("PrunerPassword123!"),
            role="viewer",
            auth_provider="local",
            is_active=True,
        )
        session.add(user)
        session.flush()

        # 1 expired refresh token beyond retention, 1 valid active token
        session.add_all(
            [
                RefreshToken(
                    user_id=user.id,
                    token_hash=hash_token("expired_tok_value"),
                    family_id=uuid.uuid4(),
                    expires_at=now - timedelta(days=10),
                ),
                RefreshToken(
                    user_id=user.id,
                    token_hash=hash_token("active_tok_value"),
                    family_id=uuid.uuid4(),
                    expires_at=now + timedelta(days=5),
                ),
            ]
        )

        repo = Repository(
            id=repo_id,
            name="reap-prune-repo",
            git_url="https://example.com/reap-prune.git",
            canonical_git_url="example.com/reap-prune",
            default_branch="main",
            status="indexing",
        )
        session.add(repo)
        session.flush()

        # 1 stale running run + 25 historical runs > 30 days old (total 26 -> retain min 20)
        stale_run = IndexRun(
            repo_id=repo_id,
            trigger="manual",
            status="running",
            started_at=now - timedelta(seconds=600),
        )
        session.add(stale_run)
        for day_offset in range(40, 65):
            session.add(
                IndexRun(
                    repo_id=repo_id,
                    trigger="webhook",
                    status="succeeded",
                    started_at=now - timedelta(days=day_offset),
                    finished_at=now - timedelta(days=day_offset),
                )
            )
        session.commit()
        stale_run_id = stale_run.id

        reaped_count = reap_stale_index_runs(session)
        assert reaped_count == 1

        session.expire_all()
        repo_after = session.get(Repository, repo_id)
        stale_after = session.get(IndexRun, stale_run_id)
        assert repo_after is not None and repo_after.status == "failed"
        assert stale_after is not None and stale_after.status == "failed"

        pruned = prune_expired_records(session)
        assert pruned["refresh_tokens_deleted"] == 1
        assert pruned["index_runs_deleted"] == 6

        remaining_tokens = int(session.scalar(select(func.count(RefreshToken.id))) or 0)
        remaining_runs = int(
            session.scalar(select(func.count(IndexRun.id)).where(IndexRun.repo_id == repo_id)) or 0
        )
        assert remaining_tokens == 1
        assert remaining_runs == 20


def test_contract_linker_o_c_plus_e_scales_linearly(clean_db: Path) -> None:
    """Hash-indexed contract linker stitches 1,000 exact and /api/v1 endpoints in well under 2s."""
    srv_repo_id = uuid.uuid4()
    cli_repo_id = uuid.uuid4()

    with SyncSessionLocal() as session:
        session.add_all(
            [
                Repository(
                    id=srv_repo_id,
                    name="scale-server",
                    git_url="https://example.com/scale-server.git",
                    canonical_git_url="example.com/scale-server",
                    default_branch="main",
                    status="ready",
                ),
                Repository(
                    id=cli_repo_id,
                    name="scale-client",
                    git_url="https://example.com/scale-client.git",
                    canonical_git_url="example.com/scale-client",
                    default_branch="main",
                    status="ready",
                ),
            ]
        )
        session.flush()

        caller = GraphNode(
            repo_id=cli_repo_id,
            node_type="function",
            name="api_driver",
            qualified_name="scale-client:src/api.ts:api_driver",
            file_path="src/api.ts",
            language="typescript",
            start_line=1,
            end_line=2000,
            blob_sha="0" * 40,
        )
        session.add(caller)

        endpoints = []
        for i in range(1000):
            srv_route = f"GET /svc/ep_{i}" if i % 2 == 0 else f"GET /api/v1/ep_{i}"
            endpoints.append(
                GraphNode(
                    repo_id=srv_repo_id,
                    node_type="api_endpoint",
                    name=f"handler_{i}",
                    qualified_name=f"scale-server:app/routes.py:handler_{i}",
                    file_path="app/routes.py",
                    language="python",
                    start_line=i + 1,
                    end_line=i + 2,
                    normalized_route=srv_route,
                    blob_sha="0" * 40,
                )
            )
        session.add_all(endpoints)
        session.flush()

        http_calls = []
        for i in range(1000):
            cli_route = f"GET /svc/ep_{i}" if i % 2 == 0 else f"GET /ep_{i}"
            http_calls.append(
                UnresolvedReference(
                    repo_id=cli_repo_id,
                    source_node_id=caller.id,
                    ref_type="HTTP_CALL",
                    raw_target=cli_route,
                    http_method="GET",
                    normalized_route=cli_route,
                    call_site_line=i + 1,
                )
            )
        session.add_all(http_calls)
        session.commit()

        t0 = time.perf_counter()
        created = stitch_cross_repo_contracts(session)
        elapsed = time.perf_counter() - t0
        session.commit()

    assert created == 1000
    assert elapsed < 2.0, f"stitch_cross_repo_contracts took {elapsed:.2f}s for 1,000x1,000"
