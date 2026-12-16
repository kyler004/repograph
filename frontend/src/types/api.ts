export type RepoStatus = 'pending' | 'indexing' | 'ready' | 'failed';
export type NodeType = 'file' | 'class' | 'function' | 'component' | 'api_endpoint';
export type EdgeType = 'IMPORTS' | 'CALLS' | 'INHERITS' | 'CALLS_API';
export type BlastDirection = 'upstream' | 'downstream' | 'both';
export type LayoutMode = 'hierarchical' | 'force';
export type RiskLevel = 'Low' | 'Medium' | 'High' | 'Critical';

export interface RepoItem {
  id: string;
  name: string;
  git_url: string;
  default_branch: string;
  last_indexed_commit: string | null;
  status: RepoStatus;
  last_error: string | null;
  node_count: number;
  edge_count: number;
  endpoint_count: number;
  has_auth_token: boolean;
  has_webhook_secret: boolean;
  created_at: string;
  updated_at: string;
}

export interface RepoCreatePayload {
  name: string;
  git_url: string;
  default_branch: string;
  auth_token?: string | null;
  webhook_secret?: string | null;
}

export interface RepoUpdatePayload {
  name?: string;
  git_url?: string;
  default_branch?: string;
  auth_token?: string;
  webhook_secret?: string;
  clear_auth_token?: boolean;
  clear_webhook_secret?: boolean;
  reindex?: boolean;
}

export interface IndexRunItem {
  id: string;
  repo_id: string;
  trigger: string;
  commit_sha: string | null;
  status: string;
  files_scanned: number;
  files_changed: number;
  nodes_upserted: number;
  edges_created: number;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface GraphNodeItem {
  id: string;
  repo_id: string;
  repo_name: string;
  node_type: NodeType;
  name: string;
  qualified_name: string;
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  signature: string | null;
  normalized_route: string | null;
  depth: number;
  metadata: Record<string, unknown>;
}

export interface GraphEdgeItem {
  id: string;
  source_node_id: string;
  target_node_id: string;
  edge_type: EdgeType;
  is_cross_repo: boolean;
  call_site_line: number | null;
  confidence: number;
  metadata: Record<string, unknown>;
}

export interface BlastRadiusMetrics {
  total_nodes: number;
  total_edges: number;
  impacted_repos: string[];
  cross_repo_edges: number;
  max_hop_reached: number;
  query_time_ms: number;
  truncated: boolean;
}

export interface GraphSubgraphResponse {
  target_node_id?: string;
  direction?: BlastDirection;
  depth?: number;
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  metrics: BlastRadiusMetrics;
}

export interface SymbolSearchItem {
  id: string;
  repo_id: string;
  repo_name: string;
  node_type: NodeType;
  name: string;
  qualified_name: string;
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  signature: string | null;
  normalized_route: string | null;
  score: number;
}

export interface SymbolSourceResponse {
  id: string;
  repo_id: string;
  repo_name: string;
  node_type: NodeType;
  name: string;
  qualified_name: string;
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  signature: string | null;
  normalized_route: string | null;
  context_start_line: number;
  context_end_line: number;
  total_file_lines: number;
  code: string;
  caller_count: number;
  callee_count: number;
  cross_repo_caller_count: number;
  cross_repo_callee_count: number;
  source_url: string | null;
}

export interface OrphanEndpointItem {
  id: string;
  repo_id: string;
  repo_name: string;
  name: string;
  qualified_name: string;
  file_path: string;
  start_line: number;
  end_line: number;
  normalized_route: string | null;
}

export interface DeadSymbolItem {
  id: string;
  repo_id: string;
  repo_name: string;
  node_type: NodeType;
  name: string;
  qualified_name: string;
  file_path: string;
  start_line: number;
  end_line: number;
}

export type DiagTab = 'bridges' | 'orphans' | 'dead' | 'cycles';

export interface OrphansResponse {
  orphaned_endpoints: OrphanEndpointItem[];
  dead_symbols: DeadSymbolItem[];
  total_orphaned_endpoints?: number;
  total_dead_symbols?: number;
  has_more_endpoints?: boolean;
  has_more_dead_symbols?: boolean;
}

export interface CycleNodeItem {
  id: string;
  repo_id: string;
  repo_name: string;
  name: string;
  qualified_name: string;
  file_path: string;
}

export interface CycleItem {
  size: number;
  repo_name: string;
  nodes: CycleNodeItem[];
}

export interface CyclesResponse {
  cycles: CycleItem[];
  total_cycles?: number;
  has_more?: boolean;
}

export interface BridgeNodeSummary {
  id: string;
  repo_id: string;
  repo_name: string;
  node_type: NodeType;
  name: string;
  qualified_name: string;
  file_path: string;
  start_line: number;
  normalized_route: string | null;
}

export interface BridgeItem {
  edge_id: string;
  edge_type: EdgeType;
  call_site_line: number | null;
  confidence: number;
  client_route: string | null;
  server_route: string | null;
  source: BridgeNodeSummary;
  target: BridgeNodeSummary;
}

export interface BridgesResponse {
  bridges: BridgeItem[];
  total_bridges?: number;
  has_more?: boolean;
}

export interface ImpactedRepoSummary {
  repo_name: string;
  affected_nodes: number;
  affected_files: number;
  direct_callers: number;
}

export type AIProvider = 'gemini' | 'openai' | 'heuristic';

export interface ImpactBriefResponse {
  node_id: string;
  qualified_name: string;
  risk_level: RiskLevel;
  source_mode: 'llm' | 'heuristic';
  provider?: AIProvider | null;
  model?: string | null;
  summary: string;
  impacted_repositories: ImpactedRepoSummary[];
  breaking_risks: string[];
  migration_checklist_markdown: string;
  total_impacted_nodes: number;
  cross_repo_edges: number;
  truncated?: boolean;
  cached?: boolean;
}

export interface AIProviderStatus {
  provider: 'gemini' | 'openai';
  model: string;
  circuit_open: boolean;
  circuit_retry_after_seconds?: number | null;
}

export interface AIStatusResponse {
  mode: 'auto' | 'gemini' | 'openai' | 'heuristic';
  effective_mode: 'llm' | 'heuristic';
  configured_providers: AIProviderStatus[];
  fallback_mode: 'heuristic';
  prompt_version: string;
  max_nodes_default: number;
  rate_limit_per_minute: number;
  max_concurrent_requests: number;
  cache_ttl_seconds: number;
}

export interface AICircuitResetResponse {
  reset_providers: Array<'gemini' | 'openai'>;
  status: AIStatusResponse;
}

export type UserRole = 'admin' | 'viewer';

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  auth_provider: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthStatusResponse {
  setup_required: boolean;
  allow_self_registration: boolean;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export interface ApiKeyItem {
  id: string;
  user_id: string;
  name: string;
  key_prefix: string;
  scope_role: UserRole;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface ApiKeyCreatedResponse extends ApiKeyItem {
  api_key: string;
}

export interface ApiKeyCreatePayload {
  name: string;
  scope_role: UserRole;
  expires_in_days: number | null;
}

export interface UserCreatePayload {
  email: string;
  display_name: string;
  password: string;
  role: UserRole;
}

export interface UserUpdatePayload {
  display_name?: string;
  role?: UserRole;
  is_active?: boolean;
  password?: string;
}
