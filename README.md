# RepoGraph

**RepoGraph** is a multi-repository architectural intelligence and blast-radius analysis platform. It parses Python, TypeScript/TSX, and JavaScript/JSX repositories with Tree-sitter, stitches cross-repository HTTP/REST contracts (`fetch`, `axios`, typed clients ↔ FastAPI, Flask, Express routes) in PostgreSQL 16, and provides an interactive Cytoscape.js explorer with synchronized syntax-highlighted source inspection and AI-assisted PR impact briefs.

---

## System Architecture

```text
+-----------------------------------------------------------------------+
|                        React + TypeScript Client                      |
|  [Auth & API Keys] [Fuzzy Search] [Cytoscape Canvas] [Code/AI Drawer] |
+-----------------------------------+-----------------------------------+
                                    | REST / JSON (JWT + HttpOnly Cookie)
+-----------------------------------v-----------------------------------+
|                           FastAPI Gateway                             |
|  /auth  /api-keys  /users  /repos  /symbols  /graph  /diagnostics /ai |
+-----------------+-----------------------------------+-----------------+
                  | Enqueue Job                       | Frontier BFS / CTE
+-----------------v-----------------+ +---------------v-----------------+
|      Redis + Celery Workers       | |     PostgreSQL 16 Database      |
|  1. Git Clone / Diff Fetcher      | |  - users, refresh_tokens, keys  |
|  2. Tree-sitter AST Parser        | |  - repositories & index_runs    |
|  3. Cross-Repo Contract Linker    | |  - graph_nodes & graph_edges    |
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

*(On first run, `seed_demo.py` initializes the first admin account `admin@repograph.local` / `RepoGraphAdmin123!`, or you can complete setup directly in the web UI.)*

3. Open the UI at `http://localhost:3000` (API docs available at `http://localhost:8000/docs`).

---

## Authentication, RBAC & API Keys

RepoGraph enforces authentication across all workspace and graph endpoints using:
- **Email/Password + JWT Sessions:** Argon2id password hashing, 15-minute HS256 bearer access tokens kept in memory on the client, and 7-day `HttpOnly` rotating refresh cookies with reuse/family revocation.
- **Role-Based Access Control (`admin` | `viewer`):**
  - `admin`: Register/reindex/delete repositories, manage users (`/api/v1/users`), and mint `admin`-scoped API keys.
  - `viewer`: Read repositories, search symbols, inspect source snippets, explore blast-radius subgraphs, run diagnostics, and generate AI impact briefs.
- **Personal API Keys (`rg_...`):** Manage keys under **Account → API Keys** (`/api/v1/api-keys`). Authenticate CI/automation requests with `X-API-Key: rg_...` or `Authorization: Bearer rg_...`.
- **At-Rest Secret Encryption & Git Reliability:** Repository `auth_token` and `webhook_secret` values are Fernet-encrypted (`enc:v1:...`) in PostgreSQL. Private Git credentials are passed only via origin-scoped ephemeral `http.<origin>/.extraHeader` environment variables with automatic error/log redaction, repository URLs undergo SSRF and canonical uniqueness checks, incoming webhooks are rejected (`403`) unless a `webhook_secret` is configured on the repository, and concurrent syncs serialize per repository using shallow single-branch clones (`--depth=1`) with scoped `CALLS_API` contract stitching.

### Key Security & Reliability Environment Variables

| Variable | Default (Dev) | Notes |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Set to `production` to enforce non-default secrets and disable `file://` URLs |
| `JWT_SECRET_KEY` | dev fallback | Required `>= 32` chars in production (must match on `api` & `worker`) |
| `SECRET_ENCRYPTION_KEY` | derived in dev | Valid 32-byte urlsafe base64 Fernet key required in production (`api` & `worker`) |
| `ALLOW_LOCAL_GIT_URLS` | `false` (`true` in compose) | Allow `file://` repository URLs in dev/test; forbidden in production |
| `ALLOW_PRIVATE_GIT_HOSTS` | `false` | Allow `http://` and private/loopback hosts (metadata `169.254.0.0/16` always blocked) |
| `WEBHOOK_MAX_PAYLOAD_BYTES` | `5242880` | Maximum allowed GitHub/GitLab webhook payload size in bytes (5 MB) |
| `GIT_COMMAND_TIMEOUT_SECONDS` | `120` | Subprocess timeout for Git fetch/checkout/ls-files operations |
| `INDEX_TASK_SOFT_TIME_LIMIT_SECONDS` | `300` | Celery soft time limit for `repograph.index_repository` tasks |
| `INDEX_TASK_TIME_LIMIT_SECONDS` | `360` | Celery hard time limit for `repograph.index_repository` tasks |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Explicit allowed origins for credentialed requests |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS in production |
| `ALLOW_SELF_REGISTRATION` | `false` | Set `true` to allow public `viewer` signup |
| `BOOTSTRAP_ADMIN_EMAIL` | unset | Optional zero-touch initial admin email |
| `BOOTSTRAP_ADMIN_PASSWORD` | unset | Optional zero-touch initial admin password |

### AI Impact Brief Configuration

