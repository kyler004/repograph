import { useEffect, useRef, useState } from 'react';
import { createHighlighterCore, type HighlighterCore, type ThemedToken } from 'shiki/core';
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript';
import {
  RiArrowLeftSLine,
  RiArrowRightSLine,
  RiCheckLine,
  RiCodeSSlashLine,
  RiExternalLinkLine,
  RiFileCopyLine,
  RiFocus3Line,
  RiSparkling2Fill,
  RiSparkling2Line,
} from '@remixicon/react';
import { apiClient } from '../api/client';
import type {
  BlastDirection,
  ImpactBriefResponse,
  SymbolSourceResponse,
} from '../types/api';
import {
  getBriefProviderLabel,
  getNodeTypeLabel,
  getRiskBadgeVariant,
} from '../utils/graphTheme';
import {
  AlertBanner,
  Badge,
  Button,
  FieldLabel,
  Kbd,
  MetricTile,
  Textarea,
  UnderlineTabs,
} from './ui';

type InspectorTab = 'code' | 'ai';
type ShikiLang = 'python' | 'typescript' | 'tsx' | 'javascript' | 'jsx' | 'text';

let highlighterPromise: Promise<HighlighterCore> | null = null;

function getCodeHighlighter(): Promise<HighlighterCore> {
  if (!highlighterPromise) {
    highlighterPromise = createHighlighterCore({
      themes: [import('shiki/dist/themes/github-dark-default.mjs')],
      langs: [
        import('shiki/dist/langs/python.mjs'),
        import('shiki/dist/langs/typescript.mjs'),
        import('shiki/dist/langs/tsx.mjs'),
        import('shiki/dist/langs/javascript.mjs'),
        import('shiki/dist/langs/jsx.mjs'),
      ],
      engine: createJavaScriptRegexEngine(),
    });
  }
  return highlighterPromise;
}

interface InspectorDrawerProps {
  selectedNodeId: string | null;
  direction: BlastDirection;
  depth: number;
  collapsed: boolean;
  onToggleCollapse: () => void;
  onFocusBlastRadius: (nodeId: string) => void;
}

