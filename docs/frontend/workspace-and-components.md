# Workspace & Components Guide

Detailed breakdown of the **RepoGraph** authenticated workspace (`src/App.tsx`), interactive Cytoscape.js explorer, diagnostics sidebar, code/AI inspector, modals, and public landing page.

---

## 1. Workspace Layout (`src/App.tsx`)

The workspace occupies a full-viewport (`h-screen w-screen`) flex layout composed of:

1. **Top Navigation Bar (`TopNavBar.tsx`, `h-13`)**
   - Brand mark linking back to `/`.
   - Global fuzzy symbol search trigger (`⌘K` / `Ctrl+K`, handled by a `keydown` listener in `App.tsx`).
   - Repository filter pills (`All Repos (N)` plus one colored pill per registered repo). Selecting a repo resets `focusedNodeId` to `null` and loads that repository's overview subgraph.
   - Admin-only **Add Repository** button (single primary Signal Green CTA in the header).
   - Account menu button showing display name and role badge (`admin` / `viewer`) opening `SettingsModal`, plus sign-out button.
2. **Global Error Banner (`AlertBanner`)**
   - Dismissible banner rendered directly under the top bar for workspace fetch or mutation errors.
3. **Three-Pane Body**
   - **Left Sidebar (`Sidebar.tsx`, `272px` fixed):** Repository health list + `DiagnosticsPanel`.
   - **Center Viewport (`GraphCanvas.tsx`, fluid `flex-1`):** Cytoscape.js interactive canvas with floating telemetry/controls and compact legend.
   - **Right Inspector (`InspectorDrawer.tsx`, `420px` collapsible to `40px`):** Two tabs — **Symbol & Code** and **AI Impact Brief**.

### Graph Query Lifecycle & Abort Handling

- `App.tsx` tracks `focusedNodeId` (blast-radius origin), `selectedNodeId` (inspector target), `direction` (`upstream` | `downstream` | `both`, default `both`), `depth` (`1..6`, default `3`), and `layoutMode` (`hierarchical` | `force`, default `hierarchical`).
- When `focusedNodeId` is `null`, `loadGraph()` fetches `GET /api/v1/graph/overview?limit=120`.
- When `focusedNodeId` is set, `loadGraph()` fetches `GET /api/v1/graph/blast-radius?node_id=...&direction=...&depth=...&max_nodes=250`.
- Requests are **debounced by `120ms`** and wired to an `AbortController` so rapid slider or direction changes cancel stale in-flight fetches without race conditions.

### Visibility-Aware Repository Polling

To keep repository indexing statuses fresh without hammering the API on background tabs:

- While any repository has status `pending` or `indexing`, `App.tsx` polls `GET /api/v1/repos` every **5 seconds**.
- When all repositories are idle (`ready` or `failed`), the interval backs off to **30 seconds**.
- Polling pauses immediately when `document.hidden` becomes `true` and runs an immediate refresh on tab return (`visibilitychange`).
- Transitioning from active jobs (`prevActive = true`) to idle (`stillRunning = false`) automatically increments `diagRevision` and refreshes the graph so new nodes, edges, and diagnostics appear without manual reload.

---

## 2. Interactive Graph Explorer (`GraphCanvas.tsx` & `graphTheme.ts`)

`GraphCanvas.tsx` initializes a single `cytoscape` instance once per mount with `dagre` and `fcose` plugins (`minZoom: 0.15`, `maxZoom: 3.0`, `wheelSensitivity: 0.25`).

### Node & Edge Visual Encoding

Colors and theme constants live in `src/utils/graphTheme.ts`:

- **Repository Fill Colors (`getRepoColor`):** Assigned deterministically from `REPO_PALETTE` by index in `repoOrder` (or string hash fallback):
  - `#389440` (Signal Green), `#4C51DE` (Cobalt 400), `#2B89D4` (Trace Azure), `#CE8C18` (Bridge Amber), `#4AB053` (Signal 400), `#7E83F0` (Cobalt 300).
- **Node Shapes by `node_type`:**

| `node_type` | Badge Label | Cytoscape Shape |
| :--- | :--- | :--- |
| `api_endpoint` | `API` | `hexagon` |
| `component` | `UI` | `round-rectangle` |
| `class` | `CLS` | `octagon` |
| `function` | `FN` | `ellipse` |
| `file` | `FILE` | `rectangle` |

- **Blast-Radius Hop Border Colors (`getHopColor`, when `focusedNodeId !== null`):**
  - Hop `0` (Target origin): `#EAB33F` (3.5px border, `44×44px` node size)
  - Hop `1` (Direct risk): `#E96071`
  - Hop `2` (Transitive): `#F2994A`
  - Hop `3` (Extended): `#5BAFEF`
  - Hop `4–6` (Boundary): `#7E83F0`
