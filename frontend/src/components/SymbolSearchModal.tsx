import { useEffect, useRef, useState } from 'react';
import { RiCloseLine, RiSearchLine } from '@remixicon/react';
import { apiClient } from '../api/client';
import type { NodeType, RepoItem, SymbolSearchItem } from '../types/api';
import { getNodeTypeLabel, getRepoColor } from '../utils/graphTheme';
import { Badge, Kbd, Select } from './ui';

interface SymbolSearchModalProps {
  open: boolean;
  repos: RepoItem[];
  onClose: () => void;
  onSelectSymbol: (symbol: SymbolSearchItem) => void;
}

const TYPE_OPTIONS: Array<{ label: string; value: NodeType | '' }> = [
  { label: 'All Types', value: '' },
  { label: 'Endpoints', value: 'api_endpoint' },
  { label: 'Functions', value: 'function' },
  { label: 'Components', value: 'component' },
  { label: 'Classes', value: 'class' },
  { label: 'Files', value: 'file' },
];

export function SymbolSearchModal({
  open,
  repos,
  onClose,
  onSelectSymbol,
}: SymbolSearchModalProps) {
  const [query, setQuery] = useState('');
  const [repoFilter, setRepoFilter] = useState<string>('');
  const [typeFilter, setTypeFilter] = useState<NodeType | ''>('');
  const [results, setResults] = useState<SymbolSearchItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const orderedRepoNames = repos.map((r) => r.name);

  useEffect(() => {
    if (!open) return;
    setTimeout(() => inputRef.current?.focus(), 20);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    let cancelled = false;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const items = await apiClient.searchSymbols({
          q: query,
          repoId: repoFilter || null,
          type: typeFilter || null,
          signal: controller.signal,
        });
        if (!cancelled) {
          setResults(items);
          setActiveIndex(0);
        }
      } catch (err) {
        if (!cancelled && (err as { name?: string })?.name !== 'AbortError') {
          setResults([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 120);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, repoFilter, typeFilter]);

  if (!open) return null;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => Math.min(results.length - 1, prev + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => Math.max(0, prev - 1));
    } else if (e.key === 'Enter' && results[activeIndex]) {
      e.preventDefault();
      onSelectSymbol(results[activeIndex]);
      onClose();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-canvas/75 backdrop-blur-xs flex items-start justify-center pt-[10vh] px-4"
      onClick={onClose}
    >
      <div
        id="symbol-search-modal"
        className="w-full max-w-2xl rounded-[var(--radius-lg)] bg-surface border border-border-subtle shadow-[var(--shadow-modal)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-border-hairline">
          <RiSearchLine className="w-4 h-4 text-ink-muted shrink-0" />
          <input
            ref={inputRef}
            id="symbol-search-input"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Fuzzy search functions, components, classes, or routes (e.g. create_invoice)..."
            className="w-full bg-transparent text-sm text-ink-primary placeholder:text-ink-subtle focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-[4px] text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.05] transition-colors cursor-pointer"
            aria-label="Close search"
          >
            <RiCloseLine className="w-4 h-4" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 px-4 py-2 bg-shell border-b border-border-hairline">
          <Select
            aria-label="Filter by repository"
            value={repoFilter}
            onChange={(e) => setRepoFilter(e.target.value)}
            className="h-8 text-xs"
          >
            <option value="">All Repositories</option>
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </Select>

          <div className="flex items-center gap-1 flex-wrap">
            {TYPE_OPTIONS.map((opt) => (
              <button
                key={opt.label}
                type="button"
                onClick={() => setTypeFilter(opt.value)}
                className={`px-2 py-1 rounded-[5px] text-[11px] font-medium transition-colors cursor-pointer border ${
                  typeFilter === opt.value
                    ? 'bg-cobalt-600/22 text-ink-primary border-cobalt-400/30'
                    : 'text-ink-muted hover:text-ink-primary border-transparent hover:bg-navy-50/[0.04]'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="max-h-96 overflow-y-auto divide-y divide-border-hairline">
          {loading && results.length === 0 && (
            <div className="px-4 py-8 text-center text-xs text-ink-muted">
              Searching index...
            </div>
          )}
          {!loading && results.length === 0 && (
            <div className="px-4 py-8 text-center text-xs text-ink-muted">
              No matching symbols found.
            </div>
          )}
          {results.map((item, idx) => {
            const repoColor = getRepoColor(item.repo_name, orderedRepoNames);
            const selected = idx === activeIndex;
            return (
              <button
                key={item.id}
                type="button"
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => {
                  onSelectSymbol(item);
                  onClose();
                }}
                className={`w-full px-4 py-2.5 flex items-center justify-between gap-3 text-left transition-colors cursor-pointer ${
                  selected ? 'bg-surface-raised' : 'hover:bg-surface-subtle'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Badge variant="navy" mono className="shrink-0">
                      {getNodeTypeLabel(item.node_type)}
                    </Badge>
                    <span className="text-sm font-medium text-ink-primary truncate">
                      {item.name}
                    </span>
                    {item.normalized_route && (
                      <span className="text-[11px] font-mono text-bridge-300 truncate">
                        {item.normalized_route}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-[11px] font-mono tabular-nums text-ink-muted truncate">
                    <span className="flex items-center gap-1.5 shrink-0">
                      <span
                        className="w-1.5 h-1.5 rounded-full"
                        style={{ backgroundColor: repoColor }}
                      />
                      {item.repo_name}
                    </span>
                    <span className="text-ink-subtle">·</span>
                    <span className="truncate">
                      {item.file_path}:{item.start_line}
                    </span>
                  </div>
                </div>
                <Kbd className="shrink-0">↵</Kbd>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
