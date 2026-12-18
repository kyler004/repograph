# Frontend Architecture

Technical architecture for the **RepoGraph** React + TypeScript web application (`frontend/`). For visual tokens, palette budgets, typography, and iconography rules, see [`design-system.md`](./design-system.md) (live showcase at `/design`).

---

## 1. Technology Stack & Scripts

Defined in `frontend/package.json` (`repograph-frontend`, ES modules, private package):

| Category | Package | Role |
| :--- | :--- | :--- |
| Framework | `react` / `react-dom` `^19.0.0` | UI rendering (`StrictMode`) |
| Build & Dev | `vite` `^6.0.5`, `@vitejs/plugin-react`, `typescript` `^5.7.2` | Dev server, HMR, type-check, bundling |
| Styling | `tailwindcss` `^4.0.0`, `@tailwindcss/vite` | Utility styling with `@theme` tokens in `src/index.css` |
| Graph Canvas | `cytoscape` `^3.30.4`, `cytoscape-dagre` `^2.5.0`, `cytoscape-fcose` `^2.2.0` | Interactive dependency graph & layouts |
| Syntax Highlighting | `shiki` `^1.24.0` (`shiki/core` + JS regex engine) | Read-only symbol source viewer |
| Animation | `motion` `^15.0.2` | Landing page transitions (`<MotionConfig reducedMotion="user">`) |
| Fonts | `@fontsource-variable/plus-jakarta-sans`, `@fontsource-variable/jetbrains-mono` | Self-hosted UI and monospace fonts |
| Icons | `@remixicon/react` `^4.9.0` | Exclusive icon set (`Line` & `Fill` variants) |

Scripts:

- `npm run dev` — starts Vite dev server on port `3000`, proxying `/api` and `/health` to `http://localhost:8000` (`frontend/vite.config.ts`).
- `npm run build` — runs `tsc --noEmit && vite build` to type-check and emit `dist/`.
- `npm run preview` — serves the production bundle locally via Vite.

---

## 2. Directory Layout

```text
frontend/
├── Dockerfile                    # Multi-stage node:22-alpine -> nginx:1.27-alpine
├── nginx.conf                    # SPA fallback + reverse proxy + AI proxy isolation
├── vite.config.ts                # Dev server (port 3000) & API proxy
├── tsconfig.json
├── index.html
└── src/
    ├── main.tsx                  # MotionConfig & History API RootRouter
    ├── index.css                 # Tailwind v4 @theme tokens & self-hosted fonts
    ├── App.tsx                   # Authenticated workspace shell, polling, graph & diagnostics state
    ├── api/
    │   └── client.ts             # Typed fetch wrapper, ApiError, cross-tab JWT refresh
    ├── context/
    │   └── AuthContext.tsx       # Session bootstrap, setup/login/register/logout, RBAC flags
    ├── pages/
    │   ├── LandingPage.tsx       # Public marketing/interactive overview (/)
    │   ├── AuthPage.tsx          # Setup admin, sign in, optional viewer signup (/login)
    │   └── DesignSystemPage.tsx  # Live visual token & component showcase (/design)
    ├── components/
    │   ├── TopNavBar.tsx         # Brand link, ⌘K search trigger, repo pills, account controls
    │   ├── Sidebar.tsx           # Repository health list + DiagnosticsPanel container
    │   ├── DiagnosticsPanel.tsx  # Paginated Bridges / Orphans / Dead Code / Cycles tabs
    │   ├── GraphCanvas.tsx       # Cytoscape.js canvas, floating controls, legend, animation ticker
    │   ├── InspectorDrawer.tsx   # Collapsible 420px drawer (Symbol & Code / AI Impact Brief)
    │   ├── ImpactBriefPanel.tsx  # AI status, prompt context, brief rendering, cache/reset controls
    │   ├── SymbolSearchModal.tsx # Debounced ⌘K fuzzy search modal with keyboard navigation
    │   ├── AddRepoModal.tsx      # Admin repository registration form
    │   ├── RepoDetailsModal.tsx  # Index run history, webhook receiver URLs, settings/credential rotation
    │   ├── SettingsModal.tsx     # API keys, password change, admin user management
    │   ├── landing/              # Interactive demo playground, pipeline, AI/diagnostics, quickstart sections
    │   └── ui/                   # Design-system primitives (Button, Badge, Card, Input, AlertBanner, ...)
    ├── styles/
    │   └── designTokens.ts       # Structured token metadata consumed by /design and canvas legend
    ├── types/
    │   ├── api.ts                # TypeScript interfaces mirroring backend Pydantic schemas
    │   └── cytoscape-plugins.d.ts
    └── utils/
        ├── graphTheme.ts         # Cytoscape palette, repo colors, hop colors, risk/provider badge helpers
        └── navigation.ts         # normalizePathname, navigate, replaceRoute
```

