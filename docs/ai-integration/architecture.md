# AI Integration Architecture

Architecture and API reference for **RepoGraph**'s AI-assisted PR Impact Brief subsystem (`backend/app/api/v1/ai.py`, `backend/app/services/impact_brief_service.py`, `backend/app/services/ai/`).

---

## 1. Overview & Request Lifecycle

RepoGraph evaluates the cross-repository blast radius of modifying a symbol and produces a structured risk rating, concise summary, breaking-risk list, and actionable Markdown PR migration checklist.

```text
React Client (ImpactBriefPanel)
   │  POST /api/v1/ai/impact-brief
   ▼
FastAPI Router (backend/app/api/v1/ai.py)
   ├─ 1. Close initial DB session before Redis I/O
   ├─ 2. Per-user rate limit (ai:ratelimit:v1:<user_id>, 429 + Retry-After)
   ├─ 3. Load N-hop subgraph + repo commit fingerprint (DB session closed in finally)
   ▼
Impact Brief Service (impact_brief_service.py)
   ├─ 4. Compute deterministic SubgraphStats & rubric_risk_level floor
   ├─ 5. Build provider chain (Gemini -> OpenAI, per AI_PROVIDER)
   │      └─ Empty chain? Return deterministic heuristic brief immediately
   ├─ 6. Compute cache key (ai:brief:v2:<sha256>)
   │      └─ Hit & !force_refresh? Return cached LLM brief (cached=true)
   ├─ 7. Singleflight coalescing (skipped when force_refresh=true or cache TTL=0)
   ├─ 8. Circuit-breaker fast-path (skip open providers before slot acquisition)
   ├─ 9. Lazy prompt build + sanitization + 32 KB post-escape budget fit
   ├─ 10. Acquire distributed Redis ZSET LLM slot (AI_MAX_CONCURRENT_REQUESTS)
   ├─ 11. Invoke provider chain (Gemini / OpenAI) with strict JSON schema
   │       ├─ Success -> reset breaker, floor risk_level >= rubric, cache, return
   │       └─ Error -> record failure (may open breaker), fail over to next provider
   └─ 12. Graceful degradation -> return deterministic heuristic brief
```

### Database Pool Isolation

In `impact_brief_endpoint()`, the SQLAlchemy `AsyncSession` is explicitly closed **before** the Redis rate-limit check, opened solely to run `load_impact_brief_context()`, and closed again in a `finally:` block before any cache lookup, concurrency wait, or outbound LLM HTTP call. This ensures slow external AI providers never hold PostgreSQL pool connections hostage.

---

## 2. Module Layout

| File | Responsibility |
| :--- | :--- |
| `backend/app/api/v1/ai.py` | FastAPI endpoints (`/status`, `/impact-brief`, `/circuit-breaker/reset`) |
| `backend/app/schemas/ai.py` | Pydantic request/response contracts & strict `LLMImpactBriefOutput` |
| `backend/app/services/impact_brief_service.py` | Orchestration, DB pool isolation, failover, rubric floor, structured JSON logging |
| `backend/app/services/ai/prompts.py` | Bundled `IMPACT_ANALYST_SYSTEM_PROMPT` (`PROMPT_VERSION = "2.0.0"`), `DEFAULT_GEMINI_MODEL`, SHA-256 prompt hash |
| `backend/app/services/ai/prompt_builder.py` | Compact node aliasing (`n0..nK`), cross-repo prioritization, 32 KB budget trimming, `<untrusted_*>` delimiters |
| `backend/app/services/ai/sanitization.py` | Inline secret scrubbing, quoted secret assignment masking, field length caps, delimiter tag escaping |
| `backend/app/services/ai/providers.py` | `GeminiProvider`, `OpenAIProvider`, canonical JSON schemas, shared `httpx.AsyncClient`, `AIProviderError` |
| `backend/app/services/ai/heuristic.py` | Deterministic `SubgraphStats`, severity rubric (`compute_risk_level`, `max_risk_level`), fallback brief builder |
| `backend/app/services/ai/guardrails.py` | Redis/in-memory rate limit, distributed concurrency ZSET, response cache, atomic Lua circuit breakers, singleflight coalescing |
| `.antigravity/subagents/impact-analyst.md` | Agent specification mirrored by the bundled runtime prompt |

> Note: At runtime, the API uses the bundled prompt inside `backend/app/services/ai/prompts.py` — no `.antigravity` volume mount or `pyyaml` dependency is required in production containers.

---

## 3. REST API Reference

All endpoints are mounted under `/api/v1/ai` and require an authenticated user (`require_user`).

### `GET /api/v1/ai/status`

