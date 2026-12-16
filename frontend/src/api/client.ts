import type {
  AICircuitResetResponse,
  AIStatusResponse,
  ApiKeyCreatedResponse,
  ApiKeyCreatePayload,
  ApiKeyItem,
  AuthStatusResponse,
  AuthTokenResponse,
  AuthUser,
  BlastDirection,
  BridgesResponse,
  CyclesResponse,
  GraphSubgraphResponse,
  ImpactBriefResponse,
  IndexRunItem,
  OrphansResponse,
  RepoCreatePayload,
  RepoItem,
  RepoUpdatePayload,
  SymbolSearchItem,
  SymbolSourceResponse,
  UserCreatePayload,
  UserUpdatePayload,
} from '../types/api';

const BASE = '/api/v1';

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter?: number;

  constructor(message: string, status: number, retryAfter?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

let accessToken: string | null = null;
let refreshInFlight: Promise<AuthTokenResponse | null> | null = null;
let onAuthFailure: (() => void) | null = null;
let lastSyncedSession: AuthTokenResponse | null = null;

type AuthBroadcastMessage =
  | { type: 'refreshed'; session: AuthTokenResponse }
  | { type: 'logged_out' };

const authChannel: BroadcastChannel | null =
  typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('repograph_auth') : null;

if (authChannel) {
  authChannel.onmessage = (event: MessageEvent<AuthBroadcastMessage>) => {
    const msg = event.data;
    if (!msg) return;
    if (msg.type === 'refreshed' && msg.session?.access_token) {
      accessToken = msg.session.access_token;
      lastSyncedSession = msg.session;
    } else if (msg.type === 'logged_out') {
      accessToken = null;
      lastSyncedSession = null;
      if (onAuthFailure) {
        onAuthFailure();
      }
    }
  };
}

function broadcastAuth(msg: AuthBroadcastMessage): void {
  try {
    authChannel?.postMessage(msg);
  } catch {
    // ignore closed or unavailable channel
  }
}

const SKIP_REFRESH_PATHS = new Set([
  '/auth/login',
  '/auth/setup',
  '/auth/register',
  '/auth/refresh',
  '/auth/logout',
]);

export function setAccessToken(token: string | null): void {
  accessToken = token;
  if (!token) {
    lastSyncedSession = null;
  }
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setOnAuthFailure(handler: (() => void) | null): void {
  onAuthFailure = handler;
}

async function parseErrorDetail(resp: Response): Promise<string> {
  let detail = `Request failed (${resp.status})`;
  try {
    const errBody = await resp.json();
    if (errBody?.detail) {
      detail = typeof errBody.detail === 'string' ? errBody.detail : JSON.stringify(errBody.detail);
    }
  } catch {
    // keep default detail
  }
  return detail;
}

async function performLockedRefresh(): Promise<AuthTokenResponse | null> {
  const tokenBefore = accessToken;
  const runRefresh = async (): Promise<AuthTokenResponse | null> => {
    if (accessToken && accessToken !== tokenBefore && lastSyncedSession) {
      return lastSyncedSession;
    }
    try {
      const resp = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!resp.ok) {
        accessToken = null;
        lastSyncedSession = null;
        broadcastAuth({ type: 'logged_out' });
        return null;
      }
      const data = (await resp.json()) as AuthTokenResponse;
      accessToken = data.access_token;
      lastSyncedSession = data;
      broadcastAuth({ type: 'refreshed', session: data });
      return data;
    } catch {
      accessToken = null;
      lastSyncedSession = null;
      broadcastAuth({ type: 'logged_out' });
      return null;
    }
  };

  if (typeof navigator !== 'undefined' && navigator.locks?.request) {
    return navigator.locks.request('repograph_token_refresh', runRefresh);
  }
  return runRefresh();
}

export async function refreshAccessToken(): Promise<AuthTokenResponse | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = performLockedRefresh().finally(() => {
    refreshInFlight = null;
  });

  return refreshInFlight;
}

async function request<T>(path: string, init?: RequestInit, allowRetry = true): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init?.headers as Record<string, string>) ?? {}),
  };

  if (accessToken && !headers['Authorization']) {
    headers['Authorization'] = `Bearer ${accessToken}`;
  }

  const resp = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers,
  });

  if (resp.status === 401 && allowRetry && !SKIP_REFRESH_PATHS.has(path)) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return request<T>(path, init, false);
    }
    if (onAuthFailure) {
      onAuthFailure();
    }
  }

  if (!resp.ok) {
    const rawRetryAfter = resp.headers.get('retry-after');
    const parsedRetry = rawRetryAfter ? Number.parseInt(rawRetryAfter.trim(), 10) : Number.NaN;
    const retryAfter = Number.isInteger(parsedRetry) && parsedRetry > 0 ? parsedRetry : undefined;
    throw new ApiError(await parseErrorDetail(resp), resp.status, retryAfter);
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  return (await resp.json()) as T;
}

