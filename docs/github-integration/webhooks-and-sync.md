# GitHub Webhooks & Sync Pipeline

End-to-end reference for configuring GitHub webhooks against **RepoGraph**, verifying deliveries, and operating the asynchronous Celery indexing pipeline (`backend/app/api/v1/webhooks.py`, `backend/app/services/repo_service.py`, `backend/app/indexer/tasks.py`, `backend/app/indexer/pipeline.py`).

For repository registration, PAT authentication, and URL/SSRF rules, see [`overview.md`](./overview.md).

---

## 1. Configuring a GitHub Webhook

1. Ensure the repository is already registered in RepoGraph with a non-empty **Webhook Secret** (`webhook_secret`). Webhooks are rejected with `403 Forbidden` if no secret is stored on the repository.
2. Open **Repo Details → Settings & Credentials** in RepoGraph and copy the **GITHUB** receiver URL:
   ```text
   https://<your-repograph-host>/api/v1/webhooks/github
   ```
3. In GitHub, go to **Repository → Settings → Webhooks → Add webhook**:
   - **Payload URL:** `https://<your-repograph-host>/api/v1/webhooks/github`
   - **Content type:** `application/json` (`application/x-www-form-urlencoded` with a `payload` field is also accepted)
   - **Secret:** exact same value configured as `webhook_secret` in RepoGraph
   - **Which events:** Select **Just the push event** or **Let me select individual events** and enable **Pushes** and **Pull requests**
   - **Active:** checked
4. GitHub immediately sends a `ping` event; RepoGraph validates the signature and replies `202 Accepted` with `{"status": "pong", "repo_id": "..."}`.

---

## 2. Receiver Contract (`POST /api/v1/webhooks/github`)

### Headers & Limits

| Check | Requirement | Failure Status |
| :--- | :--- | :--- |
| Rate limit | `WEBHOOK_RATE_LIMIT_PER_MINUTE` per client IP (default `120`/min) | `429 Too Many Requests` + `Retry-After` |
| Event header | `X-GitHub-Event` present and non-empty | `400 Bad Request` |
| Signature header | `X-Hub-Signature-256` present and starts with `sha256=` | `401 Unauthorized` |
| Payload size | Streamed body read capped at `WEBHOOK_MAX_PAYLOAD_BYTES` (default `5,242,880` bytes / 5 MB; Nginx sets `client_max_body_size 6m`) | `400` (bad `Content-Length`) / `413 Content Too Large` |
| Payload format | Valid JSON object (raw body or `payload` form field) | `400 Bad Request` |
| Repository match | Any of `repository.{clone_url, html_url, ssh_url, git_url}` canonicalizes to a registered `repositories.canonical_git_url` | `202` `{"status": "ignored", "reason": "repository_not_registered"}` |
| Secret configured | Decrypted `repo.webhook_secret` is non-empty (`500` if decryption fails) | `403 Forbidden` |
| HMAC verification | Constant-time `hmac.compare_digest("sha256=" + HMAC_SHA256(secret, raw_body), x_hub_signature_256)` | `401 Unauthorized` |

### Event Filtering Rules

After signature verification succeeds:

| `X-GitHub-Event` | Condition | Response (`202 Accepted`) |
| :--- | :--- | :--- |
| `ping` | Always | `{"status": "pong", "repo_id": "<uuid>"}` |
| `push` | `deleted === true` or `after == "0"*40` | `{"status": "ignored", "reason": "branch_deleted"}` |
| `push` | `ref` present and `!= refs/heads/<default_branch>` | `{"status": "ignored", "reason": "non_default_branch", "ref": "<ref>"}` |
| `push` | Default branch push | Enqueues incremental sync → `{"status": "queued", "repo_id": "...", "run_id": "..."}` |
| `pull_request` | `action == "closed"` AND `pull_request.merged === true` AND `pull_request.base.ref == <default_branch>` | Enqueues incremental sync → `{"status": "queued", "repo_id": "...", "run_id": "..."}` |
| `pull_request` | Any other PR action, unmerged close, or non-default base branch | `{"status": "ignored", "reason": "pull_request_not_merged_to_default_branch"}` |
| Any other event | Always | `{"status": "ignored", "event": "<event>"}` |

> Tip: For the same repository, `webhook_secret` also protects `POST /api/v1/webhooks/gitlab` (using `X-Gitlab-Event` and constant-time `X-Gitlab-Token` verification for `Push Hook` and merged `Merge Request Hook`).

---