- **Edges:**
  - `CALLS` (default): solid `#4A5B8F` bezier line with triangle arrow.
  - `IMPORTS`: dotted `#2A3D7E` line.
  - `INHERITS`: solid `#5BAFEF` line with hollow triangle arrow.
  - Cross-repo (`isCrossRepo = 1`, e.g., `CALLS_API`): dashed Bridge Amber `#EAB33F` (`[7, 4]`), labeled with `metadata.server_route` in `JetBrains Mono` pill styling.

### Interactions & Performance Guards

- **Single tap (`tap`):** Selects the node in the canvas and opens it in `InspectorDrawer` (`onSelectNode`) without re-running layout.
- **Double tap (`dbltap`):** Sets `focusedNodeId` to that node and runs a blast-radius traversal (`onFocusNode`).
- **Animated cross-repo dashes:** A `90ms` ticker decrements `line-dash-offset` on `[isCrossRepo = 1]` edges, automatically pausing when `document.hidden` is `true` **or** when there are more than `50` cross-repo edges in view to keep frame times smooth.
- **Layouts:**
  - `hierarchical`: `dagre` (`rankDir: 'LR'`, `nodeSep: 46`, `rankSep: 105`, `edgeSep: 18`, `animate: false`).
  - `force`: `fcose` (`quality: 'default'`, `randomize: true`, `idealEdgeLength: 115`, `nodeRepulsion: 5800`, `animate: false`).
  - Both layouts run `cy.fit(undefined, 44)` upon completion; the floating **Fit to screen** button triggers the same fit manually.
- **Floating Overlay Bar:** Shows mode (`Blast Radius` vs `Architecture Overview`), live telemetry (`nodes`, `edges`, `cross-repo`, `query_time_ms`), direction toggle, hop-depth range slider (`1..6`), layout switcher, fit button, and **Overview** reset button when focused on a symbol.

---

## 3. Sidebar & Lazy Paginated Diagnostics

### Repository List (`Sidebar.tsx`)

- Displays each repository's assigned color dot, name, live status dot (`ready`, `indexing` for `pending`/`indexing`, `failed`), default branch, short 7-char `last_indexed_commit` SHA, and denormalized `node_count`, `edge_count`, and `endpoint_count`.
- Failed repositories display a truncated `last_error` line with full message in the hover `title`.
- Actions: **Details** (all users) opens `RepoDetailsModal`; **Re-index** and **Remove** are admin-only.

### Diagnostics Panel (`DiagnosticsPanel.tsx`)

Four diagnostic tabs backed by lazy per-group loading in `App.tsx` (`DIAG_PAGE_SIZE = 50`):

| Tab ID | Label | API Group | API Endpoint |
| :--- | :--- | :--- | :--- |
| `bridges` | Bridges | `bridges` | `GET /api/v1/diagnostics/bridges` |
| `orphans` | Orphans | `orphans` | `GET /api/v1/diagnostics/orphans` |
| `dead` | Dead Code | `orphans` | `GET /api/v1/diagnostics/orphans` |
| `cycles` | Cycles | `cycles` | `GET /api/v1/diagnostics/cycles` |

Key state behaviors:

- **Memoized tab cache:** `loadedDiagRef` tracks `{ key: '${repoFilter}:${diagRevision}', groups: Set }` so switching tabs within the same repository filter and revision never re-fetches already loaded groups.
- **Shared group fetch:** `orphans` and `dead` share one backend endpoint and update together.
- **Pagination:** Clicking **Load more** calls `loadDiagnosticsForTab(tab, { append: true })` and deduplicates items (`mergeById` for nodes, `edge_id` check for bridges).
- Clicking any bridge target, orphaned endpoint, dead symbol, or file inside a cycle calls `handleFocusNode(id)` to center its blast radius and open the inspector.

---

## 4. Inspector Drawer (`InspectorDrawer.tsx` & `ImpactBriefPanel.tsx`)

### Tab 1 — Symbol & Code

