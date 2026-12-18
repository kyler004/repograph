# GitHub Integration Overview

How **RepoGraph** connects to public and private GitHub repositories, protects credentials, links symbols back to GitHub source lines, and integrates with GitHub Actions using personal API keys.

For incoming webhook setup and the asynchronous Celery sync pipeline, see [`webhooks-and-sync.md`](./webhooks-and-sync.md).

---

## 1. Capabilities

- **Repository Registration & Updates:** Admins register GitHub repositories via HTTPS clone URL (`POST /api/v1/repos`) and update metadata, default branch, or rotated credentials (`PATCH /api/v1/repos/{repo_id}`).
- **Private Repository Auth:** Optional GitHub Personal Access Tokens (PATs — classic `ghp_...` or fine-grained `github_pat_...` with read-only `Contents` access) are encrypted at rest with Fernet and injected ephemerally via origin-scoped HTTP headers.
- **Canonical URL Deduplication:** Duplicate registrations using different casings or `.git` suffixes are blocked via `canonical_git_url` uniqueness (`409 Conflict`).
- **Automated Sync via Webhooks:** HMAC-SHA256–verified `POST /api/v1/webhooks/github` receiver triggers incremental indexing on `push` and merged `pull_request` events (see [`webhooks-and-sync.md`](./webhooks-and-sync.md)).
- **Source Deep Linking:** Symbol inspections return a `source_url` pinned to `last_indexed_commit` (falling back to `default_branch`) pointing straight to GitHub line ranges (`#L<start>-L<end>`).
- **CI / GitHub Actions Access:** Personal API keys (`rg_...`) authenticate automated calls against `/api/v1/*` endpoints.

---

## 2. Registering a GitHub Repository

Admins can register repositories either in the web UI (**Add Repository** button → `AddRepoModal`) or via `POST /api/v1/repos`:

```bash
curl -X POST https://<repograph-host>/api/v1/repos \
  -H "Authorization: Bearer <admin-jwt-or-rg-key>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "billing-api",
    "git_url": "https://github.com/org/billing-api.git",
    "default_branch": "main",
    "auth_token": "ghp_your_readonly_token",
    "webhook_secret": "your_hmac_shared_secret"
  }'
```

### API Fields (`RepoCreate` / `RepoUpdate` / `RepoOut`)

| Field | Required | Notes |
| :--- | :--- | :--- |
| `name` | Yes (create) | Unique display identifier (`1..255` chars), used in qualified symbol names (`billing-api:app/main.py:fn`) |
| `git_url` | Yes (create) | HTTPS repository URL; **do not embed tokens or username/password** in the URL |
| `default_branch` | No (`"main"`) | Branch cloned/fetched and matched by webhook events; validated against Git ref rules |
| `auth_token` | No | GitHub PAT encrypted as `enc:v1:...` in PostgreSQL; never returned in API responses |
| `webhook_secret` | No | Shared HMAC-SHA256 secret encrypted as `enc:v1:...`; **required** to accept GitHub webhooks |
| `clear_auth_token` / `clear_webhook_secret` | No (`PATCH`) | Set `true` to remove stored secret (mutually exclusive with providing a new value) |
| `reindex` | No (`PATCH`) | Triggers indexing immediately after saving changes (forced full rebuild if `git_url` or `default_branch` changed) |

Responses (`RepoOut`) expose only boolean flags (`has_auth_token`, `has_webhook_secret`), never the plaintext or ciphertext secrets.

### Updating or Rotating Credentials

In **Repo Details → Settings & Credentials** (`RepoDetailsModal.tsx`) or via `PATCH /api/v1/repos/{repo_id}`:

- Leave `auth_token` or `webhook_secret` blank to preserve existing encrypted values.
- Provide a non-empty string to rotate a credential.
- Check **Clear saved token** / **Clear saved secret** (or pass `clear_auth_token: true` / `clear_webhook_secret: true`) to remove it.
- Changing `git_url` or `default_branch` clears `last_indexed_commit`, removes any cached workspace directory, and sets `force_full=true` if `reindex` is enabled.

---

## 3. URL Validation, SSRF Protection & Canonicalization

Implemented in `backend/app/core/git_url.py`:

### Syntax Validation (`validate_git_url_syntax`)

- Rejects empty strings, lengths `> 2048`, leading `-`, whitespace/control characters, query strings (`?`), fragments (`#`), and canonical paths `> 512` characters.
- Rejects embedded userinfo (`@` in netloc) so tokens must go in `auth_token`.
- Only `https://` is permitted by default (`http://` requires `ALLOW_PRIVATE_GIT_HOSTS=true` and non-production `APP_ENV`; `file://` requires `ALLOW_LOCAL_GIT_URLS=true` and non-production `APP_ENV`).
- Rejects `localhost`, `*.localhost`, `*.local`, and non-global IP literals unless `ALLOW_PRIVATE_GIT_HOSTS=true` in non-production.
- Rejects `.` / `..` path segments and invalid ports.

### Network / DNS Validation (`validate_git_url_network`)

Executed both when registering/updating a repository (`POST`/`PATCH /api/v1/repos`) and inside the worker before every `git clone`/`fetch` (`GitWorkspaceManager.sync`):

- Resolves DNS via `socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)`.
- Unwraps IPv6-mapped IPv4 addresses (`ip.ipv4_mapped`).
- **Always blocks** link-local / cloud metadata addresses (e.g., `169.254.0.0/16`), unspecified addresses (`0.0.0.0`, `::`), and multicast addresses — even when `ALLOW_PRIVATE_GIT_HOSTS=true`.
- Blocks all non-global (private/loopback) IPs unless `ALLOW_PRIVATE_GIT_HOSTS=true` and `APP_ENV != "production"`.

