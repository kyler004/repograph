import { RefreshCw, Trash2 } from 'lucide-react';
import type {
  BridgeItem,
  CycleItem,
  DeadSymbolItem,
  OrphanEndpointItem,
  RepoItem,
} from '../types/api';
import { getRepoColor } from '../utils/graphTheme';
import { DiagnosticsPanel } from './DiagnosticsPanel';

interface SidebarProps {
  repos: RepoItem[];
  bridges: BridgeItem[];
  orphanedEndpoints: OrphanEndpointItem[];
  deadSymbols: DeadSymbolItem[];
  cycles: CycleItem[];
  onReindexRepo: (repoId: string) => void;
  onDeleteRepo: (repoId: string) => void;
  onSelectNodeId: (nodeId: string) => void;
}

function StatusDot({ status }: { status: RepoItem['status'] }) {
  if (status === 'ready') {
    return <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" title="Ready" />;
  }
  if (status === 'indexing' || status === 'pending') {
    return (
      <span
        className="w-2 h-2 rounded-full bg-amber-400 animate-pulse shrink-0"
        title={status}
      />
    );
  }
  return <span className="w-2 h-2 rounded-full bg-rose-500 shrink-0" title="Failed" />;
}

export function Sidebar({
  repos,
  bridges,
  orphanedEndpoints,
  deadSymbols,
  cycles,
  onReindexRepo,
  onDeleteRepo,
  onSelectNodeId,
}: SidebarProps) {
  const orderedNames = repos.map((r) => r.name);

  return (
    <aside className="w-[280px] shrink-0 border-r border-[#222f3e] bg-[#10161e] flex flex-col min-h-0">
      <div className="p-3 border-b border-[#222f3e]">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6e8197]">
            Repositories
          </span>
          <span className="text-[11px] font-mono text-[#6e8197]">{repos.length}</span>
        </div>

        <div className="space-y-1.5 max-h-56 overflow-y-auto">
          {repos.length === 0 && (
            <div className="px-2 py-4 text-center text-xs text-[#6e8197]">
              No repositories registered. Click &ldquo;Add Repository&rdquo; to begin.
            </div>
          )}
          {repos.map((repo) => {
            const color = getRepoColor(repo.name, orderedNames);
            return (
              <div
                key={repo.id}
                className="p-2.5 rounded-md bg-[#141b24] border border-[#222f3e]"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className="w-2 h-2 rounded-sm shrink-0"
                      style={{ backgroundColor: color }}
                    />
                    <span className="text-xs font-medium text-[#e6edf3] truncate">
                      {repo.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <StatusDot status={repo.status} />
                    <button
                      type="button"
                      onClick={() => onReindexRepo(repo.id)}
                      title="Re-index repository"
                      className="p-1 rounded hover:bg-[#1e2938] text-[#7c8fa6] hover:text-[#e6edf3] cursor-pointer"
                    >
                      <RefreshCw className="w-3 h-3" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteRepo(repo.id)}
                      title="Remove repository"
                      className="p-1 rounded hover:bg-rose-500/15 text-[#7c8fa6] hover:text-rose-300 cursor-pointer"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>

                <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-[#7c8fa6]">
                  <span>{repo.node_count} nodes</span>
                  <span>{repo.edge_count} edges</span>
                  <span>{repo.endpoint_count} routes</span>
                </div>

                {repo.status === 'failed' && repo.last_error && (
                  <div className="mt-1.5 text-[10px] text-rose-300 truncate" title={repo.last_error}>
                    {repo.last_error}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <DiagnosticsPanel
        bridges={bridges}
        orphanedEndpoints={orphanedEndpoints}
        deadSymbols={deadSymbols}
        cycles={cycles}
        onSelectNodeId={onSelectNodeId}
      />
    </aside>
  );
}