- **Access:** Authenticated (`admin` or `viewer`), rate-limited by `API_RATE_LIMIT_PER_MINUTE`.
- **Purpose:** Surfaces live AI runtime configuration, active provider circuit-breaker state, and remaining cooldown TTL without exposing any API keys.
- **Response (`AIStatusResponse`):**
  - `mode`: `"auto" | "gemini" | "openai" | "heuristic"`
  - `effective_mode`: `"llm" | "heuristic"` (`"llm"` if at least one provider key is configured and `AI_PROVIDER != "heuristic"`)
  - `configured_providers`: list of `{ provider, model, circuit_open, circuit_retry_after_seconds }`
  - `fallback_mode`: always `"heuristic"`
  - `prompt_version`: currently `"2.0.0"`
  - `max_nodes_default`: `250`
  - `rate_limit_per_minute`, `max_concurrent_requests`, `cache_ttl_seconds`

### `POST /api/v1/ai/impact-brief`

- **Access:** Authenticated (`admin` or `viewer`), rate-limited per user by `AI_RATE_LIMIT_PER_MINUTE` (`429` with `Retry-After` header).
- **Request (`ImpactBriefRequest`):**

| Field | Type | Default | Constraints |
| :--- | :--- | :--- | :--- |
| `node_id` | `UUID` | required | Must exist in `graph_nodes` (`404` otherwise) |
| `direction` | `"upstream" \| "downstream" \| "both"` | `"both"` | Traversal direction |
| `depth` | `int` | `3` | `1..6` |
| `max_nodes` | `int` | `250` | `1..500` (matches frontend graph canvas cap) |
| `change_description` | `string \| null` | `null` | Max `1000` chars |
| `force_refresh` | `bool` | `false` | Bypasses both response cache reads and singleflight coalescing |

- **Response (`ImpactBriefResponse`):**
  - `node_id`, `qualified_name`
  - `risk_level`: `"Low" | "Medium" | "High" | "Critical"`
  - `source_mode`: `"llm" | "heuristic"`
  - `provider`: `"gemini" | "openai" | "heuristic"`
  - `model`: configured model name for LLM responses, or `null` for heuristic fallback
  - `summary`, `breaking_risks`, `migration_checklist_markdown`
  - `impacted_repositories`: backend-computed breakdown (`repo_name`, `affected_nodes`, `affected_files`, `direct_callers`)
  - `total_impacted_nodes`, `cross_repo_edges`, `truncated`, `cached`

### `POST /api/v1/ai/circuit-breaker/reset`

- **Access:** `admin` only (`require_admin`), rate-limited by `API_RATE_LIMIT_PER_MINUTE`.
- **Request (`AICircuitResetRequest`, optional):** `{ "provider": "gemini" | "openai" | null }` (`null` or omitted resets both providers).
- **Behavior:** Clears failure counters and open-circuit keys, emits a structured `ai_circuit_breaker_reset` audit log containing `admin_user_id` and `reset_providers`, and returns `{ reset_providers, status }` (`AICircuitResetResponse`).

---

## 4. Provider Chain & Structured Outputs

`build_provider_chain()` in `backend/app/services/ai/providers.py` constructs the ordered failover list from `AI_PROVIDER` and configured keys:

| `AI_PROVIDER` | Chain |
| :--- | :--- |
| `auto` (default) | `[GeminiProvider]` if `GEMINI_API_KEY` set, then `[OpenAIProvider]` if `OPENAI_API_KEY` set |
| `gemini` | `[GeminiProvider]` if `GEMINI_API_KEY` set, else `[]` (heuristic) |
| `openai` | `[OpenAIProvider]` if `OPENAI_API_KEY` set, else `[]` (heuristic) |
| `heuristic` | `[]` (always deterministic rubric) |

### Gemini (`GeminiProvider`)

- **Endpoint:** `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`
- **Default model:** `DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"` (used when `GEMINI_MODEL` is unset or blank)
- **Authentication:** `x-goog-api-key` HTTP header (never query string parameters)
- **Structured output:** `generationConfig.responseMimeType = "application/json"` with `responseSchema` enforcing `risk_level` enum and required 4 keys
- **Thinking-model compatibility:** Filters out response parts where `part.get("thought") is True` before concatenating JSON text
- **Usage & errors:** Extracts `usageMetadata` token counts and surfaces `promptFeedback.blockReason` or `finishReason` on empty candidates/parts

### OpenAI (`OpenAIProvider`)

- **Endpoint:** `https://api.openai.com/v1/chat/completions`
- **Default model:** `gpt-4o-mini`
- **Authentication:** `Authorization: Bearer <key>`
- **Structured output:** `response_format` with `type: "json_schema"`, `strict: true`, and `additionalProperties: false`
- **Usage & errors:** Handles `message.refusal` and `finish_reason == "content_filter"` explicitly; extracts `usage` token counts