RepoGraph generates PR impact briefs (`POST /api/v1/ai/impact-brief`) via Gemini/OpenAI or a deterministic graph-rubric fallback. Phase 1 hardening enforces:
- **Credential & URL Safety:** Gemini credentials are sent strictly via the `x-goog-api-key` header (never query strings), model names are regex-validated against path/query injection, and provider errors/logs automatically scrub API keys, headers, and query parameters.
- **Structured Outputs & Atomic Fallback:** Gemini (`responseSchema`) and OpenAI (`json_schema`, `strict: true`) outputs are validated against strict Pydantic schemas inside the fallback boundary so malformed responses degrade atomically to `source_mode: "heuristic"` without partial field mixing or HTTP 500s.
- **Pool Isolation, Rate Limiting & Caching:** Database sessions are closed before external AI/Redis calls, per-user requests are rate-limited via atomic Redis Lua windows (`429` + `Retry-After`), concurrent LLM calls are semaphore-bounded, and LLM responses are cached in Redis keyed by repository commit fingerprint.

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `AI_PROVIDER` | `auto` | Provider mode (`auto` tries Gemini then OpenAI; or `gemini`, `openai`, `heuristic`) |
| `GEMINI_API_KEY` | unset | Google Gemini API key (sent via `x-goog-api-key` header) |
| `GEMINI_MODEL` | spec / `gemini-2.5-flash` | Overrides the model declared in `impact-analyst.md` |
| `OPENAI_API_KEY` | unset | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI chat model identifier |
| `AI_TIMEOUT_SECONDS` | `20.0` | Upstream LLM request timeout (`1.0..120.0` seconds) |
| `AI_RATE_LIMIT_PER_MINUTE` | `20` | Per-user rolling 60-second request cap (`1..1000`) |
| `AI_MAX_CONCURRENT_REQUESTS` | `10` | Max concurrent in-flight LLM requests (`1..100`) |
| `AI_CACHE_TTL_SECONDS` | `900` | Commit-aware LLM response cache TTL in seconds (`0` disables caching) |
| `ANTIGRAVITY_DIR` | `/app/.antigravity` | Directory containing `subagents/impact-analyst.md` |

---

## REST API Summary

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/auth/status` | Public | Check whether initial admin setup is required |
| `POST` | `/api/v1/auth/setup` | Public (1st user) | Create initial `admin` user and start session |
| `POST` | `/api/v1/auth/login` | Public | Sign in with email/password |
| `POST` | `/api/v1/auth/refresh` | Public (cookie) | Rotate `HttpOnly` refresh token and issue new JWT |
| `POST` | `/api/v1/auth/logout` | Public (cookie) | Revoke refresh token family and clear cookie |
| `GET` | `/api/v1/auth/me` | Authenticated | Current user profile & effective role |
| `POST` | `/api/v1/auth/change-password` | Authenticated | Change password and revoke active refresh sessions |
| `GET/POST/DELETE` | `/api/v1/api-keys` | Authenticated | List, create (`rg_...`), or revoke personal API keys |
| `GET/POST/PATCH/DELETE` | `/api/v1/users` | `admin` | Manage workspace users and roles |
| `POST` | `/api/v1/repos` | `admin` | Register a repository and enqueue indexing |
| `GET` | `/api/v1/repos` | Authenticated | List repositories with aggregated counts and credential-status flags (`has_auth_token`, `has_webhook_secret`) |
| `PATCH` | `/api/v1/repos/{repo_id}` | `admin` | Update repository metadata, rotate/clear credentials, and optionally re-index |
| `GET` | `/api/v1/repos/{repo_id}/runs` | Authenticated | List indexing run history |
| `POST` | `/api/v1/repos/{repo_id}/reindex` | `admin` | Trigger incremental or full re-index |
| `DELETE` | `/api/v1/repos/{repo_id}` | `admin` | Remove repository and cascade-delete graph |
| `GET` | `/api/v1/symbols/search` | Authenticated | Fuzzy `pg_trgm` symbol search |
| `GET` | `/api/v1/symbols/{node_id}/source` | Authenticated | Disk-backed source snippet, caller/callee metrics, and remote provider deep link (`source_url`) |
| `GET` | `/api/v1/graph/blast-radius` | Authenticated | N-hop (`1..6`) traversal |
| `GET` | `/api/v1/graph/shortest-path` | Authenticated | Shortest directed path between symbols |
| `GET` | `/api/v1/graph/overview` | Authenticated | Multi-repo architecture overview subgraph |
| `GET` | `/api/v1/diagnostics/*` | Authenticated | Orphans, cycles, and cross-repo bridges |
| `POST` | `/api/v1/ai/impact-brief` | Authenticated | Breaking-change severity & PR migration checklist |
| `POST` | `/api/v1/webhooks/github` | HMAC-SHA256 | GitHub `push` (`default_branch`, JSON or form-encoded) & merged `pull_request` incremental sync |
| `POST` | `/api/v1/webhooks/gitlab` | `X-Gitlab-Token` | GitLab `Push Hook` (`default_branch`) & merged `Merge Request Hook` sync |

---

## Running Tests Locally

Start Postgres & Redis (e.g. via `docker compose up -d postgres redis`) and run:

```bash
cd backend
pytest -v
```