- Fetches `GET /api/v1/symbols/{node_id}/source` with `AbortController` cancellation on selection change.
- Highlights syntax lazily via a singleton `shiki/core` instance using `createJavaScriptRegexEngine()` (zero WASM fetch needed) and `github-dark-default` theme, supporting `python`, `typescript`, `tsx`, `javascript`, and `jsx` (plain-text fallback on unknown language or highlighter error).
- Renders line numbers starting at `context_start_line`, highlights `[start_line, end_line]` with a Signal Green tint and left border, and smoothly auto-scrolls `start_line` to the center of `#source-code-viewer`.
- Displays `caller_count`, `callee_count`, and combined cross-repo counts (`cross_repo_caller_count + cross_repo_callee_count`).
- Displays a **Blast Radius** button to pivot traversal onto the inspected symbol, plus an **Open** external link (`target="_blank" rel="noopener noreferrer"`) when the backend returns a provider-aware `source_url` (e.g., GitHub blob URL pinned to the indexed commit SHA).

### Tab 2 — AI Impact Brief (`ImpactBriefPanel.tsx`)

- Extracted panel managing AI runtime status (`GET /api/v1/ai/status`), proposed change context (`maxLength=1000`, `⌘Enter` / `Ctrl+Enter` shortcut), brief generation (`POST /api/v1/ai/impact-brief`), cancellation, cache bypass (**Refresh** with `forceRefresh: true`), and admin circuit-breaker reset (`POST /api/v1/ai/circuit-breaker/reset`).
- Shows stale-brief warning banners if canvas `direction`, `depth`, or `changeDesc` change after generating a brief, and truncation banners when the 250-node cap is reached.
- Displays live per-second cooldown countdown for open circuit breakers and automatically refreshes `/ai/status` when the countdown hits `0` (or after a heuristic fallback / previously open circuit recovery).
- Provides clipboard copy for both the full formatted Markdown brief and the raw PR migration checklist (with `document.execCommand('copy')` fallback for non-HTTPS origins and explicit error messages if clipboard access fails).
- Full backend and operational details are documented in [`../ai-integration/architecture.md`](../ai-integration/architecture.md) and [`../ai-integration/hardening-and-operations.md`](../ai-integration/hardening-and-operations.md).

---

## 5. Modals

| Modal | Access | Capabilities |
| :--- | :--- | :--- |
| `SymbolSearchModal.tsx` | All users (`⌘K`) | `120ms` debounced fuzzy search (`GET /api/v1/symbols/search`), repo dropdown, node-type filter chips, keyboard navigation (`↑`, `↓`, `Enter`, `Escape`) |
| `AddRepoModal.tsx` | Admin | Registers name, clone URL, default branch (`main`), optional `auth_token`, and optional `webhook_secret` (`POST /api/v1/repos`) |
| `RepoDetailsModal.tsx` | All users (read-only for viewers; edit for admins) | **Index Runs** tab (stats, last error, run history, Incremental Sync & Force Full Re-index). **Settings & Credentials** tab (copyable GitHub/GitLab webhook URLs, credential status badges, rename/URL/branch edit, PAT & webhook secret rotation or clearing, auto-check re-index when source changes) |
| `SettingsModal.tsx` | All users (**Users** tab admin-only) | **API Keys** (create `rg_...` keys with one-time reveal + copy, scope role, expiry `30d`/`90d`/`365d`/Never, revoke), **Password** (change password & revoke active sessions), **Users** (create, toggle role, disable/enable, delete except self) |

---

## 6. Landing Page (`src/pages/LandingPage.tsx`)

The public landing page at `/` uses sections under `src/components/landing/`:

- `LandingNavbar.tsx` — navigation and workspace launch CTA.
- `BlastRadiusPlayground.tsx` + `demoGraphData.ts` — interactive client-side demo graph requiring no backend or authentication.
- `PipelineSection.tsx` — visualizes the 3-pass AST + contract-stitching pipeline.
- `DiagnosticsAiSection.tsx` — highlights orphan/cycle/bridge diagnostics and AI impact briefs.
- `QuickstartSecuritySection.tsx` — Docker Compose quickstart and security overview.
- `LandingFooter.tsx` — footer links.
- Scroll reveals use `motion/react` with `viewport={{ once: true, amount: 0.15 }}` wrapped by global `<MotionConfig reducedMotion="user">`.

---

## 7. Reusable UI Primitives (`src/components/ui/`)

All shared primitives are re-exported from `src/components/ui/index.ts` and showcased at `/design`:

- `AlertBanner` (`info`, `success`, `warning`, `danger`)
- `Badge` & `StatusDot`
- `Button` (variants including `primary` Signal Green, `cobalt`, `cobalt-soft`, `secondary`, `outline`, `ghost`, `danger`)
- `Card`, `CardHeader`, `MetricTile`
- `FieldLabel`, `FieldMessage`, `Input`, `SearchInput`, `Select`, `Textarea`, `Kbd`
- `SegmentedControl`, `UnderlineTabs`