### Branch Validation (`validate_branch_name`)

Rejects empty names, leading `-` or `/`, trailing `/` / `.` / `.lock`, `..`, `@{`, `\`, `//`, control chars, whitespace, and Git revision metacharacters (`~`, `^`, `:`, `?`, `*`, `[`).

### Canonical URL Normalization (`canonicalize_git_url`)

Produces a stable key stored in `repositories.canonical_git_url` (with unique constraint `uq_repositories_canonical_git_url`) and mirrored by SQLAlchemy `@validates` hooks:

- Lowercases host and path, removes default ports (`80`, `443`, `22`, `9418`), and strips trailing slashes and `.git`.
- Example: `https://GitHub.com/Org/My-Repo.git` → `github.com/org/my-repo`.
- Also normalizes `ssh://`, `git://`, and SCP-style URLs (`git@github.com:org/my-repo.git` → `github.com/org/my-repo`) so webhook payloads containing `ssh_url`, `git_url`, `html_url`, or `clone_url` all match the registered repository even though registration itself requires `https://`.

---

## 4. Credential Encryption & Ephemeral Git Auth

### At-Rest Encryption (`backend/app/core/crypto.py`)

- `encrypt_secret()` wraps values with Fernet and prefixes them with `enc:v1:`.
- `decrypt_secret()` verifies the `enc:v1:` prefix and decrypts using `SECRET_ENCRYPTION_KEY` (must be a valid 32-byte urlsafe base64 Fernet key in `APP_ENV=production`; `api`, `worker`, and `beat` must share the exact same key).
- In non-production dev environments without `SECRET_ENCRYPTION_KEY`, a Fernet key is derived via SHA-256 from `JWT_SECRET_KEY`.

### Origin-Scoped Ephemeral Authentication (`backend/app/indexer/git_sync.py`)

When cloning or fetching a private GitHub repository over HTTPS, `_build_git_env()` passes credentials strictly in subprocess environment variables rather than embedding them in URLs or `.git/config`:

- Sets `GIT_TERMINAL_PROMPT=0` so Git never hangs waiting for interactive prompts.
- Sets `GIT_HTTP_LOW_SPEED_LIMIT=1000` and `GIT_HTTP_LOW_SPEED_TIME=30` to abort stalled transfers.
- Builds Basic Auth credentials:
  - If `auth_token` contains `:`, uses it verbatim as `user:token`.
  - Else if `"gitlab"` is in the hostname, uses `oauth2:<token>`.
  - Otherwise (including `github.com` and GitHub Enterprise Server), uses `x-access-token:<token>`.
- Scopes the header exclusively to the repository's origin:
  ```text
  GIT_CONFIG_COUNT=1
  GIT_CONFIG_KEY_0=http.<scheme>://<netloc>/.extraHeader
  GIT_CONFIG_VALUE_0=Authorization: Basic <base64>
  ```
- Clears `GIT_CONFIG_*` keys from the GitPython repo environment immediately after `clone_from`.
- Redacts tokens, URL-encoded tokens, base64 variants, URL userinfo, `Authorization` headers, API key headers, and query keys via `redact_secret_text()` before saving or logging any error (`last_error` / `IndexRun.error_message`).

---

## 5. Deep Linking Symbols to GitHub (`source_url`)

When `GET /api/v1/symbols/{node_id}/source` serves a symbol snippet (`backend/app/services/graph_service.py`), it calls `build_remote_file_url()` with:

- `git_url`: `repo.git_url`
- `ref`: `repo.last_indexed_commit or repo.default_branch`
- `file_path`, `start_line`, `end_line`

For GitHub hosts (and any non-GitLab/non-Bitbucket Git host), it emits:

```text
https://github.com/<owner>/<repo>/blob/<ref>/<encoded_path>#L<start_line>-L<end_line>
```

(Single line omits `-L<end_line>`; `file://` URLs and paths containing `..` return `None`.)

The frontend `InspectorDrawer` renders this as an **Open** external link (`target="_blank" rel="noopener noreferrer"`) beside the file path and line range.

---

## 6. GitHub Actions / CI Integration (API Keys)

RepoGraph personal API keys (`rg_...`) let GitHub Actions workflows query blast radius, diagnostics, or AI impact briefs on pull requests without browser sessions.

1. In RepoGraph, open **Account & Access → API Keys** (`SettingsModal.tsx`).
2. Create a key (e.g., `github-actions-ci`) with `viewer` scope (sufficient for reads and AI impact briefs) or `admin` scope (if triggering re-indexes or managing repos), and pick an expiration (`30d`, `90d`, `365d`, or `Never`).
3. Store the one-time `rg_...` key as a GitHub Actions secret (e.g., `REPOGRAPH_API_KEY`).
4. Pass it via `X-API-Key: rg_...` or `Authorization: Bearer rg_...` (`backend/app/core/deps.py`):

```yaml
# Example GitHub Actions step querying diagnostics or an impact brief
- name: Check RepoGraph blast radius
  env:
    REPOGRAPH_URL: ${{ vars.REPOGRAPH_URL }}
    REPOGRAPH_API_KEY: ${{ secrets.REPOGRAPH_API_KEY }}
  run: |
    curl -fsS -H "X-API-Key: ${REPOGRAPH_API_KEY}" \
      "${REPOGRAPH_URL}/api/v1/symbols/search?q=create_invoice&limit=5"
```

- Effective role is `admin` **only** when both the owning user's role and the key's `scope_role` are `admin`.
- `last_used_at` updates are throttled per key via Redis `api_key:touch:<id>` (`EX 60 NX`) to avoid write amplification during busy CI runs.
