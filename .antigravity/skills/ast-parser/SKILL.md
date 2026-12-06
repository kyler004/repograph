---
name: ast-parser
description: Tree-sitter AST extraction conventions, route normalization rules, and test fixtures for RepoGraph polyglot indexing.
---

# RepoGraph AST Parser Conventions

## 1. Tree-sitter Version & Binding Usage
- Use `tree-sitter >= 0.23` (`Language(binding.language())` and `Parser(lang)`). Never call legacy `parser.set_language(...)`.
- Walk AST trees via recursive helpers inspecting `node.type`, `node.child_by_field_name(...)`, and `node.children` rather than fragile version-dependent S-expression queries.
- Line numbers stored on `graph_nodes` and `graph_edges.call_site_line` MUST be **1-indexed** (`node.start_point[0] + 1`, `node.end_point[0] + 1`).

## 2. Node Types & Qualified Names
- `file`: `"{repo_name}:{rel_path}"`
- `class`: `"{repo_name}:{rel_path}:{ClassName}"`
- `function`: `"{repo_name}:{rel_path}:{func_name}"` or `"{repo_name}:{rel_path}:{ClassName}.{method_name}"`
- `component`: `"{repo_name}:{rel_path}:{ComponentName}"` (capitalized JS/TS/TSX/JSX functions containing JSX syntax)
- `api_endpoint`: `"{repo_name}:{rel_path}:{handler_name}"` (when a single handler registers multiple HTTP methods, append `[{METHOD}]` to secondary nodes)

## 3. Route Normalization Rules
- Strip scheme + origin (`https://api.example.com`) and leading template base variables (`${API_BASE}`, `${import.meta.env.VITE_API_URL}`, `{base_url}`).
- Strip query string (`?...`) and hash (`#...`).
- Normalize dynamic path parameters (`{id}`, `{id:int}`, `<int:id>`, `<id>`, `:id`, `${id}`, numeric IDs, UUIDs) to `:param`. Preserve API version segments (`v1`, `v2`, etc.).
- Collapse duplicate slashes and trim trailing `/` (except root `/`).
- Format `normalized_route` as `"{METHOD} {/normalized/path}"` (e.g., `POST /api/v1/invoices/:param/pay`).
- Propagate router mounts (`FastAPI.include_router(..., prefix=...)`, Flask blueprint `url_prefix`, Express `app.use(prefix, router)`) before Pass 3 contract stitching.

## 4. Incremental Deduplication & Test Fixtures
- Compute Git `blob_sha` via `git ls-files -s` / `git hash-object`. Skip parsing unchanged files.
- When a file changes or is removed, delete its `graph_nodes` rows (`ON DELETE CASCADE` clears outgoing/incoming edges and stale `unresolved_references`), re-parse changed files, refresh intra-repo edges, and re-run global Pass 3 `CALLS_API` stitching so incoming cross-repo edges from unchanged repos re-attach cleanly.
- Verify extractors and stitching against `backend/tests/fixtures/billing_api` and `backend/tests/fixtures/web_portal`.
