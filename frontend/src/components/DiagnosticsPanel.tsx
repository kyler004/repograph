import { useState } from 'react';
import { AlertTriangle, GitCommitHorizontal, Link2, RefreshCw } from 'lucide-react';
import type { BridgeItem, CycleItem, DeadSymbolItem, OrphanEndpointItem } from '../types/api';

type DiagTab = 'bridges' | 'orphans' | 'dead' | 'cycles';

interface DiagnosticsPanelProps {
  bridges: BridgeItem[];
  orphanedEndpoints: OrphanEndpointItem[];
  deadSymbols: DeadSymbolItem[];
  cycles: CycleItem[];
  onSelectNodeId: (nodeId: string) => void;
}

export function DiagnosticsPanel({
  bridges,
  orphanedEndpoints,
  deadSymbols,
  cycles,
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
      <div className="px-3 pt-3 pb-2 border-b border-[#222f3e]">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#6e8197] mb-2">
          Architectural Diagnostics
        </div>
        <div className="grid grid-cols-2 gap-1">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              id={`diag-tab-${tab.id}`}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-2 py-1.5 rounded text-[11px] font-medium flex items-center justify-between transition-colors cursor-pointer ${
                activeTab === tab.id
                  ? 'bg-[#192330] text-teal-300 border border-[#2d3e52]'
                  : 'text-[#8b9bb0] hover:text-[#e6edf3] hover:bg-[#141c26] border border-transparent'
              }`}
            >
              <span className="truncate">{tab.label}</span>
              <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#0b0f14] text-[#8b9bb0]">
                {tab.count}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
        {activeTab === 'bridges' && (
          <>
            {bridges.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-[#6e8197]">
                No cross-repo contracts detected yet.
              </div>
            )}
            {bridges.map((b) => (
              <button
                key={b.edge_id}
                type="button"
                onClick={() => onSelectNodeId(b.target.id)}
                className="w-full p-2.5 rounded-md bg-[#141b24] hover:bg-[#192330] border border-[#222f3e] text-left transition-colors cursor-pointer"
              >
                <div className="flex items-center gap-1.5 text-[11px] font-mono text-amber-300 truncate">
                  <Link2 className="w-3 h-3 shrink-0" />
                  <span className="truncate">{b.server_route}</span>
                </div>
                <div className="mt-1.5 text-[11px] text-[#c7d3e0] flex items-center gap-1 truncate">
                  <span className="text-sky-300 truncate">{b.source.repo_name}</span>
                  <span className="text-[#6e8197]">→</span>
                  <span className="text-teal-300 truncate">{b.target.repo_name}</span>
                </div>
                <div className="mt-0.5 text-[10px] font-mono text-[#7c8fa6] truncate">
                  {b.source.name} → {b.target.name}
                </div>
              </button>
            ))}
          </>
        )}

        {activeTab === 'orphans' && (
          <>
            {orphanedEndpoints.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-[#6e8197]">
                All API endpoints have active callers.
              </div>
            )}
            {orphanedEndpoints.map((ep) => (
              <button
                key={ep.id}
                type="button"
                onClick={() => onSelectNodeId(ep.id)}
                className="w-full p-2.5 rounded-md bg-[#141b24] hover:bg-[#192330] border border-[#222f3e] text-left transition-colors cursor-pointer"
              >
                <div className="flex items-center gap-1.5 text-[11px] font-mono text-rose-300 truncate">
                  <AlertTriangle className="w-3 h-3 shrink-0" />
                  <span className="truncate">{ep.normalized_route || ep.name}</span>
                </div>
                <div className="mt-1 text-[11px] text-[#c7d3e0] truncate">{ep.name}</div>
                <div className="mt-0.5 text-[10px] font-mono text-[#7c8fa6] truncate">
                  {ep.repo_name} • {ep.file_path}:{ep.start_line}
                </div>
              </button>
            ))}
          </>
        )}

        {activeTab === 'dead' && (
          <>
            {deadSymbols.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-[#6e8197]">
                No unreferenced internal symbols detected.
              </div>
            )}
            {deadSymbols.map((sym) => (
              <button
                key={sym.id}
                type="button"
                onClick={() => onSelectNodeId(sym.id)}
                className="w-full p-2.5 rounded-md bg-[#141b24] hover:bg-[#192330] border border-[#222f3e] text-left transition-colors cursor-pointer"
              >
                <div className="flex items-center gap-1.5 text-[11px] font-mono text-orange-300 truncate">
                  <GitCommitHorizontal className="w-3 h-3 shrink-0" />
                  <span className="truncate">{sym.name}</span>
                </div>
                <div className="mt-0.5 text-[10px] font-mono text-[#7c8fa6] truncate">
                  {sym.repo_name} • {sym.file_path}:{sym.start_line}
                </div>
              </button>
            ))}
          </>
        )}

        {activeTab === 'cycles' && (
          <>
            {cycles.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-[#6e8197]">
                No circular file dependencies detected.
              </div>
            )}
            {cycles.map((cycle, idx) => (
              <div
                key={`${cycle.repo_name}-${idx}`}
                className="p-2.5 rounded-md bg-[#141b24] border border-[#222f3e] space-y-1.5"
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="flex items-center gap-1.5 text-amber-300 font-medium">
                    <RefreshCw className="w-3 h-3" />
                    Cycle ({cycle.size} files)
                  </span>
                  <span className="font-mono text-[10px] text-[#7c8fa6]">{cycle.repo_name}</span>
                </div>
                <div className="space-y-1">
                  {cycle.nodes.map((node) => (
                    <button
                      key={node.id}
                      type="button"
                      onClick={() => onSelectNodeId(node.id)}
                      className="block w-full text-left px-2 py-1 rounded bg-[#0b0f14] hover:bg-[#1b2430] text-[10px] font-mono text-[#c7d3e0] truncate cursor-pointer"
                    >
                      {node.file_path}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
