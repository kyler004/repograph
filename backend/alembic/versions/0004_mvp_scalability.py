"""Add source_blobs, denormalized repo counts, shortest-path BFS, and index optimizations.

Revision ID: 0004_mvp_scalability
Revises: 0003_canonical_git_url
Create Date: 2026-12-13 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_mvp_scalability"
down_revision: Union[str, None] = "0003_canonical_git_url"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Denormalized repository summary counts + backfill
    op.execute(
        """
        ALTER TABLE repositories
            ADD COLUMN node_count INT NOT NULL DEFAULT 0,
            ADD COLUMN edge_count INT NOT NULL DEFAULT 0,
            ADD COLUMN endpoint_count INT NOT NULL DEFAULT 0;

        UPDATE repositories r
        SET
            node_count = COALESCE(nc.node_count, 0),
            endpoint_count = COALESCE(nc.endpoint_count, 0),
            edge_count = COALESCE(ec.edge_count, 0)
        FROM (SELECT id FROM repositories) base
        LEFT JOIN (
            SELECT repo_id,
                   COUNT(*)::INT AS node_count,
                   COUNT(*) FILTER (WHERE node_type = 'api_endpoint')::INT AS endpoint_count
            FROM graph_nodes
            GROUP BY repo_id
        ) nc ON nc.repo_id = base.id
        LEFT JOIN (
            SELECT n.repo_id, COUNT(*)::INT AS edge_count
            FROM graph_edges e
            JOIN graph_nodes n ON n.id = e.source_node_id
            GROUP BY n.repo_id
        ) ec ON ec.repo_id = base.id
        WHERE r.id = base.id;
        """
    )

    # 2. Stateless compressed source blob storage
    op.execute(
        """
        CREATE TABLE source_blobs (
            repo_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
            file_path TEXT NOT NULL,
            blob_sha VARCHAR(40) NOT NULL,
            content_zlib BYTEA NOT NULL,
            line_count INT NOT NULL DEFAULT 1,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (repo_id, file_path)
        );
        CREATE INDEX idx_source_blobs_repo_sha ON source_blobs(repo_id, blob_sha);
        """
    )

    # 3. Missing hot-path indexes & redundant index cleanup
    op.execute(
        """
        CREATE INDEX idx_nodes_normalized_route_trgm
            ON graph_nodes USING GIN (normalized_route gin_trgm_ops)
            WHERE normalized_route IS NOT NULL;
        CREATE INDEX idx_edges_type_target ON graph_edges(edge_type, target_node_id);
        CREATE INDEX idx_refresh_tokens_expires_at ON refresh_tokens(expires_at);
        CREATE INDEX idx_index_runs_started_at ON index_runs(started_at DESC);

        DROP INDEX IF EXISTS idx_edges_source;
        DROP INDEX IF EXISTS idx_edges_target;
        DROP INDEX IF EXISTS idx_refresh_tokens_hash;
        DROP INDEX IF EXISTS idx_api_keys_hash;
        """
    )

    # 4. Deterministic, priority-aware blast-radius BFS
    op.execute(
        """
        CREATE OR REPLACE FUNCTION get_blast_radius(
            p_target_id UUID,
            p_direction TEXT DEFAULT 'both',
            p_max_depth INT DEFAULT 3,
            p_max_nodes INT DEFAULT 251
        )
        RETURNS TABLE(node_id UUID, depth INT)
        LANGUAGE plpgsql
        STABLE
        AS $$
        DECLARE
            v_depth INT := 0;
            v_frontier UUID[];
            v_visited UUID[];
            v_next UUID[];
            v_limit INT := GREATEST(1, LEAST(COALESCE(p_max_nodes, 251), 5000));
            v_max_depth INT := GREATEST(1, LEAST(COALESCE(p_max_depth, 3), 6));
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM graph_nodes WHERE id = p_target_id) THEN
                RETURN;
            END IF;

            node_id := p_target_id;
            depth := 0;
            RETURN NEXT;

            v_frontier := ARRAY[p_target_id];
            v_visited := ARRAY[p_target_id];

            WHILE v_depth < v_max_depth AND cardinality(v_frontier) > 0 AND cardinality(v_visited) < v_limit LOOP
                v_depth := v_depth + 1;

                IF p_direction = 'upstream' THEN
                    SELECT ARRAY(
                        SELECT picked.nbr FROM (
                            SELECT DISTINCT ON (e.source_node_id)
                                e.source_node_id AS nbr,
                                (CASE WHEN e.is_cross_repo THEN 0 ELSE 10 END)
                                + CASE e.edge_type
                                    WHEN 'CALLS_API' THEN 0
                                    WHEN 'CALLS' THEN 1
                                    WHEN 'INHERITS' THEN 2
                                    ELSE 3
                                  END AS priority
                            FROM graph_edges e
                            WHERE e.target_node_id = ANY(v_frontier)
                              AND NOT (e.source_node_id = ANY(v_visited))
                            ORDER BY e.source_node_id, priority ASC
                        ) picked
                        ORDER BY picked.priority ASC, picked.nbr ASC
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                ELSIF p_direction = 'downstream' THEN
                    SELECT ARRAY(
                        SELECT picked.nbr FROM (
                            SELECT DISTINCT ON (e.target_node_id)
                                e.target_node_id AS nbr,
                                (CASE WHEN e.is_cross_repo THEN 0 ELSE 10 END)
                                + CASE e.edge_type
                                    WHEN 'CALLS_API' THEN 0
                                    WHEN 'CALLS' THEN 1
                                    WHEN 'INHERITS' THEN 2
                                    ELSE 3
                                  END AS priority
                            FROM graph_edges e
                            WHERE e.source_node_id = ANY(v_frontier)
                              AND NOT (e.target_node_id = ANY(v_visited))
                            ORDER BY e.target_node_id, priority ASC
                        ) picked
                        ORDER BY picked.priority ASC, picked.nbr ASC
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                ELSE
                    SELECT ARRAY(
                        SELECT picked.nbr FROM (
                            SELECT DISTINCT ON (sub.nbr)
                                sub.nbr,
                                sub.priority
                            FROM (
                                SELECT e.source_node_id AS nbr,
                                       (CASE WHEN e.is_cross_repo THEN 0 ELSE 10 END)
                                       + CASE e.edge_type
                                           WHEN 'CALLS_API' THEN 0
                                           WHEN 'CALLS' THEN 1
                                           WHEN 'INHERITS' THEN 2
                                           ELSE 3
                                         END AS priority
                                FROM graph_edges e
                                WHERE e.target_node_id = ANY(v_frontier)
                                UNION ALL
                                SELECT e.target_node_id AS nbr,
                                       (CASE WHEN e.is_cross_repo THEN 0 ELSE 10 END)
                                       + CASE e.edge_type
                                           WHEN 'CALLS_API' THEN 0
                                           WHEN 'CALLS' THEN 1
                                           WHEN 'INHERITS' THEN 2
                                           ELSE 3
                                         END AS priority
                                FROM graph_edges e
                                WHERE e.source_node_id = ANY(v_frontier)
                            ) sub
                            WHERE NOT (sub.nbr = ANY(v_visited))
                            ORDER BY sub.nbr, sub.priority ASC
                        ) picked
                        ORDER BY picked.priority ASC, picked.nbr ASC
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                END IF;

                EXIT WHEN v_next IS NULL OR cardinality(v_next) = 0;

                FOR i IN 1 .. cardinality(v_next) LOOP
                    node_id := v_next[i];
                    depth := v_depth;
                    RETURN NEXT;
                END LOOP;

                v_visited := v_visited || v_next;
                v_frontier := v_next;
            END LOOP;
        END;
        $$;
        """
    )

    # 5. Bounded server-side shortest-path BFS
    op.execute(
        """
        CREATE OR REPLACE FUNCTION get_shortest_path_bfs(
            p_source_id UUID,
            p_target_id UUID,
            p_max_depth INT DEFAULT 10,
            p_max_visited INT DEFAULT 5000
        )
        RETURNS TABLE(step_index INT, node_id UUID, edge_id UUID)
        LANGUAGE plpgsql
        STABLE
        AS $$
        DECLARE
            v_depth INT := 0;
            v_max_depth INT := GREATEST(1, LEAST(COALESCE(p_max_depth, 10), 20));
            v_max_visited INT := GREATEST(100, LEAST(COALESCE(p_max_visited, 5000), 20000));
            v_visited UUID[];
            v_parent_node UUID[];
            v_parent_edge UUID[];
            v_frontier UUID[];
            v_next_frontier UUID[];
            v_found BOOLEAN := FALSE;
            v_rec RECORD;
            v_cur UUID;
            v_pos INT;
            v_rev_nodes UUID[] := ARRAY[]::UUID[];
            v_rev_edges UUID[] := ARRAY[]::UUID[];
            v_len INT;
            v_idx INT;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM graph_nodes WHERE id = p_source_id)
               OR NOT EXISTS (SELECT 1 FROM graph_nodes WHERE id = p_target_id) THEN
                RETURN;
            END IF;

            IF p_source_id = p_target_id THEN
                step_index := 0;
                node_id := p_source_id;
                edge_id := NULL;
                RETURN NEXT;
                RETURN;
            END IF;

            v_visited := ARRAY[p_source_id];
            v_parent_node := ARRAY[NULL::UUID];
            v_parent_edge := ARRAY[NULL::UUID];
            v_frontier := ARRAY[p_source_id];

            WHILE v_depth < v_max_depth
              AND cardinality(v_frontier) > 0
              AND cardinality(v_visited) < v_max_visited
              AND NOT v_found LOOP
                v_depth := v_depth + 1;
                v_next_frontier := ARRAY[]::UUID[];

                FOR v_rec IN
                    SELECT sub.src_id, sub.tgt_id, sub.eid FROM (
                        SELECT DISTINCT ON (e.target_node_id)
                            e.source_node_id AS src_id,
                            e.target_node_id AS tgt_id,
                            e.id AS eid
                        FROM graph_edges e
                        WHERE e.source_node_id = ANY(v_frontier)
                          AND NOT (e.target_node_id = ANY(v_visited))
                        ORDER BY e.target_node_id, e.is_cross_repo DESC, e.id ASC
                    ) sub
                    ORDER BY (sub.tgt_id = p_target_id) DESC, sub.tgt_id ASC
                    LIMIT (v_max_visited - cardinality(v_visited))
                LOOP
                    v_visited := array_append(v_visited, v_rec.tgt_id);
                    v_parent_node := array_append(v_parent_node, v_rec.src_id);
                    v_parent_edge := array_append(v_parent_edge, v_rec.eid);
                    v_next_frontier := array_append(v_next_frontier, v_rec.tgt_id);
                    IF v_rec.tgt_id = p_target_id THEN
                        v_found := TRUE;
                        EXIT;
                    END IF;
                END LOOP;

                v_frontier := v_next_frontier;
            END LOOP;

            IF NOT v_found THEN
                RETURN;
            END IF;

            v_cur := p_target_id;
            WHILE v_cur IS NOT NULL LOOP
                v_pos := array_position(v_visited, v_cur);
                IF v_pos IS NULL THEN
                    RETURN;
                END IF;
                v_rev_nodes := array_append(v_rev_nodes, v_cur);
                v_rev_edges := array_append(v_rev_edges, v_parent_edge[v_pos]);
                v_cur := v_parent_node[v_pos];
            END LOOP;

            v_len := cardinality(v_rev_nodes);
            FOR v_idx IN 1 .. v_len LOOP
                step_index := v_idx - 1;
                node_id := v_rev_nodes[v_len - v_idx + 1];
                edge_id := v_rev_edges[v_len - v_idx + 1];
                RETURN NEXT;
            END LOOP;
        END;
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS get_shortest_path_bfs(UUID, UUID, INT, INT);")

    # Restore original get_blast_radius
    op.execute(
        """
        CREATE OR REPLACE FUNCTION get_blast_radius(
            p_target_id UUID,
            p_direction TEXT DEFAULT 'both',
            p_max_depth INT DEFAULT 3,
            p_max_nodes INT DEFAULT 251
        )
        RETURNS TABLE(node_id UUID, depth INT)
        LANGUAGE plpgsql
        STABLE
        AS $$
        DECLARE
            v_depth INT := 0;
            v_frontier UUID[];
            v_visited UUID[];
            v_next UUID[];
            v_limit INT := GREATEST(1, LEAST(COALESCE(p_max_nodes, 251), 5000));
            v_max_depth INT := GREATEST(1, LEAST(COALESCE(p_max_depth, 3), 6));
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM graph_nodes WHERE id = p_target_id) THEN
                RETURN;
            END IF;

            node_id := p_target_id;
            depth := 0;
            RETURN NEXT;

            v_frontier := ARRAY[p_target_id];
            v_visited := ARRAY[p_target_id];

            WHILE v_depth < v_max_depth AND cardinality(v_frontier) > 0 AND cardinality(v_visited) < v_limit LOOP
                v_depth := v_depth + 1;

                IF p_direction = 'upstream' THEN
                    SELECT ARRAY(
                        SELECT DISTINCT e.source_node_id
                        FROM graph_edges e
                        WHERE e.target_node_id = ANY(v_frontier)
                          AND NOT (e.source_node_id = ANY(v_visited))
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                ELSIF p_direction = 'downstream' THEN
                    SELECT ARRAY(
                        SELECT DISTINCT e.target_node_id
                        FROM graph_edges e
                        WHERE e.source_node_id = ANY(v_frontier)
                          AND NOT (e.target_node_id = ANY(v_visited))
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                ELSE
                    SELECT ARRAY(
                        SELECT DISTINCT sub.nbr FROM (
                            SELECT e.source_node_id AS nbr
                            FROM graph_edges e
                            WHERE e.target_node_id = ANY(v_frontier)
                            UNION ALL
                            SELECT e.target_node_id AS nbr
                            FROM graph_edges e
                            WHERE e.source_node_id = ANY(v_frontier)
                        ) sub
                        WHERE NOT (sub.nbr = ANY(v_visited))
                        LIMIT (v_limit - cardinality(v_visited))
                    ) INTO v_next;
                END IF;

                EXIT WHEN v_next IS NULL OR cardinality(v_next) = 0;

                FOR i IN 1 .. cardinality(v_next) LOOP
                    node_id := v_next[i];
                    depth := v_depth;
                    RETURN NEXT;
                END LOOP;

                v_visited := v_visited || v_next;
                v_frontier := v_next;
            END LOOP;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_edges_source ON graph_edges(source_node_id);
        CREATE INDEX IF NOT EXISTS idx_edges_target ON graph_edges(target_node_id);
        CREATE INDEX IF NOT EXISTS idx_refresh_tokens_hash ON refresh_tokens(token_hash);
        CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash);

        DROP INDEX IF EXISTS idx_index_runs_started_at;
        DROP INDEX IF EXISTS idx_refresh_tokens_expires_at;
        DROP INDEX IF EXISTS idx_edges_type_target;
        DROP INDEX IF EXISTS idx_nodes_normalized_route_trgm;
        """
    )

    op.execute("DROP TABLE IF EXISTS source_blobs;")
    op.execute(
        """
        ALTER TABLE repositories
            DROP COLUMN IF EXISTS endpoint_count,
            DROP COLUMN IF EXISTS edge_count,
            DROP COLUMN IF EXISTS node_count;
        """
    )
