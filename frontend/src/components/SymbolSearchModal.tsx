import { useEffect, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import { apiClient } from '../api/client';
import type { NodeType, RepoItem, SymbolSearchItem } from '../types/api';
import { getNodeTypeLabel, getRepoColor } from '../utils/graphTheme';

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
    let cancelled = false;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const items = await apiClient.searchSymbols({
          q: query,
          repoId: repoFilter || null,
          type: typeFilter || null,
        });
        if (!cancelled) {
          setResults(items);
          setActiveIndex(0);
        }
      } catch {
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 120);

    return () => {
      cancelled = true;
      clearTimeout(timer);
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
      className="fixed inset-0 z-50 bg-black/65 backdrop-blur-[2px] flex items-start justify-center pt-[10vh] px-4"
      onClick={onClose}
    >
      <div
        id="symbol-search-modal"
        className="w-full max-w-2xl rounded-lg bg-[#121922] border border-[#2a394b] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-[#222f3e]">
          <Search className="w-4 h-4 text-teal-400 shrink-0" />
          <input
            ref={inputRef}
            id="symbol-search-input"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Fuzzy search functions, components, classes, or routes (e.g. create_invoice)..."
            className="w-full bg-transparent text-sm text-[#e6edf3] placeholder-[#6e8197] focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-[#6e8197] hover:text-[#e6edf3] cursor-pointer"
            aria-label="Close search"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 px-4 py-2 bg-[#0e141b] border-b border-[#222f3e]">
          <select
            aria-label="Filter by repository"
            value={repoFilter}
            onChange={(e) => setRepoFilter(e.target.value)}
            className="bg-[#151e29] border border-[#243040] rounded px-2 py-1 text-xs text-[#c7d3e0] focus:outline-none"
          >
            <option value="">All Repositories</option>
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1 flex-wrap">
            {TYPE_OPTIONS.map((opt) => (
              <button
                key={opt.label}
                type="button"
                onClick={() => setTypeFilter(opt.value)}
                className={`px-2 py-0.5 rounded text-[11px] font-medium transition-colors cursor-pointer ${
                  typeFilter === opt.value
                    ? 'bg-teal-500/20 text-teal-300 border border-teal-500/40'
                    : 'text-[#8b9bb0] hover:text-[#e6edf3] border border-transparent'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="max-h-96 overflow-y-auto divide-y divide-[#1b2531]">
          {loading && results.length === 0 && (
            <div className="px-4 py-8 text-center text-xs text-[#6e8197]">Searching index...</div>
          )}
          {!loading && results.length === 0 && (
            <div className="px-4 py-8 text-center text-xs text-[#6e8197]">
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
                  selected ? 'bg-[#1a2432]' : 'hover:bg-[#151e29]'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#0b0f14] border border-[#273547] text-teal-300 shrink-0">
                      {getNodeTypeLabel(item.node_type)}
                    </span>
                    <span className="text-sm font-medium text-[#e6edf3] truncate">
                      {item.name}
                    </span>
                    {item.normalized_route && (
                      <span className="text-[11px] font-mono text-amber-300 truncate">
                        {item.normalized_route}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-[11px] font-mono text-[#7c8fa6] truncate">
                    <span className="flex items-center gap-1 shrink-0">
                      <span
                        className="w-1.5 h-1.5 rounded-full"
                        style={{ backgroundColor: repoColor }}
                      />
                      {item.repo_name}
                    </span>
                    <span>•</span>
                    <span className="truncate">
                      {item.file_path}:{item.start_line}
                    </span>
                  </div>
                </div>
                <span className="text-[11px] font-mono text-[#6e8197] shrink-0">Enter ↵</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
