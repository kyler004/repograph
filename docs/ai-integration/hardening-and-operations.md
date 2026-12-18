# AI Integration Hardening & Operations

Security controls, resilience mechanisms, configuration reference, proxy hardening, observability, and troubleshooting for **RepoGraph**'s AI Impact Brief subsystem.

See [`architecture.md`](./architecture.md) for the end-to-end request flow, API schemas, and provider design.

---

## 1. Environment Configuration

Configured in `backend/app/core/config.py` (and forwarded to the `api` container in `docker-compose.yml`):

| Variable | Default | Bounds / Validation | Notes |
| :--- | :--- | :--- | :--- |
| `AI_PROVIDER` | `auto` | `auto \| gemini \| openai \| heuristic` | Normalized lowercase; blank falls back to `auto` |
| `GEMINI_API_KEY` | unset | Secret | Sent strictly via `x-goog-api-key` header |
| `GEMINI_MODEL` | unset (`gemini-2.5-flash`) | `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, no `..` | Defaults to `DEFAULT_GEMINI_MODEL` in `prompts.py` |
| `OPENAI_API_KEY` | unset | Secret | Sent strictly via `Authorization: Bearer` header |
| `OPENAI_MODEL` | `gpt-4o-mini` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, no `..` | Blank falls back to `gpt-4o-mini` |
| `AI_TIMEOUT_SECONDS` | `20.0` | `1.0..120.0` | Per-provider request timeout (connect timeout capped at `min(10.0, timeout)`) |
| `AI_RATE_LIMIT_PER_MINUTE` | `20` | `1..1000` | Per-user rolling 60-second request cap |
| `AI_MAX_CONCURRENT_REQUESTS` | `10` | `1..100` | Distributed concurrent in-flight LLM request cap |
| `AI_CACHE_TTL_SECONDS` | `900` | `0..86400` | Commit-aware LLM response cache TTL (`0` disables cache **and** singleflight) |
| `AI_CIRCUIT_BREAKER_THRESHOLD` | `5` | `0..50` | Consecutive failures before tripping a provider circuit (`0` disables breaker) |
| `AI_CIRCUIT_BREAKER_COOLDOWN_SECONDS` | `60` | `5..3600` | Open-circuit cooldown duration before retry |

---

## 2. Security & Prompt-Injection Defenses

### Transport & Credential Safety

- **Model name validation:** `validate_ai_model_name()` rejects path traversal (`..`), slashes, query strings, and non-matching characters before building Gemini URLs.
- **No query-string keys:** Gemini keys are sent exclusively via the `x-goog-api-key` header.
- **Redirects disabled:** The shared `httpx.AsyncClient` and every provider `POST` set `follow_redirects=False` to avoid leaking credentials across HTTP redirects.
- **Bounded response payloads:** `_parse_provider_json_body()` rejects upstream responses exceeding `1,048,576` bytes (`1 MiB`) before JSON parsing.
- **Error redaction:** `_wrap_provider_exception()` scrubs API keys, `Authorization` headers, `x-goog-api-key`/`x-api-key` headers, URL userinfo, and query keys via `redact_secret_text()`.

### Input Sanitization (`backend/app/services/ai/sanitization.py`)

Before text reaches an LLM prompt (or the heuristic fallback summary/risks):

- **Redaction (`sanitize_text_for_llm`):** Runs `redact_secret_text()` and scrubs inline patterns for:
  - GitHub tokens (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`)
  - GitLab tokens (`glpat-`)
  - OpenAI/Stripe-style keys (`sk-...`, `sk-proj-...`, `sk-live-...`, `sk-test-...`)
  - Google API keys (`AIza...`)
  - AWS access keys (`AKIA...`)
  - RepoGraph API keys (`rg_<8hex>_...`)
  - Fernet ciphertexts (`enc:v1:...`)
  - JWTs (`eyJ...`)
  - Slack tokens (`xox[baprs]-...`)
  - PEM private key headers (`-----BEGIN ... PRIVATE KEY-----`)
  - Quoted secret assignments (`api_key`, `client_secret`, `auth_token`, `access_token`, `password`, `private_key`, etc.)