function mapShikiLang(lang: string): ShikiLang {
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
  const [briefSnapshot, setBriefSnapshot] = useState<{
    nodeId: string;
    direction: BlastDirection;
    depth: number;
  } | null>(null);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState<string | null>(null);

  const highlightLineRef = useRef<HTMLDivElement>(null);
  const briefAbortRef = useRef<AbortController | null>(null);
  const briefRequestIdRef = useRef(0);
  const copyTimeoutRef = useRef<number | null>(null);

  // Abort in-flight brief requests and clear timers on unmount
  useEffect(() => {
    return () => {
      briefAbortRef.current?.abort();
      briefAbortRef.current = null;
      if (copyTimeoutRef.current !== null) {
        window.clearTimeout(copyTimeoutRef.current);
        copyTimeoutRef.current = null;
      }
    };
  }, []);

  // Fetch symbol source and cancel/reset AI brief state whenever selectedNodeId changes
  useEffect(() => {
    briefAbortRef.current?.abort();
    briefAbortRef.current = null;
    briefRequestIdRef.current += 1;
    if (copyTimeoutRef.current !== null) {
      window.clearTimeout(copyTimeoutRef.current);
      copyTimeoutRef.current = null;
    }
    setBrief(null);
    setBriefError(null);
    setBriefLoading(false);
    setBriefSnapshot(null);
    setChangeDesc('');
    setCopied(false);
    setCopyError(null);

    if (!selectedNodeId) {
      setSourceData(null);
      setTokenLines([]);
      return;
    }

    const controller = new AbortController();
    let cancelled = false;
    setSourceLoading(true);
    setSourceError(null);

    apiClient
      .getSymbolSource(selectedNodeId, controller.signal)
      .then(async (data) => {
        if (cancelled) return;
        setSourceData(data);
        try {
          const shikiLang = mapShikiLang(data.language);
          if (shikiLang === 'text') {
            if (!cancelled) setTokenLines([]);
          } else {
            const highlighter = await getCodeHighlighter();
            const { tokens } = highlighter.codeToTokens(data.code || '', {
              lang: shikiLang,
              theme: 'github-dark-default',
            });
            if (!cancelled) setTokenLines(tokens);
          }
        } catch {
          if (!cancelled) setTokenLines([]);
        }
      })
      .catch((err) => {
        if (!cancelled && (err as { name?: string })?.name !== 'AbortError') {
          setSourceError(err instanceof Error ? err.message : 'Failed to load symbol source');
        }
      })
      .finally(() => {
        if (!cancelled) setSourceLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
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
    briefAbortRef.current?.abort();
    const controller = new AbortController();
    briefAbortRef.current = controller;
    const requestId = ++briefRequestIdRef.current;
    const reqNodeId = selectedNodeId;
    const reqDirection = direction;
    const reqDepth = depth;

    setBriefLoading(true);
    setBriefError(null);
    try {
      const resp = await apiClient.generateImpactBrief({
        nodeId: reqNodeId,
        direction: reqDirection,
        depth: reqDepth,
        maxNodes: 250,
        changeDescription: changeDesc.trim() || undefined,
        signal: controller.signal,
      });
      if (requestId !== briefRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      setBrief(resp);
      setBriefSnapshot({ nodeId: reqNodeId, direction: reqDirection, depth: reqDepth });
    } catch (err) {
      const isAbort =
        controller.signal.aborted ||
        (err instanceof DOMException && err.name === 'AbortError') ||
        (err as { name?: string })?.name === 'AbortError';
      if (!isAbort && requestId === briefRequestIdRef.current) {
        setBriefError(err instanceof Error ? err.message : 'Failed to generate impact brief');
      }
    } finally {
      if (requestId === briefRequestIdRef.current) {
        if (briefAbortRef.current === controller) {
          briefAbortRef.current = null;
        }
        setBriefLoading(false);
      }
    }
  };

  const handleCopyChecklist = async () => {
    if (!brief) return;
    const text = brief.migration_checklist_markdown;
    let copiedOk = false;

    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copiedOk = true;
      } catch {
        copiedOk = false;
      }
    }

    if (!copiedOk && typeof document !== 'undefined') {
      const textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.setAttribute('readonly', '');
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      textarea.style.pointerEvents = 'none';
      document.body.appendChild(textarea);
      try {
        textarea.select();
        copiedOk = document.execCommand('copy');
      } catch {
        copiedOk = false;
      } finally {
        document.body.removeChild(textarea);
      }
    }

    if (copyTimeoutRef.current !== null) {
      window.clearTimeout(copyTimeoutRef.current);
      copyTimeoutRef.current = null;
    }

    if (copiedOk) {
      setCopyError(null);
      setCopied(true);
      copyTimeoutRef.current = window.setTimeout(() => {
        setCopied(false);
        copyTimeoutRef.current = null;
      }, 1800);
    } else {
      setCopied(false);
      setCopyError('Clipboard access unavailable — select and copy manually.');
    }
  };

  if (collapsed) {
    return (
      <div className="w-10 shrink-0 border-l border-border-hairline bg-shell flex flex-col items-center py-3">
        <Button
          id="expand-inspector-button"
          size="icon"
          variant="ghost"
          onClick={onToggleCollapse}
          title="Expand Inspector"
          aria-label="Expand Inspector"
        >
          <RiArrowLeftSLine className="w-4 h-4" />
        </Button>
      </div>
    );
  }

  const crossRepoTotal = sourceData
    ? sourceData.cross_repo_caller_count + sourceData.cross_repo_callee_count
    : 0;

  return (
    <aside
      id="inspector-drawer"
      className="w-[420px] shrink-0 border-l border-border-hairline bg-shell flex flex-col min-h-0"
    >
      {/* Header + Tabs */}
      <div className="px-4 pt-3 border-b border-border-hairline flex items-center justify-between gap-2">
        <UnderlineTabs
          className="border-b-0"
          activeId={activeTab}
          onChange={setActiveTab}
          tabs={[
            {
              id: 'code',
              buttonId: 'inspector-tab-code',
              label: 'Symbol & Code',
              icon: <RiCodeSSlashLine className="w-3.5 h-3.5" />,
            },
            {
              id: 'ai',
              buttonId: 'inspector-tab-ai',
              label: 'AI Impact Brief',
              icon: <RiSparkling2Line className="w-3.5 h-3.5" />,
            },
          ]}
        />
        <Button
          id="collapse-inspector-button"
          size="icon"
          variant="ghost"
          className="mb-1.5 h-7 w-7"
          onClick={onToggleCollapse}
          title="Collapse Inspector"
          aria-label="Collapse Inspector"
        >
          <RiArrowRightSLine className="w-4 h-4" />
        </Button>
      </div>

      {/* Drawer Content */}
      {!selectedNodeId ? (
        <div className="flex-1 flex items-center justify-center p-6 text-center">
          <div>
            <RiCodeSSlashLine className="w-7 h-7 text-ink-subtle mx-auto mb-2.5" />
            <p className="text-xs font-semibold text-ink-primary">No Symbol Selected</p>
            <p className="mt-1.5 text-xs text-ink-muted leading-relaxed max-w-[260px] mx-auto">
              Click any node on the canvas, search via <Kbd>⌘K</Kbd>, or choose an item from
              Diagnostics to inspect its exact source code and blast radius.
            </p>
          </div>
        </div>
      ) : activeTab === 'code' ? (
        <div className="flex-1 flex flex-col min-h-0">
          {sourceLoading && (
            <div className="p-4 text-xs text-ink-muted">Loading symbol details...</div>
          )}
          {sourceError && (
            <AlertBanner tone="danger" title={sourceError} className="m-3" />
          )}
          {sourceData && !sourceLoading && (
            <>
              <div className="p-4 border-b border-border-hairline space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <Badge variant="signal" mono>
                        {getNodeTypeLabel(sourceData.node_type)}
                      </Badge>
                      <span className="text-[11px] font-mono text-ink-muted">
                        {sourceData.repo_name}
                      </span>
                    </div>
                    <h2 className="mt-1 text-sm font-semibold text-ink-primary break-all">
                      {sourceData.name}
                    </h2>
                  </div>
                  <Button
                    id="focus-blast-radius-button"
                    size="xs"
                    variant="primary"
                    onClick={() => onFocusBlastRadius(sourceData.id)}
                    leadingIcon={<RiFocus3Line className="w-3.5 h-3.5" />}
                    className="shrink-0"
                  >
                    Blast Radius
                  </Button>
                </div>

                {sourceData.normalized_route && (
                  <div className="px-2.5 py-1 rounded-[var(--radius-sm)] bg-bridge-500/10 border border-bridge-400/25 text-[11px] font-mono text-bridge-300 truncate">
                    {sourceData.normalized_route}
                  </div>
                )}

                <div className="flex items-start justify-between gap-2">
                  <div className="text-[11px] font-mono tabular-nums text-ink-muted break-all">
                    {sourceData.file_path}:{sourceData.start_line}-{sourceData.end_line}
                  </div>
                  {sourceData.source_url && (
                    <a
                      href={sourceData.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 shrink-0 text-[11px] font-medium text-cobalt-300 hover:text-cobalt-200 transition-colors"
                      title="Open source on remote host"
                    >
                      <span>Open</span>
                      <RiExternalLinkLine className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-3 divide-x divide-border-hairline border-b border-border-hairline bg-shell">
                <MetricTile label="Callers" value={sourceData.caller_count} />
                <MetricTile label="Callees" value={sourceData.callee_count} />
                <MetricTile
                  label="Cross-Repo"
                  value={crossRepoTotal}
                  tone={crossRepoTotal > 0 ? 'amber' : 'default'}
                />
              </div>

              {/* Syntax-highlighted code viewer */}
              <div
                id="source-code-viewer"
                className="flex-1 overflow-auto bg-canvas font-mono text-[12px] leading-[1.6] py-2.5"
              >
                {(tokenLines.length > 0
                  ? tokenLines
                  : sourceData.code.split('\n').map((line) => [{ content: line, color: '#F5F7FA' }])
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
                          ? 'bg-signal-500/10 border-l-2 border-signal-400'
                          : 'border-l-2 border-transparent'
                      }`}
                    >
                      <span className="w-10 shrink-0 select-none text-right pr-3 text-ink-subtle text-[11px] tabular-nums">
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
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          <div className="space-y-2.5">
            <div>
              <FieldLabel htmlFor="impact-change-description" optional>
                Proposed Change Context
              </FieldLabel>
              <Textarea
                id="impact-change-description"
                rows={2}
                value={changeDesc}
                onChange={(e) => setChangeDesc(e.target.value)}
                placeholder="e.g. Add required currency field to invoice payload..."
              />
            </div>
            <Button
              id="generate-impact-brief-button"
              variant="cobalt"
              loading={briefLoading}
              onClick={handleGenerateBrief}
              leadingIcon={<RiSparkling2Fill className="w-3.5 h-3.5" />}
              className="w-full"
            >
              {briefLoading ? 'Analyzing Subgraph...' : 'Generate Impact Brief'}
            </Button>
          </div>

          {briefError && <AlertBanner tone="danger" title={briefError} />}

          {brief && (
            <div id="impact-brief-result" className="space-y-4">
              {briefSnapshot &&
                (briefSnapshot.direction !== direction || briefSnapshot.depth !== depth) && (
                  <AlertBanner
                    tone="warning"
                    title="Graph controls changed"
                    description={`Showing brief for ${briefSnapshot.direction} (${briefSnapshot.depth} hops). Canvas is now ${direction} (${depth} hops) — regenerate to update.`}
                  />
                )}

              {brief.truncated && (
                <AlertBanner
                  tone="info"
                  title="Subgraph truncated"
                  description="Blast radius reached the 250-node cap; transitive symbols beyond the cap are omitted."
                />
              )}

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Badge id="impact-risk-badge" variant={getRiskBadgeVariant(brief.risk_level)}>
                    {brief.risk_level} Risk
                  </Badge>
                  <Badge
                    variant={brief.source_mode === 'llm' ? 'cobalt' : 'navy'}
                    mono
                    title={brief.model ?? undefined}
                  >
                    {getBriefProviderLabel(brief)}
                  </Badge>
                </div>
                <div className="text-[11px] font-mono text-ink-muted break-all">
                  {brief.qualified_name}
                </div>
              </div>

              <div className="grid grid-cols-2 divide-x divide-border-hairline border-y border-border-hairline bg-shell -mx-4">
                <MetricTile label="Impacted Symbols" value={brief.total_impacted_nodes} />
                <MetricTile
                  label="Cross-Repo Links"
                  value={brief.cross_repo_edges}
                  tone={brief.cross_repo_edges > 0 ? 'amber' : 'default'}
                />
              </div>

              <p className="text-xs leading-relaxed text-ink-secondary">{brief.summary}</p>

              {brief.impacted_repositories.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                    Impacted Repositories
                  </div>
                  <div className="divide-y divide-border-hairline border-y border-border-hairline">
                    {brief.impacted_repositories.map((repo) => (
                      <div
                        key={repo.repo_name}
                        className="py-2 flex items-center justify-between gap-2 text-xs"
                      >
                        <span className="font-medium text-ink-primary truncate">
                          {repo.repo_name}
                        </span>
                        <span className="font-mono text-[11px] tabular-nums text-ink-muted shrink-0">
                          {repo.affected_nodes} symbols · {repo.affected_files} files
                          {repo.direct_callers > 0 ? ` · ${repo.direct_callers} direct` : ''}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                  Breaking Risks
                </div>
                <ul className="space-y-1.5">
                  {brief.breaking_risks.map((risk, idx) => (
                    <li
                      key={idx}
                      className="p-3 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline text-xs leading-relaxed text-ink-secondary"
                    >
                      {risk}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                    PR Migration Checklist
                  </span>
                  <Button
                    size="xs"
                    variant="ghost"
                    onClick={handleCopyChecklist}
                    leadingIcon={
                      copied ? (
                        <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                      ) : (
                        <RiFileCopyLine className="w-3.5 h-3.5" />
                      )
                    }
                  >
                    {copied ? 'Copied' : 'Copy MD'}
                  </Button>
                </div>
                {copyError && <p className="text-[11px] text-crimson-300">{copyError}</p>}
                <pre className="p-3 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline text-[11px] font-mono text-ink-secondary whitespace-pre-wrap leading-relaxed">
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
