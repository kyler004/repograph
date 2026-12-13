import {
  RiDeleteBinLine,
  RiGitBranchLine,
  RiRefreshLine,
  RiSettings3Line,
} from '@remixicon/react';
import type {
  BridgeItem,
  CycleItem,
  DeadSymbolItem,
  DiagTab,
  OrphanEndpointItem,
  RepoItem,
  RepoStatus,
} from '../types/api';
import { getRepoColor } from '../utils/graphTheme';
import { DiagnosticsPanel } from './DiagnosticsPanel';
import { StatusDot, type StatusDotState } from './ui';

interface SidebarProps {
  isAdmin: boolean;
  repos: RepoItem[];
  activeDiagTab: DiagTab;
  onDiagTabChange: (tab: DiagTab) => void;
  bridges: BridgeItem[];
  orphanedEndpoints: OrphanEndpointItem[];
  deadSymbols: DeadSymbolItem[];
  cycles: CycleItem[];
  totalBridges?: number;
  totalOrphanedEndpoints?: number;
  totalDeadSymbols?: number;
  totalCycles?: number;
  hasMoreBridges?: boolean;
  hasMoreOrphans?: boolean;
  hasMoreDead?: boolean;
  hasMoreCycles?: boolean;
  diagLoading?: boolean;
  diagLoadingMore?: boolean;
  onLoadMoreDiag?: (tab: DiagTab) => void;
  selectedNodeId: string | null;
  onReindexRepo: (repoId: string) => void;
  onDeleteRepo: (repoId: string) => void;
  onSelectRepoDetails: (repo: RepoItem) => void;
  onSelectNodeId: (nodeId: string) => void;
}

function mapRepoStatusToDot(status: RepoStatus): StatusDotState {
  if (status === 'ready') return 'ready';
  if (status === 'indexing' || status === 'pending') return 'indexing';
  return 'failed';
}

export function Sidebar({
  isAdmin,
  repos,
  activeDiagTab,
  onDiagTabChange,
  bridges,
  orphanedEndpoints,
  deadSymbols,
  cycles,
  totalBridges,
  totalOrphanedEndpoints,
  totalDeadSymbols,
  totalCycles,
  hasMoreBridges,
  hasMoreOrphans,
  hasMoreDead,
  hasMoreCycles,
  diagLoading,
  diagLoadingMore,
  onLoadMoreDiag,
  selectedNodeId,
  onReindexRepo,
  onDeleteRepo,
  onSelectRepoDetails,
  onSelectNodeId,
}: SidebarProps) {
  const orderedNames = repos.map((r) => r.name);

  return (
    <aside className="w-[272px] shrink-0 border-r border-border-hairline bg-shell flex flex-col min-h-0">
      <div className="p-3.5 border-b border-border-hairline">
        <div className="flex items-center justify-between px-1 mb-2">
          <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
            Repositories
          </span>
          <span className="text-[10px] font-mono tabular-nums text-ink-muted">
            {repos.length}
          </span>
        </div>

        <div className="space-y-1 max-h-56 overflow-y-auto">
          {repos.length === 0 && (
            <div className="px-2 py-4 text-center text-xs text-ink-muted">
              {isAdmin
                ? 'No repositories registered. Click “Add Repository” to begin.'
                : 'No repositories registered yet.'}
            </div>
          )}
          {repos.map((repo) => {
            const color = getRepoColor(repo.name, orderedNames);
            const dotState = mapRepoStatusToDot(repo.status);
            return (
              <div
                key={repo.id}
                className="px-2.5 py-2 rounded-[var(--radius-sm)] hover:bg-surface-subtle transition-colors group"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{ backgroundColor: color }}
                    />
                    <span className="text-xs font-medium text-ink-primary truncate">
                      {repo.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <span title={repo.status} className="inline-flex items-center px-0.5">
                      <StatusDot state={dotState} />
                    </span>
                    <button
                      type="button"
                      onClick={() => onSelectRepoDetails(repo)}
                      title="Repository runs & settings"
                      aria-label={`Details for ${repo.name}`}
                      className="p-1 rounded-[4px] hover:bg-surface text-ink-muted hover:text-ink-primary transition-colors cursor-pointer"
                    >
                      <RiSettings3Line className="w-3.5 h-3.5" />
                    </button>
                    {isAdmin && (
                      <>
                        <button
                          type="button"
                          onClick={() => onReindexRepo(repo.id)}
                          title="Re-index repository"
                          aria-label={`Re-index ${repo.name}`}
                          className="p-1 rounded-[4px] hover:bg-surface text-ink-muted hover:text-ink-primary transition-colors cursor-pointer"
                        >
                          <RiRefreshLine className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => onDeleteRepo(repo.id)}
                          title="Remove repository"
                          aria-label={`Remove ${repo.name}`}
                          className="p-1 rounded-[4px] hover:bg-crimson-500/15 text-ink-muted hover:text-crimson-300 transition-colors cursor-pointer"
                        >
                          <RiDeleteBinLine className="w-3.5 h-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                <div className="mt-1 pl-4 flex items-center gap-1.5 text-[10px] font-mono tabular-nums text-ink-muted">
                  <span
                    className="inline-flex items-center gap-1 truncate max-w-[115px]"
                    title={repo.default_branch}
                  >
                    <RiGitBranchLine className="w-2.5 h-2.5 shrink-0 text-ink-subtle" />
                    <span className="truncate">{repo.default_branch}</span>
                  </span>
                  {repo.last_indexed_commit && (
                    <>
                      <span className="text-ink-subtle">·</span>
                      <span title={repo.last_indexed_commit}>
                        {repo.last_indexed_commit.slice(0, 7)}
                      </span>
                    </>
                  )}
                </div>

                <div className="mt-0.5 pl-4 flex items-center gap-1.5 text-[10px] font-mono tabular-nums text-ink-muted">
                  <span>{repo.node_count} nodes</span>
                  <span className="text-ink-subtle">·</span>
                  <span>{repo.edge_count} edges</span>
                  <span className="text-ink-subtle">·</span>
                  <span>{repo.endpoint_count} routes</span>
                </div>

                {repo.status === 'failed' && repo.last_error && (
                  <div
                    className="mt-1 pl-4 text-[11px] text-crimson-300 truncate"
                    title={repo.last_error}
                  >
                    {repo.last_error}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <DiagnosticsPanel
        activeTab={activeDiagTab}
        onTabChange={onDiagTabChange}
        bridges={bridges}
        orphanedEndpoints={orphanedEndpoints}
        deadSymbols={deadSymbols}
        cycles={cycles}
        totalBridges={totalBridges}
        totalOrphanedEndpoints={totalOrphanedEndpoints}
        totalDeadSymbols={totalDeadSymbols}
        totalCycles={totalCycles}
        hasMoreBridges={hasMoreBridges}
        hasMoreOrphans={hasMoreOrphans}
        hasMoreDead={hasMoreDead}
        hasMoreCycles={hasMoreCycles}
        loading={diagLoading}
        loadingMore={diagLoadingMore}
        onLoadMore={onLoadMoreDiag}
        selectedNodeId={selectedNodeId}
        onSelectNodeId={onSelectNodeId}
      />
    </aside>
  );
}