---

## 3. Client-Side Routing

Rather than adding a third-party router dependency, `src/main.tsx` implements a lightweight History API `RootRouter` backed by `src/utils/navigation.ts`:

| Path | Component | Auth Wrapper | Notes |
| :--- | :--- | :--- | :--- |
| `/design` | `DesignSystemPage` | None | Renders outside `AuthProvider` so design docs load without API calls |
| `/login` | `AuthPage` | `AuthProvider` | Handles initial admin setup (`setup_required`), sign-in, and optional self-registration |
| `/app`, `/app/*` | `App` | `AuthProvider` | Authenticated workspace; redirects to `/login` via `replaceRoute` when unauthenticated |
| `/` (and fallback) | `LandingPage` | `AuthProvider` | Public overview with live demo playground; primary CTA routes to `/app` or `/login` |

`navigation.ts` provides:

- `normalizePathname(pathname)` — strips trailing slashes (preserving `/`).
- `navigate(path, options?)` — calls `window.history.pushState`, dispatches a synthetic `PopStateEvent('popstate')` so `RootRouter` re-renders, smoothly scrolls to `#hash` targets when present, and otherwise scrolls to top.
- `replaceRoute(path)` — calls `window.history.replaceState` and dispatches `popstate` (used for auth redirects without polluting browser history).

---

## 4. Authentication & Cross-Tab Session Coordination

Authentication spans `src/context/AuthContext.tsx` and `src/api/client.ts`:

### In-Memory Access Tokens + HttpOnly Refresh Cookie

- Short-lived JWT access tokens (`accessToken` module variable in `client.ts`) are kept strictly in JavaScript memory — never `localStorage` or `sessionStorage`.
- All requests pass `credentials: 'include'` so the browser sends the 7-day `HttpOnly` refresh cookie automatically.
- On initial mount, `AuthProvider.bootstrap()` calls `GET /api/v1/auth/status`:
  - If `setup_required` is `false`, it immediately calls `refreshAccessToken()` (`POST /api/v1/auth/refresh`) to restore an existing session.
  - If `setup_required` is `true`, it skips refresh and leaves `user` as `null` so `/login` displays the initial admin setup form.

### Cross-Tab Refresh Serialization (`BroadcastChannel` + Web Locks)

Because the backend rotates refresh tokens on every `/auth/refresh` call (guarded by `FOR UPDATE` row locks), concurrent refreshes from multiple open tabs would race and invalidate one another. `client.ts` prevents this with two browser APIs:

1. **In-tab deduplication:** Concurrent 401s inside the same tab share a single `refreshInFlight` promise.
2. **Cross-tab lock:** `performLockedRefresh()` wraps the `POST /api/v1/auth/refresh` call in `navigator.locks.request('repograph_token_refresh', runRefresh)` when available.
3. **Cross-tab broadcast:** A `BroadcastChannel('repograph_auth')` notifies sibling tabs of:
   - `{ type: 'refreshed', session }` — updates `accessToken` and `lastSyncedSession` in memory. If a tab was waiting for the lock and sees `accessToken` already changed from `tokenBefore`, it reuses `lastSyncedSession` instead of issuing a second refresh request.
   - `{ type: 'logged_out' }` — clears `accessToken` and invokes `onAuthFailure()` so all tabs sign out immediately.

### Automatic Retry Policy

- If any request (excluding `SKIP_REFRESH_PATHS`: `/auth/login`, `/auth/setup`, `/auth/register`, `/auth/refresh`, `/auth/logout`) returns `401`, `request()` attempts `refreshAccessToken()` once and replays the original request with `allowRetry = false`.
- If refresh fails, `onAuthFailure()` clears session state and `App.tsx` redirects to `/login`.

