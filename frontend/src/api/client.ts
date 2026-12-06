import type {
  BlastDirection,
  BridgesResponse,
  CyclesResponse,
  GraphSubgraphResponse,
  ImpactBriefResponse,
  OrphansResponse,
  RepoCreatePayload,
  RepoItem,
  SymbolSearchItem,
  SymbolSourceResponse,
} from '../types/api';

const BASE = '/api/v1';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === 'string' ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  return (await resp.json()) as T;
}

export const apiClient = {
  listRepos: () => request<RepoItem[]>('/repos'),

  registerRepo: (payload: RepoCreatePayload) =>
    request<RepoItem>('/repos', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  reindexRepo: (repoId: string, forceFull = false) =>
    request(`/repos/${repoId}/reindex`, {
      method: 'POST',
      body: JSON.stringify({ force_full: forceFull }),
    }),

  deleteRepo: (repoId: string) =>
    request<void>(`/repos/${repoId}`, {
      method: 'DELETE',
    }),

  searchSymbols: (params: { q: string; repoId?: string | null; type?: string | null }) => {
    const qs = new URLSearchParams();
    qs.set('q', params.q);
    if (params.repoId) qs.set('repo_id', params.repoId);
    if (params.type) qs.set('type', params.type);
    qs.set('limit', '30');
    return request<SymbolSearchItem[]>(`/symbols/search?${qs.toString()}`);
  },

  getSymbolSource: (nodeId: string) => request<SymbolSourceResponse>(`/symbols/${nodeId}/source`),

  getOverviewGraph: (repoId?: string | null) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    qs.set('limit', '120');
    return request<GraphSubgraphResponse>(`/graph/overview?${qs.toString()}`);
  },

  getBlastRadius: (params: {
    nodeId: string;
    direction: BlastDirection;
    depth: number;
  }) => {
    const qs = new URLSearchParams({
      node_id: params.nodeId,
      direction: params.direction,
      depth: String(params.depth),
      max_nodes: '250',
    });
    return request<GraphSubgraphResponse>(`/graph/blast-radius?${qs.toString()}`);
  },

  getOrphans: (repoId?: string | null) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<OrphansResponse>(`/diagnostics/orphans${suffix}`);
  },

  getCycles: (repoId?: string | null) => {
    const qs = new URLSearchParams();
    if (repoId) qs.set('repo_id', repoId);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<CyclesResponse>(`/diagnostics/cycles${suffix}`);
  },

  getBridges: () => request<BridgesResponse>('/diagnostics/bridges'),

  generateImpactBrief: (params: {
    nodeId: string;
    direction: BlastDirection;
    depth: number;
    changeDescription?: string;
  }) =>
    request<ImpactBriefResponse>('/ai/impact-brief', {
      method: 'POST',
      body: JSON.stringify({
        node_id: params.nodeId,
        direction: params.direction,
        depth: params.depth,
        change_description: params.changeDescription || null,
      }),
    }),
};
