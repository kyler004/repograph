from __future__ import annotations

import os
import time
import uuid

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.graph_service import get_blast_radius


@pytest.mark.asyncio
async def test_blast_radius_6_hops_under_50ms_on_25k_nodes_100k_edges(
    clean_db,
    async_session: AsyncSession,
) -> None:
    """Seed 25,000 nodes and 100,000 edges and verify 6-hop traversal stays < 50ms."""
    sync_dsn = os.environ["SYNC_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    repo_id = uuid.uuid4()
    total_nodes = 25_000
    total_edges = 100_000

    node_ids = [uuid.uuid4() for _ in range(total_nodes)]

    with psycopg.connect(sync_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO repositories (id, name, git_url, canonical_git_url, default_branch, status)
                VALUES (%s, %s, %s, %s, 'main', 'ready')
                """,
                (
                    repo_id,
                    f"perf-bench-{repo_id.hex[:8]}",
                    "https://example.com/perf.git",
                    "example.com/perf",
                ),
            )

            with cur.copy(
                "COPY graph_nodes (id, repo_id, node_type, name, qualified_name, file_path, language, start_line, end_line, blob_sha) FROM STDIN"
            ) as copy:
                for i, nid in enumerate(node_ids):
                    copy.write_row(
                        (
                            nid,
                            repo_id,
                            "function",
                            f"fn_{i}",
                            f"perf:src/mod_{i // 50}.py:fn_{i}",
                            f"src/mod_{i // 50}.py",
                            "python",
                            (i % 200) + 1,
                            (i % 200) + 10,
                            "0" * 40,
                        )
                    )

            # Build 100,000 deterministic edges (4 outgoing edges per node across varied offsets)
            seen_edges: set[tuple[int, int]] = set()
            edge_rows: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, str, bool, int]] = []
            for i in range(total_nodes):
                for offset in (1, 7, 53, 311):
                    j = (i + offset) % total_nodes
                    if i != j and (i, j) not in seen_edges:
                        seen_edges.add((i, j))
                        edge_rows.append(
                            (uuid.uuid4(), node_ids[i], node_ids[j], "CALLS", False, (i % 50) + 1)
                        )
                        if len(edge_rows) >= total_edges:
                            break
                if len(edge_rows) >= total_edges:
                    break

            with cur.copy(
                "COPY graph_edges (id, source_node_id, target_node_id, edge_type, is_cross_repo, call_site_line) FROM STDIN"
            ) as copy:
                for row in edge_rows:
                    copy.write_row(row)

            cur.execute("ANALYZE graph_nodes;")
            cur.execute("ANALYZE graph_edges;")
        conn.commit()

    target_id = node_ids[0]

    # Warm-up query to prime PostgreSQL shared buffers & plan cache
    await get_blast_radius(async_session, target_id, direction="both", depth=6, max_nodes=250)

    for direction in ("upstream", "downstream", "both"):
        t0 = time.perf_counter()
        result = await get_blast_radius(
            async_session, target_id, direction=direction, depth=6, max_nodes=250
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert result is not None
        assert result["metrics"]["total_nodes"] > 10
        assert elapsed_ms < 50.0, (
            f"6-hop {direction} blast radius took {elapsed_ms:.2f}ms (SLA < 50ms)"
        )
        print(
            f"[PERF] 25k nodes / 100k edges | 6-hop {direction}: "
            f"{elapsed_ms:.2f}ms (db={result['metrics']['query_time_ms']}ms, "
            f"nodes={result['metrics']['total_nodes']}, edges={result['metrics']['total_edges']})"
        )
