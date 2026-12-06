import { GitFork, Plus, Search } from 'lucide-react';
import type { RepoItem } from '../types/api';
import { getRepoColor } from '../utils/graphTheme';

interface TopNavBarProps {
  repos: RepoItem[];
  selectedRepoFilter: string | null;
  onSelectRepoFilter: (repoId: string | null) => void;
  onOpenSearch: () => void;
  onOpenAddRepo: () => void;
}

export function TopNavBar({
  repos,
  selectedRepoFilter,
  onSelectRepoFilter,
  onOpenSearch,
  onOpenAddRepo,
}: TopNavBarProps) {
  const orderedNames = repos.map((r) => r.name);

  return (
    <header className="h-14 shrink-0 border-b border-[#222f3e] bg-[#10161e] px-4 flex items-center justify-between gap-4">
      <div className="flex items-center gap-5 min-w-0">
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="w-7 h-7 rounded-md bg-teal-500/15 border border-teal-500/40 flex items-center justify-center text-teal-400">
            <GitFork className="w-4 h-4" />
          </div>
          <div className="flex items-baseline gap-2">
            <h1 className="text-sm font-semibold tracking-tight text-[#e6edf3]">RepoGraph</h1>
            <span className="text-[11px] font-mono text-[#6e8197] hidden sm:inline">
              v1.0
            </span>
          </div>
        </div>

        <button
          id="global-symbol-search-trigger"
          type="button"
          onClick={onOpenSearch}
          className="flex items-center justify-between gap-3 w-64 md:w-80 px-3 py-1.5 rounded-md bg-[#0b0f14] border border-[#243040] hover:border-[#374a62] text-left transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2 text-xs text-[#8b9bb0] truncate">
            <Search className="w-3.5 h-3.5 text-[#6e8197] shrink-0" />
            <span>Search symbols, routes, files...</span>
          </span>
          <kbd className="text-[10px] font-mono text-[#6e8197] bg-[#161f2a] border border-[#243040] px-1.5 py-0.5 rounded shrink-0">
            ⌘K
          </kbd>
        </button>

        <div className="hidden lg:flex items-center gap-1.5 overflow-x-auto">
          <button
            type="button"
            onClick={() => onSelectRepoFilter(null)}
            className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
              selectedRepoFilter === null
                ? 'bg-teal-500/15 text-teal-300 border border-teal-500/40'
                : 'text-[#8b9bb0] hover:text-[#e6edf3] border border-transparent hover:bg-[#17202b]'
            }`}
          >
            All Repos ({repos.length})
          </button>
          {repos.map((repo) => {
            const active = selectedRepoFilter === repo.id;
            const color = getRepoColor(repo.name, orderedNames);
            return (
              <button
                key={repo.id}
                type="button"
                onClick={() => onSelectRepoFilter(active ? null : repo.id)}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer whitespace-nowrap border ${
                  active
                    ? 'bg-[#1a2533] text-[#e6edf3] border-[#384b63]'
                    : 'text-[#8b9bb0] hover:text-[#e6edf3] border-transparent hover:bg-[#17202b]'
                }`}
              >
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                />
                <span>{repo.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      <button
        id="add-repository-button"
        type="button"
        onClick={onOpenAddRepo}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white transition-colors shrink-0 cursor-pointer"
      >
        <Plus className="w-3.5 h-3.5" />
        <span>Add Repository</span>
      </button>
    </header>
  );
}