## 3. Queuing & Coalescing (`enqueue_index_run`)

When a webhook passes validation, `webhooks.py` calls `enqueue_index_run(..., trigger="webhook", force_full=False, mark_indexing=True, refresh_after_dispatch=False)`.

- **Run coalescing:** For incremental runs (`force_full=False`) when `CELERY_TASK_ALWAYS_EAGER` is `false`, if an `IndexRun` with `status == "queued"` already exists for the repository, RepoGraph returns that existing run instead of flooding Redis with duplicate jobs during rapid push bursts.
- **Broker outage handling:** If dispatching `index_repository_task.delay(...)` fails, the `IndexRun` and `Repository` rows are updated to `failed` with a truncated error message and the endpoint returns `503 Service Unavailable`.

---

## 4. Worker Sync & Indexing Pipeline

### Dual-Layer Concurrency Control

Two locks serialize syncs per repository across distributed Celery workers (`backend/app/indexer/tasks.py` and `pipeline.py`):

1. **Non-blocking Redis lock:** `repograph:lock:repo:{repo_id}` with TTL `INDEX_TASK_TIME_LIMIT_SECONDS + 30`. Released safely via a token-checked Lua script (`_UNLOCK_LUA`). If another worker already holds the lock, the task raises `self.retry(countdown=5)` (up to `max_retries=6`). If Redis is unavailable, it falls back gracefully to the DB advisory lock.
2. **PostgreSQL session advisory lock:** `pg_advisory_lock(101, key)` acquired on a separate `AUTOCOMMIT` connection using a signed 32-bit key derived from SHA-256 of `repo_id.bytes`.

### Transaction & Execution Stages (`index_repository`)

1. **Prepare run (`_prepare_index_run`):** Marks `repository.status = "indexing"`, clears `last_error`, sets `run.status = "running"`, and commits.
2. **Load snapshot & release DB transaction (`_load_repo_snapshot`):** Reads metadata and decrypts `auth_token`, then calls `session.rollback()` **before** blocking on network Git operations so idle DB connections aren't held open.
3. **Shallow Git sync (`GitWorkspaceManager.sync`):**
   - Re-validates branch name and DNS/SSRF rules (`validate_git_url_network`).
   - Clones (`depth=1, single_branch=True`) or fetches (`+refs/heads/<branch>:refs/remotes/origin/<branch>`, `depth=1`, `prune=True`) into `REPO_STORAGE_DIR/<repo_id>`.
   - Checks out the default branch with `kill_after_timeout=GIT_COMMAND_TIMEOUT_SECONDS` (`120s` default) and records `HEAD` `commit_sha`.
4. **File discovery (`discover_files`):** Runs `git ls-files -s -z`, keeping only regular file modes (`100644`, `100755`), supported extensions (`.py`, `.ts`, `.tsx`, `.js`, `.jsx`), non-ignored directories, and non-symlink paths contained inside the repo root.
5. **Commit/blob deduplication (`_compute_file_diff`):**
   - Compares current `blob_sha` values against existing `file` nodes.
   - If `last_indexed_commit == commit_sha` and no files changed/removed (and `force_full=False`), marks the run `succeeded` with `files_changed=0` immediately.
   - Deletes stale `graph_nodes` and `source_blobs` in chunks of `1000`.
6. **Pass 1 — AST & compressed blobs (`_upsert_parsed_files`):** Skips files larger than `INDEX_MAX_FILE_BYTES` (`512 KB` default), parses with Tree-sitter, and stores zlib-compressed `source_blobs` in PostgreSQL so stateless API replicas can serve symbol source snippets without mounting Git volumes.
7. **Pass 2 — Intra-repo resolution:** Materializes `IMPORTS`, `INHERITS`, and `CALLS` edges (`resolve_intra_repo_references`).
8. **Pass 3 — Cross-repo contract stitching:** Links HTTP client calls to matching backend `api_endpoint` routes (`stitch_cross_repo_contracts`).
9. **Finalize & failure handling:** Updates denormalized repository counts, `last_indexed_commit`, `status="ready"`, and `IndexRun` metrics. On `SoftTimeLimitExceeded` or any exception, `_record_index_failure()` rolls back, redacts any secret text, records the error (up to `2000` chars), and marks both rows `failed`.

### Celery Beat Maintenance Tasks (`backend/app/core/celery_app.py`)

