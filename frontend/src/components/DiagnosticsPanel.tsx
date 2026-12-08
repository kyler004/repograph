import { useState } from 'react';
import {
  RiAlertLine,
  RiGitCommitLine,
  RiLinkM,
  RiLoopLeftLine,
} from '@remixicon/react';
import type { BridgeItem, CycleItem, DeadSymbolItem, OrphanEndpointItem } from '../types/api';

type DiagTab = 'bridges' | 'orphans' | 'dead' | 'cycles';

interface DiagnosticsPanelProps {
  bridges: BridgeItem[];
  orphanedEndpoints: OrphanEndpointItem[];
  deadSymbols: DeadSymbolItem[];
  cycles: CycleItem[];
  selectedNodeId: string | null;
  onSelectNodeId: (nodeId: string) => void;
}

export function DiagnosticsPanel({
  bridges,
  orphanedEndpoints,
  deadSymbols,
  cycles,
  selectedNodeId,
  onSelectNodeId,
}: DiagnosticsPanelProps) {
  const [activeTab, setActiveTab] = useState<DiagTab>('bridges');

  const tabs: Array<{ id: DiagTab; label: string; count: number }> = [
    { id: 'bridges', label: 'Bridges', count: bridges.length },
    { id: 'orphans', label: 'Orphans', count: orphanedEndpoints.length },
    { id: 'dead', label: 'Dead Code', count: deadSymbols.length },
    { id: 'cycles', label: 'Cycles', count: cycles.length },
  ];

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <div className="px-3.5 pt-3 pb-2.5 border-b border-border-hairline">
        <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted mb-2 px-0.5">
          Architectural Diagnostics
        </div>
        <div className="grid grid-cols-2 gap-1">
          {tabs.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`diag-tab-${tab.id}`}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-2 py-1.5 rounded-[var(--radius-sm)] text-[11px] font-medium flex items-center justify-between transition-colors cursor-pointer border ${
                  active
                    ? 'bg-cobalt-600/20 text-ink-primary border-cobalt-400/30'
                    : 'text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.04] border-transparent'
                }`}
              >
                <span className="truncate">{tab.label}</span>
                <span
                  className={`font-mono text-[10px] tabular-nums px-1.5 py-0.5 rounded-[4px] ${
                    active
                      ? 'bg-navy-50/[0.08] text-ink-primary'
                      : 'bg-navy-50/[0.04] text-ink-muted'
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
        {activeTab === 'bridges' && (
          <>
            {bridges.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-ink-muted">
                No cross-repo contracts detected yet.
              </div>
            )}
            {bridges.map((b) => {
              const isSelected = selectedNodeId === b.target.id;
              return (
                <button
                  key={b.edge_id}
                  type="button"
                  onClick={() => onSelectNodeId(b.target.id)}
                  className={`w-full px-2.5 py-2 rounded-[var(--radius-sm)] border text-left transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-surface border-border-subtle'
                      : 'bg-transparent border-transparent hover:bg-surface-subtle'
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-bridge-300 truncate">
                    <RiLinkM className="w-3 h-3 shrink-0 text-bridge-400" />
                    <span className="truncate">{b.server_route}</span>
                  </div>
                  <div className="mt-1 text-[11px] text-ink-secondary flex items-center gap-1 truncate">
                    <span className="truncate">{b.source.repo_name}</span>
                    <span className="text-ink-subtle">→</span>
                    <span className="truncate">{b.target.repo_name}</span>
                  </div>
                  <div className="mt-0.5 text-[10px] font-mono text-ink-muted truncate">
                    {b.source.name} → {b.target.name}
                  </div>
                </button>
              );
            })}
          </>
        )}

        {activeTab === 'orphans' && (
          <>
            {orphanedEndpoints.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-ink-muted">
                All API endpoints have active callers.
              </div>
            )}
            {orphanedEndpoints.map((ep) => {
              const isSelected = selectedNodeId === ep.id;
              return (
                <button
                  key={ep.id}
                  type="button"
                  onClick={() => onSelectNodeId(ep.id)}
                  className={`w-full px-2.5 py-2 rounded-[var(--radius-sm)] border text-left transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-surface border-border-subtle'
                      : 'bg-transparent border-transparent hover:bg-surface-subtle'
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-crimson-300 truncate">
                    <RiAlertLine className="w-3 h-3 shrink-0 text-crimson-400" />
                    <span className="truncate">{ep.normalized_route || ep.name}</span>
                  </div>
                  <div className="mt-1 text-[11px] text-ink-primary truncate">{ep.name}</div>
                  <div className="mt-0.5 text-[10px] font-mono tabular-nums text-ink-muted truncate">
                    {ep.repo_name} · {ep.file_path}:{ep.start_line}
                  </div>
                </button>
              );
            })}
          </>
        )}

        {activeTab === 'dead' && (
          <>
            {deadSymbols.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-ink-muted">
                No unreferenced internal symbols detected.
              </div>
            )}
            {deadSymbols.map((sym) => {
              const isSelected = selectedNodeId === sym.id;
              return (
                <button
                  key={sym.id}
                  type="button"
                  onClick={() => onSelectNodeId(sym.id)}
                  className={`w-full px-2.5 py-2 rounded-[var(--radius-sm)] border text-left transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-surface border-border-subtle'
                      : 'bg-transparent border-transparent hover:bg-surface-subtle'
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-ink-primary truncate">
                    <RiGitCommitLine className="w-3 h-3 shrink-0 text-ink-muted" />
                    <span className="truncate">{sym.name}</span>
                  </div>
                  <div className="mt-0.5 pl-4.5 text-[10px] font-mono tabular-nums text-ink-muted truncate">
                    {sym.repo_name} · {sym.file_path}:{sym.start_line}
                  </div>
                </button>
              );
            })}
          </>
        )}

        {activeTab === 'cycles' && (
          <>
            {cycles.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-ink-muted">
                No circular file dependencies detected.
              </div>
            )}
            {cycles.map((cycle, idx) => (
              <div
                key={`${cycle.repo_name}-${idx}`}
                className="p-2.5 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline space-y-1.5"
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="flex items-center gap-1.5 text-bridge-300 font-medium">
                    <RiLoopLeftLine className="w-3 h-3 text-bridge-400" />
                    Cycle ({cycle.size} files)
                  </span>
                  <span className="font-mono text-[10px] text-ink-muted">{cycle.repo_name}</span>
                </div>
                <div className="space-y-1">
                  {cycle.nodes.map((node) => {
                    const isSelected = selectedNodeId === node.id;
                    return (
                      <button
                        key={node.id}
                        type="button"
                        onClick={() => onSelectNodeId(node.id)}
                        className={`block w-full text-left px-2 py-1 rounded-[4px] text-[10px] font-mono truncate transition-colors cursor-pointer ${
                          isSelected
                            ? 'bg-surface text-ink-primary border border-border-subtle'
                            : 'bg-canvas hover:bg-surface text-ink-secondary hover:text-ink-primary border border-transparent'
                        }`}
                      >
                        {node.file_path}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
