# RepoGraph

**RepoGraph** is a multi-repository architectural intelligence and blast-radius analysis platform. It parses Python, TypeScript/TSX, and JavaScript/JSX repositories with Tree-sitter, stitches cross-repository HTTP/REST contracts (`fetch`, `axios`, typed clients ↔ FastAPI, Flask, Express routes) in PostgreSQL 16, and provides an interactive Cytoscape.js explorer with synchronized syntax-highlighted source inspection and AI-assisted PR impact briefs.

---

## System Architecture

```text
+-----------------------------------------------------------------------+
|                        React + TypeScript Client                      |
|  [Auth & Cross-Tab Refresh] [Search] [Cytoscape Canvas] [Code/AI]     |
+-----------------------------------+-----------------------------------+
                                    | HTTP / REST (Nginx Dynamic DNS LB)
+-----------------------------------v-----------------------------------+
|                   Nginx Reverse Proxy & Load Balancer                 |
|        gzip · 6MB upload cap · 127.0.0.11 DNS · X-Served-By           |
+-----------------------------------+-----------------------------------+
                                    |
        +---------------------------+---------------------------+
        v                                                       v
+-------------------------------+       +-------------------------------+
|   Stateless FastAPI API × N   |       |   Stateless FastAPI API × N   |
|  Uvicorn workers · Rate limit |       |  Health probes · /api/v1/*    |
+---------------+---------------+       +---------------+---------------+
                | Enqueue Job (Redis)                   | Frontier BFS / Blobs
+---------------v---------------+       +---------------v---------------+
|   Redis + Celery Workers × N  |       |     PostgreSQL 16 Database    |
|  + 1 Celery Beat Scheduler    |       |  - users, tokens, keys        |
|  1. Ephemeral Shallow Clone   |       |  - repositories & counts      |
|  2. Tree-sitter AST + Blobs   |       |  - graph_nodes & graph_edges  |
|  3. O(C+E) Contract Linker    |       |  - source_blobs (zlib)        |
+-------------------------------+       +-------------------------------+
```

---

## Quickstart (Docker Compose)

1. Boot PostgreSQL 16, Redis 7, one-shot `migrate`, stateless FastAPI API, Celery Worker, Celery Beat, and Nginx-served React Frontend:

```bash
docker compose up -d --build
```

To run the **multi-replica scaled topology** (2 stateless API replicas, 2 Celery workers, 1 Beat scheduler behind Nginx dynamic DNS load balancing on port `3000`):

```bash
docker compose -f docker-compose.yml -f docker-compose.scale.yml up -d --build
```

2. Seed the demo multi-repo microservices (`billing-api` + `web-portal`):

```bash
python3 scripts/seed_demo.py
```

*(On first run, `seed_demo.py` initializes the first admin account `admin@repograph.local` / `RepoGraphAdmin123!`, or you can complete setup directly in the web UI.)*

3. Open the UI at `http://localhost:3000` (API docs available in development at `http://localhost:8000/docs`, or verify readiness at `http://localhost:3000/health/ready`).

---

## Authentication, RBAC & API Keys

RepoGraph enforces authentication across all workspace and graph endpoints using:
- **Email/Password + JWT Sessions:** Argon2id password hashing (offloaded to worker threads), 15-minute HS256 bearer access tokens kept in memory with cross-tab `BroadcastChannel` + Web Lock refresh coordination, and 7-day `HttpOnly` rotating refresh cookies serialized with `FOR UPDATE` row locks.
- **Role-Based Access Control (`admin` | `viewer`):**
  - `admin`: Register/reindex/delete repositories, manage users (`/api/v1/users`), and mint `admin`-scoped API keys.
  - `viewer`: Read repositories, search symbols, inspect source snippets, explore blast-radius subgraphs, run diagnostics, and generate AI impact briefs.
