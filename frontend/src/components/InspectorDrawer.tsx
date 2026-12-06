import { useEffect, useRef, useState } from 'react';
import { codeToTokens, type ThemedToken } from 'shiki';
import {
  Check,
  ChevronRight,
  Code2,
  Copy,
  Crosshair,
  Sparkles,
} from 'lucide-react';
import { apiClient } from '../api/client';
import type {
  BlastDirection,
  ImpactBriefResponse,
  SymbolSourceResponse,
} from '../types/api';
import { getNodeTypeLabel, getRiskBadgeClasses } from '../utils/graphTheme';

type InspectorTab = 'code' | 'ai';

interface InspectorDrawerProps {
  selectedNodeId: string | null;
  direction: BlastDirection;
  depth: number;
  collapsed: boolean;
  onToggleCollapse: () => void;
  onFocusBlastRadius: (nodeId: string) => void;
}

function mapShikiLang(lang: string): string {
  switch (lang.toLowerCase()) {
    case 'python':
      return 'python';
    case 'tsx':
      return 'tsx';
    case 'typescript':
      return 'typescript';
    case 'jsx':
      return 'jsx';
    case 'javascript':
      return 'javascript';
    default:
      return 'text';
  }
}

export function InspectorDrawer({
  selectedNodeId,
  direction,
  depth,
  collapsed,
  onToggleCollapse,
  onFocusBlastRadius,
}: InspectorDrawerProps) {
  const [activeTab, setActiveTab] = useState<InspectorTab>('code');
  const [sourceData, setSourceData] = useState<SymbolSourceResponse | null>(null);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [tokenLines, setTokenLines] = useState<ThemedToken[][]>([]);

  const [changeDesc, setChangeDesc] = useState('');
  const [brief, setBrief] = useState<ImpactBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const highlightLineRef = useRef<HTMLDivElement>(null);

  // Fetch symbol source whenever selectedNodeId changes
  useEffect(() => {
    if (!selectedNodeId) {
      setSourceData(null);
      setTokenLines([]);
      setBrief(null);
      return;
    }

    let cancelled = false;
    setSourceLoading(true);
    setSourceError(null);
    setBrief(null);
    setBriefError(null);

    apiClient
      .getSymbolSource(selectedNodeId)
      .then(async (data) => {
        if (cancelled) return;
        setSourceData(data);
        try {
          const shikiLang = mapShikiLang(data.language);
          const { tokens } = await codeToTokens(data.code || '', {
            lang: shikiLang as never,
            theme: 'github-dark-default',
          });
          if (!cancelled) setTokenLines(tokens);
        } catch {
          if (!cancelled) setTokenLines([]);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setSourceError(err instanceof Error ? err.message : 'Failed to load symbol source');
        }
      })
      .finally(() => {
        if (!cancelled) setSourceLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedNodeId]);

  // Auto-scroll highlighted line into view
  useEffect(() => {
    if (!sourceLoading && highlightLineRef.current) {
      highlightLineRef.current.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  }, [sourceLoading, sourceData, tokenLines]);

  const handleGenerateBrief = async () => {
    if (!selectedNodeId) return;
    setBriefLoading(true);
    setBriefError(null);
    try {
      const resp = await apiClient.generateImpactBrief({
        nodeId: selectedNodeId,
        direction,
        depth,
        changeDescription: changeDesc.trim() || undefined,
      });
      setBrief(resp);
    } catch (err) {
      setBriefError(err instanceof Error ? err.message : 'Failed to generate impact brief');
    } finally {
      setBriefLoading(false);
    }
  };

  const handleCopyChecklist = async () => {
    if (!brief) return;
    await navigator.clipboard.writeText(brief.migration_checklist_markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (collapsed) {
    return (
      <div className="w-10 shrink-0 border-l border-[#222f3e] bg-[#10161e] flex flex-col items-center py-3">
        <button
          id="expand-inspector-button"
          type="button"
          onClick={onToggleCollapse}
          title="Expand Inspector"
          className="p-1.5 rounded hover:bg-[#1a2432] text-[#8b9bb0] hover:text-[#e6edf3] cursor-pointer"
        >
          <ChevronRight className="w-4 h-4 rotate-180" />
        </button>
      </div>
    );
  }

  return (
    <aside
      id="inspector-drawer"
      className="w-[420px] shrink-0 border-l border-[#222f3e] bg-[#10161e] flex flex-col min-h-0"
    >
      {/* Header + Tabs */}
      <div className="px-3 pt-2.5 pb-0 border-b border-[#222f3e]">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1">
            <button
              id="inspector-tab-code"
              type="button"
              onClick={() => setActiveTab('code')}
              className={`px-3 py-1.5 rounded-t text-xs font-medium flex items-center gap-1.5 border-b-2 transition-colors cursor-pointer ${
                activeTab === 'code'
                  ? 'border-teal-400 text-[#e6edf3] bg-[#151e29]'
                  : 'border-transparent text-[#8b9bb0] hover:text-[#e6edf3]'
              }`}
            >
              <Code2 className="w-3.5 h-3.5" />
              <span>Symbol &amp; Code</span>
            </button>
            <button
              id="inspector-tab-ai"
              type="button"
              onClick={() => setActiveTab('ai')}
              className={`px-3 py-1.5 rounded-t text-xs font-medium flex items-center gap-1.5 border-b-2 transition-colors cursor-pointer ${
                activeTab === 'ai'
                  ? 'border-teal-400 text-[#e6edf3] bg-[#151e29]'
                  : 'border-transparent text-[#8b9bb0] hover:text-[#e6edf3]'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI Impact Brief</span>
            </button>
          </div>
          <button
            id="collapse-inspector-button"
            type="button"
            onClick={onToggleCollapse}
            title="Collapse Inspector"
            className="p-1 rounded hover:bg-[#1a2432] text-[#7c8fa6] hover:text-[#e6edf3] cursor-pointer"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Drawer Content */}
      {!selectedNodeId ? (
        <div className="flex-1 flex items-center justify-center p-6 text-center">
          <div>
            <Code2 className="w-8 h-8 text-[#36475c] mx-auto mb-2" />
            <p className="text-xs font-medium text-[#c7d3e0]">No Symbol Selected</p>
            <p className="mt-1 text-[11px] text-[#6e8197]">
              Click any node on the canvas, search via ⌘K, or choose an item from Diagnostics to
              inspect its exact source code and blast radius.
            </p>
          </div>
        </div>
      ) : activeTab === 'code' ? (
        <div className="flex-1 flex flex-col min-h-0">
          {sourceLoading && (
            <div className="p-4 text-xs text-[#8b9bb0]">Loading symbol details...</div>
          )}
          {sourceError && (
            <div className="m-3 p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {sourceError}
            </div>
          )}
          {sourceData && !sourceLoading && (
            <>
              <div className="p-3.5 border-b border-[#222f3e] space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#0b0f14] border border-[#2a394b] text-teal-300">
                        {getNodeTypeLabel(sourceData.node_type)}
                      </span>
                      <span className="text-[11px] font-mono text-sky-300">
                        {sourceData.repo_name}
                      </span>
                    </div>
                    <h2 className="mt-1 text-sm font-semibold text-[#e6edf3] break-all">
                      {sourceData.name}
                    </h2>
                  </div>
                  <button
                    id="focus-blast-radius-button"
                    type="button"
                    onClick={() => onFocusBlastRadius(sourceData.id)}
                    className="shrink-0 px-2.5 py-1.5 rounded bg-teal-600 hover:bg-teal-500 text-[11px] font-medium text-white flex items-center gap-1 cursor-pointer"
                  >
                    <Crosshair className="w-3 h-3" />
                    <span>Blast Radius</span>
                  </button>
                </div>

                {sourceData.normalized_route && (
                  <div className="px-2.5 py-1 rounded bg-amber-500/10 border border-amber-500/30 text-[11px] font-mono text-amber-300 truncate">
                    {sourceData.normalized_route}
                  </div>
                )}

                <div className="text-[11px] font-mono text-[#7c8fa6] break-all">
                  {sourceData.file_path}:{sourceData.start_line}-{sourceData.end_line}
                </div>

                <div className="grid grid-cols-3 gap-1.5 pt-1">
                  <div className="px-2 py-1.5 rounded bg-[#141b24] border border-[#222f3e]">
                    <div className="text-[10px] text-[#6e8197]">Callers</div>
                    <div className="text-xs font-mono font-semibold text-[#e6edf3]">
                      {sourceData.caller_count}
                    </div>
                  </div>
                  <div className="px-2 py-1.5 rounded bg-[#141b24] border border-[#222f3e]">
                    <div className="text-[10px] text-[#6e8197]">Callees</div>
                    <div className="text-xs font-mono font-semibold text-[#e6edf3]">
                      {sourceData.callee_count}
                    </div>
                  </div>
                  <div className="px-2 py-1.5 rounded bg-[#141b24] border border-[#222f3e]">
                    <div className="text-[10px] text-[#6e8197]">Cross-Repo</div>
                    <div className="text-xs font-mono font-semibold text-amber-300">
                      {sourceData.cross_repo_caller_count + sourceData.cross_repo_callee_count}
                    </div>
                  </div>
                </div>
              </div>

              {/* Syntax-highlighted code viewer */}
              <div
                id="source-code-viewer"
                className="flex-1 overflow-auto bg-[#0b0f14] font-mono text-[12px] leading-[1.55] py-2"
              >
                {(tokenLines.length > 0
                  ? tokenLines
                  : sourceData.code.split('\n').map((line) => [{ content: line, color: '#e6edf3' }])
                ).map((tokens, idx) => {
                  const lineNo = sourceData.context_start_line + idx;
                  const inTargetRange =
                    lineNo >= sourceData.start_line && lineNo <= sourceData.end_line;
                  const isStartLine = lineNo === sourceData.start_line;
                  return (
                    <div
                      key={lineNo}
                      ref={isStartLine ? highlightLineRef : undefined}
                      className={`flex px-3 ${
                        inTargetRange
                          ? 'bg-teal-500/12 border-l-2 border-teal-400'
                          : 'border-l-2 border-transparent'
                      }`}
                    >
                      <span className="w-10 shrink-0 select-none text-right pr-3 text-[#55667a] text-[11px]">
                        {lineNo}
                      </span>
                      <span className="whitespace-pre">
                        {tokens.length === 0 ? (
                          ' '
                        ) : (
                          tokens.map((tok, tIdx) => (
                            <span key={tIdx} style={{ color: tok.color }}>
                              {tok.content}
                            </span>
                          ))
                        )}
                      </span>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto p-3.5 space-y-3.5">
          <div className="space-y-2">
            <label className="block text-[11px] font-medium text-[#9fb0c4]">
              Proposed Change Context (optional)
            </label>
            <textarea
              id="impact-change-description"
              rows={2}
              value={changeDesc}
              onChange={(e) => setChangeDesc(e.target.value)}
              placeholder="e.g. Add required currency field to invoice payload..."
              className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-xs text-[#e6edf3] placeholder-[#5a6b80] focus:outline-none focus:border-teal-500 resize-none"
            />
            <button
              id="generate-impact-brief-button"
              type="button"
              disabled={briefLoading}
              onClick={handleGenerateBrief}
              className="w-full py-2 rounded-md bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-xs font-medium text-white flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>{briefLoading ? 'Analyzing Subgraph...' : 'Generate Impact Brief'}</span>
            </button>
          </div>

          {briefError && (
            <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {briefError}
            </div>
          )}

          {brief && (
            <div id="impact-brief-result" className="space-y-3.5">
              <div className="flex items-center justify-between gap-2">
                <span
                  id="impact-risk-badge"
                  className={`px-2.5 py-1 rounded text-xs font-semibold ${getRiskBadgeClasses(
                    brief.risk_level
                  )}`}
                >
                  {brief.risk_level} Risk
                </span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#141b24] border border-[#243040] text-[#8b9bb0]">
                  {brief.source_mode === 'llm' ? 'Antigravity AI' : 'Graph Rubric'}
                </span>
              </div>

              <p className="text-xs leading-relaxed text-[#c7d3e0]">{brief.summary}</p>

              {brief.impacted_repositories.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#6e8197]">
                    Impacted Repositories
                  </div>
                  <div className="grid grid-cols-1 gap-1.5">
                    {brief.impacted_repositories.map((repo) => (
                      <div
                        key={repo.repo_name}
                        className="px-3 py-2 rounded bg-[#141b24] border border-[#222f3e] flex items-center justify-between text-xs"
                      >
                        <span className="font-medium text-[#e6edf3]">{repo.repo_name}</span>
                        <span className="font-mono text-[11px] text-[#8b9bb0]">
                          {repo.affected_nodes} symbols • {repo.affected_files} files
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#6e8197]">
                  Breaking Risks
                </div>
                <ul className="space-y-1.5">
                  {brief.breaking_risks.map((risk, idx) => (
                    <li
                      key={idx}
                      className="p-2.5 rounded bg-[#141b24] border border-[#222f3e] text-[11px] leading-relaxed text-[#c7d3e0]"
                    >
                      {risk}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6e8197]">
                    PR Migration Checklist
                  </span>
                  <button
                    type="button"
                    onClick={handleCopyChecklist}
                    className="flex items-center gap-1 text-[11px] text-teal-400 hover:text-teal-300 cursor-pointer"
                  >
                    {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    <span>{copied ? 'Copied' : 'Copy MD'}</span>
                  </button>
                </div>
                <pre className="p-3 rounded bg-[#0b0f14] border border-[#222f3e] text-[11px] font-mono text-[#c7d3e0] whitespace-pre-wrap leading-relaxed">
                  {brief.migration_checklist_markdown}
                </pre>
              </div>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
