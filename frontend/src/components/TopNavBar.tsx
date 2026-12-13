import {
  RiAddLine,
  RiGitRepositoryCommitsFill,
  RiLogoutBoxRLine,
  RiSearchLine,
  RiUser3Line,
} from '@remixicon/react';
import type { AuthUser, RepoItem } from '../types/api';
import { getRepoColor } from '../utils/graphTheme';
import { navigate } from '../utils/navigation';
import { Badge, Button, Kbd } from './ui';

interface TopNavBarProps {
  user: AuthUser;
  repos: RepoItem[];
  selectedRepoFilter: string | null;
  onSelectRepoFilter: (repoId: string | null) => void;
  onOpenSearch: () => void;
  onOpenAddRepo: () => void;
  onOpenSettings: () => void;
  onLogout: () => void;
}

export function TopNavBar({
  user,
  repos,
  selectedRepoFilter,
  onSelectRepoFilter,
  onOpenSearch,
  onOpenAddRepo,
  onOpenSettings,
  onLogout,
}: TopNavBarProps) {
  const orderedNames = repos.map((r) => r.name);
  const isAdmin = user.role === 'admin';

  return (
    <header className="h-13 shrink-0 border-b border-border-hairline bg-shell px-4 flex items-center justify-between gap-4">
      <div className="flex items-center gap-4 min-w-0">
        <button
          type="button"
          onClick={() => navigate('/')}
          title="Back to RepoGraph home"
          className="flex items-center gap-2.5 shrink-0 text-left rounded-[7px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70 cursor-pointer hover:opacity-90 transition-opacity"
        >
          <div className="w-7 h-7 rounded-[7px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50 shadow-[var(--shadow-button)]">
            <RiGitRepositoryCommitsFill className="w-3.5 h-3.5" />
          </div>
          <div className="flex items-baseline gap-1.5">
            <h1 className="text-[13px] font-bold tracking-[-0.02em] text-ink-primary">
              RepoGraph
            </h1>
            <span className="text-[10px] font-mono text-ink-muted hidden sm:inline">
              v1.0
            </span>
          </div>
        </button>

        <div className="h-4 w-px bg-border-hairline hidden sm:block shrink-0" />

        <button
          id="global-symbol-search-trigger"
          type="button"
          onClick={onOpenSearch}
          className="flex items-center justify-between gap-3 w-56 md:w-68 px-2.5 py-1.5 rounded-[var(--radius-sm)] bg-canvas border border-border-subtle hover:border-border-strong text-left transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2 text-xs text-ink-muted truncate">
            <RiSearchLine className="w-3.5 h-3.5 text-ink-muted shrink-0" />
            <span>Search symbols, routes, files...</span>
          </span>
          <Kbd className="shrink-0">⌘K</Kbd>
        </button>

        <div className="hidden lg:flex items-center gap-1 overflow-x-auto">
          <button
            type="button"
            onClick={() => onSelectRepoFilter(null)}
            className={`px-2.5 py-1 rounded-[6px] text-xs font-medium transition-colors cursor-pointer whitespace-nowrap border ${
              selectedRepoFilter === null
                ? 'bg-cobalt-600/22 text-ink-primary border-cobalt-400/30'
                : 'text-ink-muted hover:text-ink-primary border-transparent hover:bg-navy-50/[0.04]'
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
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-[6px] text-xs font-medium transition-colors cursor-pointer whitespace-nowrap border ${
                  active
                    ? 'bg-cobalt-600/22 text-ink-primary border-cobalt-400/30'
                    : 'text-ink-muted hover:text-ink-primary border-transparent hover:bg-navy-50/[0.04]'
                }`}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                />
                <span>{repo.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        {isAdmin && (
          <Button
            id="add-repository-button"
            size="sm"
            variant="primary"
            leadingIcon={<RiAddLine className="w-3.5 h-3.5" />}
            onClick={onOpenAddRepo}
          >
            Add Repository
          </Button>
        )}

        <button
          id="account-settings-button"
          type="button"
          onClick={onOpenSettings}
          title="Account, API Keys & Access"
          className="h-8 px-2.5 rounded-[var(--radius-sm)] bg-surface-subtle hover:bg-surface border border-border-subtle hover:border-border-strong flex items-center gap-2 transition-colors cursor-pointer"
        >
          <RiUser3Line className="w-3.5 h-3.5 text-ink-muted shrink-0" />
          <span className="text-xs font-medium text-ink-primary max-w-28 truncate hidden sm:inline">
            {user.display_name}
          </span>
          <Badge variant={isAdmin ? 'cobalt' : 'navy'} mono>
            {user.role}
          </Badge>
        </button>

        <Button
          id="logout-button"
          size="icon"
          variant="ghost"
          aria-label="Sign out"
          title="Sign out"
          onClick={onLogout}
        >
          <RiLogoutBoxRLine className="w-4 h-4" />
        </Button>
      </div>
    </header>
  );
}