- **Field caps (`sanitize_bounded_field`):** Truncates `signature` to `300` chars, symbol/file fields to `240` chars, and normalized routes to `200` chars.
- **Delimiter escaping (`escape_delimiter_text`):** Escapes any `<untrusted_...>` or `</untrusted_...>` tags inside untrusted data to `&lt;...&gt;` before wrapping in `<untrusted_graph_context>` and `<untrusted_change_description>`.
- **Prompt defense + rubric floor:** System instructions mark both delimited blocks as passive data only, and the backend independently enforces `max_risk_level(rubric_risk_level, llm_output.risk_level)`.

---

## 3. Resilience, Rate Limiting & Caching (`guardrails.py`)

All Redis-backed guardrails reuse the shared Redis pool (`get_shared_redis_client`) and gracefully degrade to bounded in-process fallbacks if Redis is temporarily unavailable.

| Control | Redis Key | Mechanism | Fallback (No Redis) |
| :--- | :--- | :--- | :--- |
| **Per-user rate limit** | `ai:ratelimit:v1:<user_id>` | Atomic Lua `INCR` + `EXPIRE` (`60s` window) via `check_key_rate_limit()` | Bounded in-memory sliding window (`deque`, max `10,000` keys) |
| **Distributed concurrency** | `ai:llm:slots:v1` (ZSET) | Atomic Lua lease acquisition (`max(15, int(AI_TIMEOUT_SECONDS * provider_count) + 15)`s lease, `2.0s` wait timeout); `ZREM` on exit | Per-loop `asyncio.Semaphore(limit)` |
| **Commit-aware cache** | `ai:brief:v2:<sha256>` | `SETEX` JSON of **LLM-only** responses (heuristic fallbacks are never cached) | In-memory dict (max `512` entries with expiration sweep) |
| **Circuit breaker** | `ai:cb:v1:fail:<provider>`, `ai:cb:v1:open:<provider>` | Atomic Lua failure counter (`EXPIRE max(cooldown*2, 120)`); opens breaker for `cooldown` seconds on threshold | Per-process dict `_circuit_breakers` |
| **Singleflight coalescing** | In-process `(loop_id, cache_key)` | Deduplicates identical concurrent in-flight requests per worker loop using `asyncio.shield` | Disabled when `AI_CACHE_TTL_SECONDS <= 0` or `force_refresh=true` |

### Cache Key Fingerprint Inputs

The SHA-256 cache key includes all inputs that alter the output:

- `node_id`, `direction`, `depth`, `max_nodes`
- trimmed `change_description`
- `repo_fingerprint`: sorted list of `(repo_id, last_indexed_commit, status)` across every repository in the subgraph — so re-indexing any impacted repository automatically invalidates stale briefs
- `provider_targets`: ordered list of `(provider_name, model)`
- `spec_hash`: SHA-256 prefix of `PROMPT_VERSION:IMPACT_ANALYST_SYSTEM_PROMPT`

### Circuit-Breaker Trip Rules

- Only **retryable** provider errors (`httpx.HTTPError` or HTTP `408`, `429`, `500`, `502`, `503`, `504`) **and** auth failures (`401`, `403`) increment the failure counter.
- Non-retryable payload/schema/refusal errors (e.g., empty candidates, content filter, validation failure, oversized response) fall back to the next provider or heuristic brief **without** tripping the circuit breaker.
- Open-circuit providers are fast-pathed before `acquire_llm_slot()` so tripped providers never occupy concurrency slots or stall callers.
- Singleflight cancellation isolation ensures that if one waiting caller disconnects while another is still awaiting the same brief, the shared task continues; only when the last waiter cancels does the underlying task cancel.

---

## 4. Nginx Proxy Isolation

In `frontend/nginx.conf`, `/api/v1/ai/` is isolated from the general `/api/` location block:

