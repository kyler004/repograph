---
name: graph-queries
description: PostgreSQL 16 graph traversal, frontier-deduplicated BFS, and indexing rules to achieve sub-50ms 6-hop blast-radius queries.
---

# RepoGraph PostgreSQL 16 Graph Query Rules

## 1. Schema & Index Invariants
- `graph_edges` MUST enforce `UNIQUE NULLS NOT DISTINCT (source_node_id, target_node_id, edge_type, call_site_line)` so edges with `NULL` `call_site_line` deduplicate reliably.
- Maintain covering composite indexes in both traversal directions:
  - `idx_edges_source_target ON graph_edges (source_node_id, target_node_id)`
  - `idx_edges_target_source ON graph_edges (target_node_id, source_node_id)`
- Maintain `pg_trgm` GIN indexes (`idx_nodes_name_trgm`, `idx_nodes_qname_trgm`) for sub-10ms fuzzy symbol search and partial index `idx_nodes_normalized_route` for contract matching.

## 2. Blast-Radius Traversal SLA (`< 50ms` at 6 hops on 25k nodes / 100k edges)
- Never run unpruned `UNION ALL` recursive CTEs at depth 6 on dense/diamond graphs (exponential path blowup even with `NOT (id = ANY(path))`).
- Use **frontier-deduplicated BFS** (via PL/pgSQL `get_blast_radius(p_target_id, p_direction, p_max_depth)` with `EXCEPT` against `v_visited` and index-only edge lookups) so every node is expanded at most once at its true minimum hop distance.
- Bound `max_depth` strictly to `1..6` and cap returned nodes (`max_nodes`, default `250`, ordered by `depth ASC`) so frontend graph rendering stays responsive.
- Always compute induced subgraph edges in a single indexed join over the discovered node UUID array.