export const apiClient = {
  // Auth
  getAuthStatus: () => request<AuthStatusResponse>('/auth/status'),

  setupAdmin: async (payload: { email: string; display_name: string; password: string }) => {
    const data = await request<AuthTokenResponse>('/auth/setup', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    accessToken = data.access_token;
    return data;
  },

  login: async (payload: { email: string; password: string }) => {
    const data = await request<AuthTokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    accessToken = data.access_token;
    return data;
  },

  register: async (payload: { email: string; display_name: string; password: string }) => {
    const data = await request<AuthTokenResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    accessToken = data.access_token;
    return data;
  },

  refresh: refreshAccessToken,

  logout: async () => {
    try {
      await request<void>('/auth/logout', { method: 'POST' }, false);
    } finally {
      accessToken = null;
      lastSyncedSession = null;
      broadcastAuth({ type: 'logged_out' });
    }
  },

  getMe: () => request<AuthUser>('/auth/me'),

  changePassword: (payload: { current_password: string; new_password: string }) =>
    request<void>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // API Keys
  listApiKeys: () => request<ApiKeyItem[]>('/api-keys'),

  createApiKey: (payload: ApiKeyCreatePayload) =>
    request<ApiKeyCreatedResponse>('/api-keys', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  revokeApiKey: (keyId: string) =>
    request<void>(`/api-keys/${keyId}`, { method: 'DELETE' }),

  // Users (Admin)
  listUsers: () => request<AuthUser[]>('/users'),

  createUser: (payload: UserCreatePayload) =>
    request<AuthUser>('/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateUser: (userId: string, payload: UserUpdatePayload) =>
    request<AuthUser>(`/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteUser: (userId: string) =>
    request<void>(`/users/${userId}`, { method: 'DELETE' }),

  // Repositories
  listRepos: () => request<RepoItem[]>('/repos'),

  registerRepo: (payload: RepoCreatePayload) =>
    request<RepoItem>('/repos', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateRepo: (repoId: string, payload: RepoUpdatePayload) =>
    request<RepoItem>(`/repos/${repoId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  listRepoRuns: (repoId: string) => request<IndexRunItem[]>(`/repos/${repoId}/runs`),

  reindexRepo: (repoId: string, forceFull = false) =>
    request(`/repos/${repoId}/reindex`, {
      method: 'POST',
      body: JSON.stringify({ force_full: forceFull }),
    }),

  deleteRepo: (repoId: string) =>
    request<void>(`/repos/${repoId}`, {
      method: 'DELETE',
    }),

  // Symbols & Graph
  searchSymbols: (params: {
    q: string;
    repoId?: string | null;
    type?: string | null;
    signal?: AbortSignal;
  }) => {
    const qs = new URLSearchParams();
    qs.set('q', params.q);
    if (params.repoId) qs.set('repo_id', params.repoId);
    if (params.type) qs.set('type', params.type);
    qs.set('limit', '30');
    return request<SymbolSearchItem[]>(`/symbols/search?${qs.toString()}`, {
      signal: params.signal,
    });
  },

  getSymbolSource: (nodeId: string, signal?: AbortSignal) =>
    request<SymbolSourceResponse>(`/symbols/${nodeId}/source`, { signal }),

  getOverviewGraph: (repoId?: string | null, signal?: AbortSignal) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    qs.set('limit', '120');
    return request<GraphSubgraphResponse>(`/graph/overview?${qs.toString()}`, { signal });
  },

  getBlastRadius: (params: {
    nodeId: string;
    direction: BlastDirection;
    depth: number;
    signal?: AbortSignal;
  }) => {
    const qs = new URLSearchParams({
      node_id: params.nodeId,
      direction: params.direction,
      depth: String(params.depth),
      max_nodes: '250',
    });
    return request<GraphSubgraphResponse>(`/graph/blast-radius?${qs.toString()}`, {
      signal: params.signal,
    });
  },

  // Diagnostics & AI
  getOrphans: (
    repoId?: string | null,
    opts?: { limit?: number; offset?: number; signal?: AbortSignal }
  ) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    if (opts?.limit !== undefined) qs.set('limit', String(opts.limit));
    if (opts?.offset !== undefined) qs.set('offset', String(opts.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<OrphansResponse>(`/diagnostics/orphans${suffix}`, { signal: opts?.signal });
  },

  getCycles: (
    repoId?: string | null,
    opts?: { limit?: number; offset?: number; signal?: AbortSignal }
  ) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    if (opts?.limit !== undefined) qs.set('limit', String(opts.limit));
    if (opts?.offset !== undefined) qs.set('offset', String(opts.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<CyclesResponse>(`/diagnostics/cycles${suffix}`, { signal: opts?.signal });
  },

  getBridges: (
    repoId?: string | null,
    opts?: { limit?: number; offset?: number; signal?: AbortSignal }
  ) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    if (opts?.limit !== undefined) qs.set('limit', String(opts.limit));
    if (opts?.offset !== undefined) qs.set('offset', String(opts.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<BridgesResponse>(`/diagnostics/bridges${suffix}`, { signal: opts?.signal });
  },

  getAIStatus: (signal?: AbortSignal) => request<AIStatusResponse>('/ai/status', { signal }),

  resetAICircuitBreaker: (provider?: 'gemini' | 'openai') =>
    request<AICircuitResetResponse>('/ai/circuit-breaker/reset', {
      method: 'POST',
      body: JSON.stringify(provider ? { provider } : {}),
    }),

  generateImpactBrief: (params: {
    nodeId: string;
    direction: BlastDirection;
    depth: number;
    maxNodes?: number;
    changeDescription?: string;
    forceRefresh?: boolean;
    signal?: AbortSignal;
  }) =>
    request<ImpactBriefResponse>('/ai/impact-brief', {
      method: 'POST',
      signal: params.signal,
      body: JSON.stringify({
        node_id: params.nodeId,
        direction: params.direction,
        depth: params.depth,
        max_nodes: params.maxNodes ?? 250,
        change_description: params.changeDescription || null,
        force_refresh: Boolean(params.forceRefresh),
      }),
    }),
};