### RBAC in the UI

`useAuth()` exposes `isAdmin` (`user?.role === 'admin'`). UI elements restricted to admins:

- **Add Repository** button and `AddRepoModal` (`TopNavBar`, `App`)
- **Re-index** and **Remove repository** actions in `Sidebar`
- **Incremental Sync**, **Force Full Re-index**, and the settings/credential rotation form in `RepoDetailsModal` (viewers see read-only metadata and webhook receiver URLs)
- **Users** tab and `admin` API key scope option in `SettingsModal`
- **Reset** button for tripped AI circuit breakers in `ImpactBriefPanel`

Backend endpoints enforce RBAC independently; frontend gating is purely for UX clarity.

---

## 5. Typed API Client (`src/api/client.ts`)

All API calls target `/api/v1` and return typed promises defined in `src/types/api.ts`.

### Error Handling (`ApiError`)

Non-2xx responses throw `ApiError` containing:

- `message` — parsed from FastAPI `detail` (string or JSON-stringified object), falling back to `Request failed (<status>)`.
- `status` — HTTP status code.
- `retryAfter` — parsed positive integer seconds from the `Retry-After` response header (used by `ImpactBriefPanel` on HTTP `429`).

HTTP `204 No Content` resolves to `undefined`.

### Endpoint Groups

- **Auth:** `getAuthStatus`, `setupAdmin`, `login`, `register`, `refresh`, `logout`, `getMe`, `changePassword`
- **API Keys:** `listApiKeys`, `createApiKey`, `revokeApiKey`
- **Users (Admin):** `listUsers`, `createUser`, `updateUser`, `deleteUser`
- **Repositories:** `listRepos`, `registerRepo`, `updateRepo`, `listRepoRuns`, `reindexRepo`, `deleteRepo`
- **Symbols & Graph:** `searchSymbols` (`limit=30`), `getSymbolSource`, `getOverviewGraph` (`limit=120`), `getBlastRadius` (`max_nodes=250`)
- **Diagnostics:** `getOrphans`, `getCycles`, `getBridges` (all accept `{ limit, offset, signal }`)
- **AI:** `getAIStatus`, `resetAICircuitBreaker`, `generateImpactBrief` (`max_nodes` defaults to `250`, supports `forceRefresh` and `AbortSignal`)

---

## 6. Production Build & Nginx Reverse Proxy

`frontend/Dockerfile` builds static assets in `node:22-alpine` (`npm ci && npm run build`) and serves them via `nginx:1.27-alpine` on port `80` (mapped to host port `3000` in `docker-compose.yml`).

Key settings in `frontend/nginx.conf`:

| Directive / Location | Value | Purpose |
| :--- | :--- | :--- |
| `client_max_body_size` | `6m` | Leaves headroom above backend's 5 MB `WEBHOOK_MAX_PAYLOAD_BYTES` cap |
| `resolver` | `127.0.0.11 valid=10s ipv6=off` | Dynamic Docker DNS resolution so Nginx spreads load across scaled `api` replicas without stale IPs |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` | Baseline clickjacking and MIME-sniffing protection |
| `location /api/v1/ai/` | `proxy_next_upstream off`, `proxy_send_timeout 30s`, `proxy_read_timeout 180s` | Isolates long-running LLM calls and prevents duplicate upstream retries |
| `location /api/` | `proxy_next_upstream error timeout http_502 http_503 http_504`, `proxy_next_upstream_tries 2`, `proxy_read_timeout 60s` | Fast failover across API replicas |
| `location /health` | `proxy_next_upstream_tries 2`, `proxy_read_timeout 10s` | Health probe pass-through |
| `location /assets/` | `expires 1y`, `Cache-Control: public, max-age=31536000, immutable` | Long-term caching for Vite content-hashed bundles |
| `location /` | `try_files $uri $uri/ /index.html` | SPA client-side routing fallback |

> Note: When running behind TLS in production, ensure `COOKIE_SECURE=true` is set on the backend and `X-Forwarded-Proto` is preserved by your outer ingress proxy.