```nginx
location /api/v1/ai/ {
    set $api_upstream http://api:8000;
    proxy_pass $api_upstream;
    proxy_http_version 1.1;
    ...
    proxy_next_upstream off;
    proxy_send_timeout 30s;
    proxy_read_timeout 180s;
}
```

- `proxy_next_upstream off` prevents Nginx from silently replaying a timed-out or failed `POST /api/v1/ai/impact-brief` onto a second API replica (avoiding double LLM token spend).
- `proxy_read_timeout 180s` accommodates dual-provider failover (`Gemini` timeout + `OpenAI` timeout) even when `AI_TIMEOUT_SECONDS` is raised above default.

---

## 5. Observability & Audit Logs

`impact_brief_service.py` emits single-line structured JSON logs with no secrets or raw prompt bodies:

### `ai_impact_brief`

Logged on every brief request (cache hit, live LLM call, coalesced call, or heuristic fallback):

```json
{
  "event": "ai_impact_brief",
  "node_id": "...",
  "direction": "both",
  "depth": 3,
  "max_nodes": 250,
  "source_mode": "llm",
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "cache_hit": false,
  "coalesced": false,
  "fallback_reason": null,
  "truncated": false,
  "subgraph_nodes": 18,
  "subgraph_edges": 27,
  "rubric_risk_level": "High",
  "risk_level_floored": false,
  "latency_ms": 842.31,
  "prompt_tokens": 1120,
  "completion_tokens": 265,
  "total_tokens": 1385
}
```

Possible `fallback_reason` values when `source_mode == "heuristic"`:
- `no_provider_configured`
- `circuit_open`
- `concurrency_limit`
- `provider_error`
- `coalesced_fallback`

### `ai_circuit_breaker_reset`

Logged when an admin invokes `POST /api/v1/ai/circuit-breaker/reset`:

```json
{
  "event": "ai_circuit_breaker_reset",
  "admin_user_id": "...",
  "reset_providers": ["gemini", "openai"]
}
```

---

## 6. Verification & Troubleshooting

### Test Suites

AI integration behavior is covered across five backend test modules under `backend/tests/`:

- `test_ai_phase1.py` — provider clients, structured output parsing, initial guardrails
- `test_ai_phase2.py` — pool isolation, Redis ZSET concurrency, caching
- `test_ai_phase3.py` — circuit breakers, singleflight coalescing, telemetry, `/ai/status`
- `test_ai_phase4.py` — `force_refresh`, `cached`, cooldown TTL, admin reset, prompt budget, redirect disabling
- `test_ai_phase5.py` — open-circuit fast-path, `1 MiB` response cap, audited resets, severity rubric floor, heuristic scrubbing

Run with:

```bash
cd backend
pytest -v tests/test_ai_phase*.py
```

### Common Issues

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| UI always shows `Graph Rubric (heuristic)` | `AI_PROVIDER=heuristic` or neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is set | Check env vars on `api` service and inspect `GET /api/v1/ai/status` |
| `provider` shows cooldown countdown & fallback | Consecutive `401`/`403`/`429`/`5xx`/timeout errors tripped the breaker | Verify API key/quota/model name; wait for cooldown or click **Reset** (admin) / call `POST /api/v1/ai/circuit-breaker/reset` |
| HTTP `429` from `/api/v1/ai/impact-brief` | User exceeded `AI_RATE_LIMIT_PER_MINUTE` | Respect the `Retry-After` header or tune `AI_RATE_LIMIT_PER_MINUTE` |
| `fallback_reason: "concurrency_limit"` | In-flight LLM calls hit `AI_MAX_CONCURRENT_REQUESTS` for > `2.0s` | Scale upstream quota / raise `AI_MAX_CONCURRENT_REQUESTS` or inspect slow provider latency |
| `truncated: true` banner on brief | Subgraph hit `max_nodes` (`250` default) | Narrow `direction` (`upstream` or `downstream`) or reduce `depth` |