- **Personal API Keys (`rg_...`):** Manage keys under **Account → API Keys** (`/api/v1/api-keys`). Authenticate CI/automation requests with `X-API-Key: rg_...` or `Authorization: Bearer rg_...` (`last_used_at` writes throttled via Redis `NX` keys).
- **At-Rest Secret Encryption & Git Reliability:** Repository `auth_token` and `webhook_secret` values are Fernet-encrypted (`enc:v1:...`) in PostgreSQL. Private Git credentials are passed only via origin-scoped ephemeral `http.<origin>/.extraHeader` environment variables with automatic error/log redaction, repository URLs undergo SSRF and canonical uniqueness checks, incoming webhooks are rejected (`403`) unless a `webhook_secret` is configured on the repository, concurrent syncs serialize via distributed Redis + PostgreSQL advisory locks, compressed `source_blobs` allow stateless API replicas with zero Git disk mounts, and Celery Beat reaps stalled runs and prunes expired tokens/run logs.

### Key Security, Scalability & Reliability Environment Variables

| Variable | Default (Dev) | Notes |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Set to `production` to enforce non-default secrets, `COOKIE_SECURE=true`, and disable `file://` URLs |
| `JWT_SECRET_KEY` | dev fallback | Required `>= 32` chars in production (must match on `api`, `worker`, `beat`) |
| `SECRET_ENCRYPTION_KEY` | derived in dev | Valid 32-byte urlsafe base64 Fernet key required in production (`api`, `worker`, `beat`) |
| `ALLOW_LOCAL_GIT_URLS` | `false` (`true` in compose) | Allow `file://` repository URLs in dev/test; forbidden in production |
| `ALLOW_PRIVATE_GIT_HOSTS` | `false` | Allow `http://` and private/loopback hosts (metadata `169.254.0.0/16` always blocked) |
| `WEBHOOK_MAX_PAYLOAD_BYTES` | `5242880` | Maximum allowed GitHub/GitLab webhook payload size in bytes (5 MB) |
| `GIT_COMMAND_TIMEOUT_SECONDS` | `120` | Subprocess timeout for Git clone/fetch/checkout/ls-files operations |
| `INDEX_TASK_SOFT_TIME_LIMIT_SECONDS` | `300` | Celery soft time limit for `repograph.index_repository` tasks |
| `INDEX_TASK_TIME_LIMIT_SECONDS` | `360` | Celery hard time limit for `repograph.index_repository` tasks |
| `INDEX_MAX_FILE_BYTES` | `524288` | Max source file size stored in `source_blobs` and AST-parsed (`512 KB`) |
| `STALE_RUN_GRACE_SECONDS` | `60` | Grace window past hard time limit before Celery Beat marks stalled runs `failed` |
| `REFRESH_TOKEN_RETENTION_DAYS` | `7` | Retention days past `expires_at` before Celery Beat prunes expired refresh tokens |
| `INDEX_RUN_RETENTION_DAYS` | `30` | Retention window for historical `index_runs` past `INDEX_RUN_KEEP_MIN_PER_REPO` |
| `INDEX_RUN_KEEP_MIN_PER_REPO` | `20` | Minimum recent `index_runs` preserved per repository during Beat pruning |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `10` | Per-worker SQLAlchemy async pool size & overflow |
| `SYNC_DB_POOL_SIZE` / `SYNC_DB_MAX_OVERFLOW` | `3` / `5` | Per-process SQLAlchemy sync pool size & overflow for Celery workers |
| `UVICORN_WORKERS` | `2` | Uvicorn worker processes per `api` replica |
| `FORWARDED_ALLOW_IPS` | RFC1918 + `127.0.0.1` | Trusted proxy CIDRs for `X-Forwarded-For` IP extraction |
| `ENABLE_API_DOCS` | unset (auto) | Explicitly enable/disable `/docs` & `/openapi.json` (auto-disabled in `production`) |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `30` | Per-IP 60-second limit for `/auth/setup`, `/register`, `/login`, `/refresh` |
| `WEBHOOK_RATE_LIMIT_PER_MINUTE` | `120` | Per-IP 60-second limit for GitHub/GitLab webhooks |
| `API_RATE_LIMIT_PER_MINUTE` | `300` | Per-user 60-second limit on graph, symbol, and diagnostics read APIs |
| `DIAGNOSTICS_CACHE_TTL_SECONDS` | `60` | Redis cache TTL for paginated diagnostics responses (`0` disables caching) |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Explicit allowed origins for credentialed requests |
| `COOKIE_SECURE` | `false` | Required `true` in production behind HTTPS |
| `ALLOW_SELF_REGISTRATION` | `false` | Set `true` to allow public `viewer` signup |
| `BOOTSTRAP_ADMIN_EMAIL` | unset | Optional zero-touch initial admin email |
| `BOOTSTRAP_ADMIN_PASSWORD` | unset | Optional zero-touch initial admin password |

