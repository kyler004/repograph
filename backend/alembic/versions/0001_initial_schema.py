"""Initial RepoGraph schema, indexes, and BFS blast-radius function.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-06 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pg_trgm";')

    op.execute(
        """
        CREATE TABLE repositories (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            name VARCHAR(255) NOT NULL UNIQUE,
            git_url TEXT NOT NULL,
            default_branch VARCHAR(100) NOT NULL DEFAULT 'main',
            auth_token TEXT,
            webhook_secret TEXT,
            last_indexed_commit VARCHAR(40),
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE index_runs (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            repo_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
            trigger VARCHAR(32) NOT NULL DEFAULT 'initial',
            commit_sha VARCHAR(40),
            status VARCHAR(32) NOT NULL DEFAULT 'queued',
            files_scanned INT NOT NULL DEFAULT 0,
            files_changed INT NOT NULL DEFAULT 0,
            nodes_upserted INT NOT NULL DEFAULT 0,
            edges_created INT NOT NULL DEFAULT 0,
            error_message TEXT,
            started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            finished_at TIMESTAMPTZ
        );
        CREATE INDEX idx_index_runs_repo_started ON index_runs(repo_id, started_at DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE graph_nodes (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            repo_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
            node_type VARCHAR(32) NOT NULL,
            name VARCHAR(255) NOT NULL,
            qualified_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            language VARCHAR(32) NOT NULL,
            start_line INT NOT NULL,
            end_line INT NOT NULL,
            signature TEXT,
            normalized_route VARCHAR(255),
            blob_sha VARCHAR(40) NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            CONSTRAINT uq_graph_nodes_repo_qname UNIQUE (repo_id, qualified_name)
        );
        CREATE INDEX idx_nodes_repo_id ON graph_nodes(repo_id);
        CREATE INDEX idx_nodes_repo_file ON graph_nodes(repo_id, file_path);
        CREATE INDEX idx_nodes_type ON graph_nodes(node_type);
        CREATE INDEX idx_nodes_normalized_route ON graph_nodes(normalized_route) WHERE normalized_route IS NOT NULL;
        CREATE INDEX idx_nodes_name_trgm ON graph_nodes USING GIN (name gin_trgm_ops);
        CREATE INDEX idx_nodes_qname_trgm ON graph_nodes USING GIN (qualified_name gin_trgm_ops);
        """
    )

    op.execute(
        """
        CREATE TABLE graph_edges (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            source_node_id UUID NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
            target_node_id UUID NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
            edge_type VARCHAR(32) NOT NULL,
            is_cross_repo BOOLEAN NOT NULL DEFAULT FALSE,
            call_site_line INT,
            confidence NUMERIC(3, 2) NOT NULL DEFAULT 1.00,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            CONSTRAINT uq_graph_edges_src_tgt_type_line
                UNIQUE NULLS NOT DISTINCT (source_node_id, target_node_id, edge_type, call_site_line)
        );
        CREATE INDEX idx_edges_source ON graph_edges(source_node_id);
        CREATE INDEX idx_edges_target ON graph_edges(target_node_id);
        CREATE INDEX idx_edges_source_target ON graph_edges(source_node_id, target_node_id);
        CREATE INDEX idx_edges_target_source ON graph_edges(target_node_id, source_node_id);
        CREATE INDEX idx_edges_cross_repo ON graph_edges(is_cross_repo) WHERE is_cross_repo = TRUE;
        CREATE INDEX idx_edges_type ON graph_edges(edge_type);
        """
    )

    op.execute(
        """
        CREATE TABLE unresolved_references (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            repo_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
            source_node_id UUID NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
            ref_type VARCHAR(32) NOT NULL,
            raw_target TEXT NOT NULL,
            http_method VARCHAR(16),
            normalized_route VARCHAR(255),
            call_site_line INT,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb
        );
        CREATE INDEX idx_unresolved_repo ON unresolved_references(repo_id, ref_type);
        CREATE INDEX idx_unresolved_source ON unresolved_references(source_node_id);
        CREATE INDEX idx_unresolved_http_route ON unresolved_references(normalized_route) WHERE ref_type = 'HTTP_CALL';
        """
    )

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


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS get_blast_radius(UUID, TEXT, INT, INT);")
    op.execute("DROP TABLE IF EXISTS unresolved_references;")
    op.execute("DROP TABLE IF EXISTS graph_edges;")
    op.execute("DROP TABLE IF EXISTS graph_nodes;")
    op.execute("DROP TABLE IF EXISTS index_runs;")
    op.execute("DROP TABLE IF EXISTS repositories;")