| Task | Schedule | Purpose |
| :--- | :--- | :--- |
| `repograph.reap_stale_index_runs` | Every `300s` (5 min) | Fails `running`/`queued` runs older than `INDEX_TASK_TIME_LIMIT_SECONDS + STALE_RUN_GRACE_SECONDS` so repositories never remain stuck in `indexing` |
| `repograph.prune_expired_records` | Every `21600s` (6 hr) | Deletes expired `refresh_tokens` past `REFRESH_TOKEN_RETENTION_DAYS` and old `index_runs` past `INDEX_RUN_RETENTION_DAYS` (preserving `INDEX_RUN_KEEP_MIN_PER_REPO` per repo) |

---

## 5. Relevant Environment Variables

| Variable | Default | Notes |
| :--- | :--- | :--- |
| `SECRET_ENCRYPTION_KEY` | dev derived | Must match across `api`, `worker`, and `beat`; required valid Fernet key in production |
| `ALLOW_LOCAL_GIT_URLS` | `false` (`true` in compose) | Permits `file://` URLs in dev/test; forbidden when `APP_ENV=production` |
| `ALLOW_PRIVATE_GIT_HOSTS` | `false` | Permits `http://` & private hosts in non-prod (link-local/metadata always blocked) |
| `REPO_STORAGE_DIR` | `/var/data/repograph/repos` | Worker scratch directory for shallow clones |
| `WEBHOOK_MAX_PAYLOAD_BYTES` | `5242880` | Max webhook body size (5 MB); keep below Nginx `client_max_body_size` (`6m`) |
| `WEBHOOK_RATE_LIMIT_PER_MINUTE` | `120` | Per-IP 60-second limit on `/api/v1/webhooks/*` |
| `GIT_COMMAND_TIMEOUT_SECONDS` | `120` | Subprocess timeout for clone/fetch/checkout/`ls-files` |
| `INDEX_TASK_SOFT_TIME_LIMIT_SECONDS` | `300` | Celery soft time limit |
| `INDEX_TASK_TIME_LIMIT_SECONDS` | `360` | Celery hard time limit |
| `INDEX_MAX_FILE_BYTES` | `524288` | Max file size stored in `source_blobs` and parsed (`512 KB`) |
| `STALE_RUN_GRACE_SECONDS` | `60` | Extra grace window before Beat reaps stalled runs |

---

## 6. Local Verification & Troubleshooting

### Testing Webhooks Locally with `curl`

```bash
SECRET="your_hmac_shared_secret"
BODY='{"ref":"refs/heads/main","after":"1111111111111111111111111111111111111111","repository":{"clone_url":"https://github.com/org/billing-api.git"}}'
SIG="sha256=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SECRET" -hex | awk '{print $2}')"

curl -i -X POST http://localhost:3000/api/v1/webhooks/github \
  -H "Content-Type: application/json" \
  -H "X-GitHub-Event: push" \
  -H "X-Hub-Signature-256: $SIG" \
  -d "$BODY"
```

Relevant backend test suites: `test_security_phase1.py`, `test_reliability_phase2.py`, `test_scalability_mvp.py`, and `test_api_endpoints.py`.

### Common Issues

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `403 Webhooks are disabled for this repository` | No `webhook_secret` configured on the repo | Set `webhook_secret` in **Repo Details → Settings & Credentials** |
| `401 Invalid webhook signature` | Secret mismatch or proxy modified raw body bytes | Re-enter the exact same secret in GitHub and RepoGraph; ensure proxies forward raw body unaltered |
| `202 {"status":"ignored","reason":"repository_not_registered"}` | Webhook URL doesn't match `canonical_git_url` | Check `git_url` in RepoGraph matches GitHub's `org/repo` (case-insensitive, `.git` optional) |
| `413 Content Too Large` | Push webhook payload exceeded 5 MB (or 6 MB Nginx limit) | Check large commit batches; raise both `WEBHOOK_MAX_PAYLOAD_BYTES` and `client_max_body_size` if needed |
| `500 Stored webhook secret could not be decrypted` | `SECRET_ENCRYPTION_KEY` changed or differs across containers | Ensure identical `SECRET_ENCRYPTION_KEY` on `api`, `worker`, and `beat`, or re-save the secret |
| `422 Disallowed git_url host IP` / `Plaintext http://` | SSRF or production policy rejected URL | Use `https://` with a public host (metadata `169.254.0.0/16` is always blocked) |
| Private clone fails with auth error | Missing/expired PAT or insufficient scope | Rotate `auth_token` in **Settings & Credentials** with read-only `Contents` permission |