### AI Impact Brief Configuration

RepoGraph generates PR impact briefs (`POST /api/v1/ai/impact-brief`) via Gemini/OpenAI or a deterministic graph-rubric fallback. Phase 1–5 hardening enforce:
- **Credential, Redirect & URL Safety:** Gemini credentials are sent strictly via the `x-goog-api-key` header (never query strings), model names are regex-validated against path/query injection, outbound LLM HTTP clients disable redirects (`follow_redirects=False`) with bounded connect timeouts, and provider errors/logs automatically scrub API keys, headers, and query parameters.
- **Structured Outputs, Rubric Floor & Bounded Payloads:** Gemini (`responseSchema`) and OpenAI (`json_schema`, `strict: true`) outputs share canonical schema validation against strict Pydantic models (including a 2,000-char per-risk cap), reject upstream responses above `1 MiB`, and enforce the deterministic severity rubric (`max_risk_level`) as a minimum floor against prompt-injection downgrades inside the atomic fallback boundary.
- **Pool Isolation, Rate Limiting & Caching:** Database sessions are closed before external AI/Redis calls, AI shares the core Redis pool and Lua rate-limit engine (`429` + `Retry-After`), open-circuit providers are fast-pathed before distributed Redis ZSET slot acquisition (`AI_MAX_CONCURRENT_REQUESTS`), identical concurrent briefs coalesce via cancellation-isolated singleflight deduplication with lazy prompt construction, LLM responses cache under `ai:brief:v2:` with explicit `cached`/`force_refresh` support, and Nginx isolates `/api/v1/ai/` with `proxy_next_upstream off` and a `180s` read timeout.
- **Bundled Prompt & Hardened Graph Context:** The Impact Analyst system prompt is bundled inside `backend/app/services/ai/prompts.py` (removing runtime `.antigravity` mount and `pyyaml` dependencies). LLM prompts include traversal direction/depth, target symbol location, induced dependency edges, and cross-repo contracts (`max_nodes=250` canvas parity) bounded by a post-escape 32KB budget (`PROMPT_MAX_CONTEXT_CHARS`), with inline signature, route, and `change_description` secret scrubbing (applied to heuristic fallbacks too), escaped `<untrusted_*>` delimiters, and `provider`/`model`/`truncated` response attribution.
- **Atomic Circuit Breakers, Telemetry & Operational API:** Upstream provider outages trip atomic Lua Redis-backed circuit breakers (`AI_CIRCUIT_BREAKER_THRESHOLD` / `AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS`) with automatic failover, structured JSON telemetry logs latency, token usage, and rubric flooring (`ai_impact_brief`), `GET /api/v1/ai/status` exposes live provider/cooldown TTL status (user rate-limited, zero secrets), and admins can clear open breakers early via rate-limited, audited `POST /api/v1/ai/circuit-breaker/reset` (`ai_circuit_breaker_reset`).

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `AI_PROVIDER` | `auto` | Provider mode (`auto` tries Gemini then OpenAI; or `gemini`, `openai`, `heuristic`) |
| `GEMINI_API_KEY` | unset | Google Gemini API key (sent via `x-goog-api-key` header) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Google Gemini model identifier (bundled prompt default) |
| `OPENAI_API_KEY` | unset | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI chat model identifier |
| `AI_TIMEOUT_SECONDS` | `20.0` | Upstream LLM request timeout (`1.0..120.0` seconds) |
| `AI_RATE_LIMIT_PER_MINUTE` | `20` | Per-user rolling 60-second request cap (`1..1000`) |
| `AI_MAX_CONCURRENT_REQUESTS` | `10` | Distributed concurrent in-flight LLM request cap (`1..100`) |
| `AI_CACHE_TTL_SECONDS` | `900` | Commit-aware LLM response cache TTL in seconds (`0` disables caching) |
| `AI_CIRCUIT_BREAKER_THRESHOLD` | `5` | Consecutive upstream provider errors before tripping circuit breaker (`0` disables) |
| `AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS` | `60` | Cooldown window before retrying a tripped AI provider (`5..3600` seconds) |

