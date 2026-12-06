# RepoGraph

**RepoGraph** is a multi-repository architectural intelligence and blast-radius analysis platform. It parses Python, TypeScript/TSX, and JavaScript/JSX repositories with Tree-sitter, stitches cross-repository HTTP/REST contracts (`fetch`, `axios`, typed clients ↔ FastAPI, Flask, Express routes) in PostgreSQL 16, and provides an interactive Cytoscape.js explorer with synchronized syntax-highlighted source inspection and AI-assisted PR impact briefs.

---

## System Architecture

```text
+-----------------------------------------------------------------------+
|                        React + TypeScript Client                      |
|  [Fuzzy Search]  [Cytoscape.js Graph Canvas]  [Code & AI Drawer]      |
+-----------------------------------+-----------------------------------+
                                    | REST / JSON
+-----------------------------------v-----------------------------------+
|                           FastAPI Gateway                             |
|  /repos   /symbols   /graph/blast-radius   /diagnostics   /ai/brief   |
+-----------------+-----------------------------------+-----------------+
                  | Enqueue Job                       | Frontier BFS / CTE
+-----------------v-----------------+ +---------------v-----------------+
|      Redis + Celery Workers       | |     PostgreSQL 16 Database      |
|  1. Git Clone / Diff Fetcher      | |  - repositories & index_runs    |
|  2. Tree-sitter AST Parser        | |  - graph_nodes (GIN pg_trgm)    |
|  3. Cross-Repo Contract Linker    | |  - graph_edges (Adjacency)      |
+-----------------------------------+ +---------------------------------+
```

---

## Quickstart (Docker Compose)

1. Boot PostgreSQL 16, Redis 7, FastAPI API, Celery Worker, and React Frontend:

```bash
docker compose up -d --build
```

2. Seed the demo multi-repo microservices (`billing-api` + `web-portal`):

```bash
python3 scripts/seed_demo.py
```

3. Open the UI at `http://localhost:3000` (API docs available at `http://localhost:8000/docs`).

---

## REST API Summary

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/repos` | Register a repository and enqueue an initial indexing job |
| `GET` | `/api/v1/repos` | List repositories with node/edge/endpoint counts and status |
| `GET` | `/api/v1/repos/{repo_id}/runs` | List indexing run history for a repository |
| `POST` | `/api/v1/repos/{repo_id}/reindex` | Trigger an incremental or full re-index |
| `DELETE` | `/api/v1/repos/{repo_id}` | Remove a repository and cascade-delete its graph |
| `GET` | `/api/v1/symbols/search` | Fuzzy `pg_trgm` symbol search (`q`, `repo_id`, `type`) |
| `GET` | `/api/v1/symbols/{node_id}/source` | Read disk-backed source snippet & caller/callee metrics |
| `GET` | `/api/v1/graph/blast-radius` | N-hop (`1..6`) upstream/downstream/bidirectional traversal |
| `GET` | `/api/v1/graph/shortest-path` | Shortest directed dependency chain between two symbols |
| `GET` | `/api/v1/graph/overview` | Initial multi-repo architecture overview subgraph |
| `GET` | `/api/v1/diagnostics/orphans` | Uncalled backend endpoints and dead internal functions |
| `GET` | `/api/v1/diagnostics/cycles` | Strongly connected component cycles across files |
| `GET` | `/api/v1/diagnostics/bridges` | Cross-repository `CALLS_API` contract edges |
| `POST` | `/api/v1/ai/impact-brief` | Generate structured breaking-change risk & PR checklist |
| `POST` | `/api/v1/webhooks/github` | GitHub `push` & `pull_request` incremental sync trigger |
| `POST` | `/api/v1/webhooks/gitlab` | GitLab `Push Hook` & `Merge Request Hook` sync trigger |

---

## Running Tests Locally

Start Postgres & Redis (e.g. via `docker compose up -d postgres redis`) and run:

```bash
cd backend
pytest -v
```