### Canonical Output Validation (`LLMImpactBriefOutput`)

Both providers validate raw JSON text against `LLMImpactBriefOutput` (`extra="ignore"`, `str_strip_whitespace=True`):

- `risk_level`: `"Low" | "Medium" | "High" | "Critical"`
- `summary`: `1..4000` characters
- `breaking_risks`: up to `50` strings, each at most `2000` characters (`_MAX_BREAKING_RISK_CHARS`)
- `migration_checklist_markdown`: `1..16000` characters

Pre-computed repository metrics (`impacted_repositories`, `total_impacted_nodes`, `cross_repo_edges`, `truncated`) are always computed by the backend from the graph traversal and are never trusted to the LLM.

---

## 5. Prompt Context Construction & Compact Serialization

`build_impact_brief_prompt()` converts the traversal subgraph into a bounded JSON context payload wrapped in passive delimiters:

- **Alias compression:** Assigns `"n0"` to the target symbol and `"n1".."nK"` to neighbor symbols to minimize token overhead.
- **Cross-repo prioritization:** Neighbor nodes participating in cross-repository edges are sorted to the front, followed by hop depth, repo name, file path, line, and name. Induced edges sort cross-repo and `CALLS_API` edges first.
- **Initial caps:**
  - `PROMPT_MAX_NEIGHBOR_NODES = 80`
  - `PROMPT_MAX_EDGES = 120`
  - `PROMPT_MAX_CROSS_CONTRACTS = 20`
  - `PROMPT_MAX_CONTEXT_CHARS = 32_000` (enforced **after** JSON serialization and delimiter escaping)
- **3-phase budget trimming (`_fit_context_budget`):**
  1. Drops tail non-cross-repo edges first.
  2. Drops tail neighbor nodes (and any edges referencing them).
  3. If still over 32 KB, drops remaining tail edges and then tail cross-repo contracts.
  - Updates `traversal.included_*`, `traversal.omitted_*`, and sets `traversal.prompt_budget_trimmed = true`.
- **Lazy execution:** Prompt construction runs only after confirming at least one provider has a closed circuit breaker, saving CPU on degraded/open-circuit traffic.

---

## 6. Deterministic Severity Rubric & Floor

Both the system prompt (`prompts.py`) and deterministic engine (`heuristic.py`) share the exact same rubric (`compute_risk_level`):

| Risk Level | Condition |
| :--- | :--- |
| **Critical** | `>= 1` external repo AND (`cross_repo_edges >= 2` OR `total_impacted_nodes >= 15`) |
| **High** | `cross_repo_edges >= 1` OR `>= 1` external repo OR (`total_impacted_nodes >= 8` AND `affected_file_count >= 3`) |
| **Medium** | `total_impacted_nodes >= 3` (single repo, `< 8` nodes or `< 3` files) |
| **Low** | `0..2` local symbols within a single repository and zero cross-repo impact |

> **Anti-downgrade floor:** When an LLM returns a response, `impact_brief_service.py` enforces `effective_risk_level = max_risk_level(rubric_risk_level, llm_output.risk_level)`. Even if adversarial repository text or prompt injection convinces the model to return `"Low"`, the API floors the rating back up to the deterministic rubric minimum and records `"risk_level_floored": true` in telemetry.

When no LLM provider is configured, all circuits are open, concurrency limits are exhausted, or every provider errors out, `build_heuristic_brief()` produces a complete deterministic brief with `source_mode="heuristic"`, `provider="heuristic"`, `model=null`, and scrubbed `change_description` / route strings.

---

## 7. Frontend Integration

`frontend/src/components/ImpactBriefPanel.tsx` consumes the three AI endpoints:

- Fetches `GET /api/v1/ai/status` on mount to render the active engine status dot (`Gemini · model`, `OpenAI · model`, or `Graph Rubric (heuristic)`).
- Displays a live per-second cooldown countdown when any provider circuit is open, refreshes `/ai/status` when the timer hits `0` (or after recovery/heuristic fallback), and shows an admin-only **Reset** button.
- Tracks a request snapshot (`nodeId`, `direction`, `depth`, `changeDescription`) to display a stale warning whenever graph controls or context text change after generation.
- Surfaces `Cached` and engine attribution badges, a truncation notice when `truncated === true`, `429` retry-after hints, **Refresh** (`forceRefresh: true`), **Cancel** (`AbortController`), and clipboard copy for both the full brief Markdown and raw PR checklist.