---

## REST API & Health Probes Summary

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health/live` | Public | Lightweight process liveness check (`200`, no external I/O) |
| `GET` | `/health/ready` | Public | Readiness check for PostgreSQL + pooled Redis (`200` ok, `503` degraded) |
| `GET` | `/health` | Public | Alias for `/health/ready` |
| `GET` | `/api/v1/auth/status` | Public | Check whether initial admin setup is required |
| `POST` | `/api/v1/auth/setup` | Public (1st user) | Create initial `admin` user and start session |
| `POST` | `/api/v1/auth/login` | Public | Sign in with email/password (`429` IP rate-limited) |
| `POST` | `/api/v1/auth/refresh` | Public (cookie) | Rotate `HttpOnly` refresh token (`FOR UPDATE`) and issue new JWT |
| `POST` | `/api/v1/auth/logout` | Public (cookie) | Revoke refresh token family and clear cookie |
| `GET` | `/api/v1/auth/me` | Authenticated | Current user profile & effective role |
| `POST` | `/api/v1/auth/change-password` | Authenticated | Change password and revoke active refresh sessions |
| `GET/POST/DELETE` | `/api/v1/api-keys` | Authenticated | List, create (`rg_...`), or revoke personal API keys |
| `GET/POST/PATCH/DELETE` | `/api/v1/users` | `admin` | Manage workspace users and roles |
| `POST` | `/api/v1/repos` | `admin` | Register a repository and enqueue indexing |
| `GET` | `/api/v1/repos` | Authenticated | List repositories in 1 query using denormalized counts and credential flags |
| `PATCH` | `/api/v1/repos/{repo_id}` | `admin` | Update repository metadata, rotate/clear credentials, and optionally re-index |
| `GET` | `/api/v1/repos/{repo_id}/runs` | Authenticated | List indexing run history |
| `POST` | `/api/v1/repos/{repo_id}/reindex` | `admin` | Trigger incremental or full re-index (`503` rollback on broker outage) |
| `DELETE` | `/api/v1/repos/{repo_id}` | `admin` | Remove repository and cascade-delete graph & blobs |
| `GET` | `/api/v1/symbols/search` | Authenticated | Fuzzy `pg_trgm` GIN-indexed symbol search |
| `GET` | `/api/v1/symbols/{node_id}/source` | Authenticated | Stateless compressed `source_blobs` snippet, aggregate caller/callee counts, and `source_url` |
| `GET` | `/api/v1/graph/blast-radius` | Authenticated | N-hop (`1..6`) traversal with deterministic cross-repo truncation |
| `GET` | `/api/v1/graph/shortest-path` | Authenticated | Server-side bounded BFS (`get_shortest_path_bfs`) between symbols |
| `GET` | `/api/v1/graph/overview` | Authenticated | Multi-repo architecture overview subgraph |
| `GET` | `/api/v1/diagnostics/*` | Authenticated | Paginated (`limit`/`offset`) & cached orphans, `JOIN`/Tarjan cycles, and cross-repo bridges |
| `GET` | `/api/v1/ai/status` | Authenticated | Active AI provider mode, models, circuit state/cooldown TTL, and configured limits |
| `POST` | `/api/v1/ai/impact-brief` | Authenticated | Breaking-change severity, `cached`/`force_refresh`, and PR migration checklist |
| `POST` | `/api/v1/ai/circuit-breaker/reset` | `admin` | Clear tripped AI provider circuit breakers early and return updated status |
| `POST` | `/api/v1/webhooks/github` | HMAC-SHA256 | GitHub `push` & merged `pull_request` sync with `queued` coalescing |
| `POST` | `/api/v1/webhooks/gitlab` | `X-Gitlab-Token` | GitLab `Push Hook` & merged `Merge Request Hook` sync with `queued` coalescing |

---

## Running Tests Locally

Start Postgres & Redis (e.g. via `docker compose up -d postgres redis`) and run:

```bash
cd backend
pytest -v
```
