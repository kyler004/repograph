import { useEffect, useRef, useState } from 'react';
import {
  RiCheckLine,
  RiFileCopyLine,
  RiSparkling2Fill,
} from '@remixicon/react';
import { ApiError, apiClient } from '../api/client';
import type {
  AIProviderStatus,
  AIStatusResponse,
  BlastDirection,
  ImpactBriefResponse,
} from '../types/api';
import {
  getBriefProviderLabel,
  getRiskBadgeVariant,
} from '../utils/graphTheme';
import {
  AlertBanner,
  Badge,
  Button,
  FieldLabel,
  MetricTile,
  StatusDot,
  Textarea,
} from './ui';

const MAX_CHANGE_DESC_CHARS = 1000;

interface ImpactBriefPanelProps {
  selectedNodeId: string;
  direction: BlastDirection;
  depth: number;
}

function formatProviderName(provider: AIProviderStatus['provider']): string {
  return provider === 'gemini' ? 'Gemini' : 'OpenAI';
}

export function ImpactBriefPanel({
  selectedNodeId,
  direction,
  depth,
}: ImpactBriefPanelProps) {
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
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

  const briefAbortRef = useRef<AbortController | null>(null);
  const briefRequestIdRef = useRef(0);
  const copyTimeoutRef = useRef<number | null>(null);

  // Fetch AI runtime status once per mount
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    apiClient
      .getAIStatus(controller.signal)
      .then((data) => {
        if (!cancelled) setAiStatus(data);
      })
      .catch(() => {
        // Degrade silently if status check is unavailable or aborted
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, []);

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

  // Cancel and reset AI brief state whenever selectedNodeId changes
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
  }, [selectedNodeId]);

  const handleGenerateBrief = async () => {
    if (!selectedNodeId || briefLoading) return;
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
        if (err instanceof ApiError && err.status === 429 && err.retryAfter) {
          setBriefError(`AI rate limit exceeded — please retry in ${err.retryAfter}s.`);
        } else {
          setBriefError(err instanceof Error ? err.message : 'Failed to generate impact brief');
        }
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

  const handleCancelBrief = () => {
    briefAbortRef.current?.abort();
    briefAbortRef.current = null;
    briefRequestIdRef.current += 1;
    setBriefLoading(false);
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

  const configuredProviders = aiStatus?.configured_providers ?? [];
  const activeProvider =
    configuredProviders.find((p) => !p.circuit_open) ?? configuredProviders[0] ?? null;
  const openCircuits = configuredProviders.filter((p) => p.circuit_open);

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
      {aiStatus && (
        <div
          id="ai-engine-status"
          className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline text-[11px] font-mono tabular-nums text-ink-muted"
        >
          <StatusDot
            state={
              activeProvider
                ? activeProvider.circuit_open
                  ? 'indexing'
                  : 'ready'
                : 'idle'
            }
            label={
              activeProvider
                ? `${formatProviderName(activeProvider.provider)} · ${activeProvider.model}`
                : 'Graph Rubric (heuristic)'
            }
          />
          {openCircuits.length > 0 && (
            <span className="text-bridge-300 shrink-0">
              {openCircuits.map((p) => formatProviderName(p.provider)).join('/')} cooldown
            </span>
          )}
        </div>
      )}

      <div className="space-y-2.5">
        <div>
          <FieldLabel
            htmlFor="impact-change-description"
            optional
            trailing={
              <span
                className={`font-mono text-[10px] tabular-nums ${
                  changeDesc.length >= 900 ? 'text-bridge-300' : 'text-ink-subtle'
                }`}
              >
                {changeDesc.length}/{MAX_CHANGE_DESC_CHARS}
              </span>
            }
          >
            Proposed Change Context
          </FieldLabel>
          <Textarea
            id="impact-change-description"
            rows={2}
            maxLength={MAX_CHANGE_DESC_CHARS}
            value={changeDesc}
            onChange={(e) => setChangeDesc(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && !briefLoading) {
                e.preventDefault();
                void handleGenerateBrief();
              }
            }}
            placeholder="e.g. Add required currency field to invoice payload..."
          />
        </div>
        <div className="flex items-center gap-2">
          <Button
            id="generate-impact-brief-button"
            variant="cobalt"
            loading={briefLoading}
            onClick={handleGenerateBrief}
            leadingIcon={<RiSparkling2Fill className="w-3.5 h-3.5" />}
            className="flex-1"
          >
            {briefLoading ? 'Analyzing Subgraph...' : 'Generate Impact Brief'}
          </Button>
          {briefLoading && (
            <Button
              id="cancel-impact-brief-button"
              variant="outline"
              onClick={handleCancelBrief}
            >
              Cancel
            </Button>
          )}
        </div>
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
            {brief.model && (
              <div className="text-[10px] font-mono text-ink-subtle truncate">
                Model: {brief.model}
              </div>
            )}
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
            {brief.breaking_risks.length === 0 ? (
              <div className="p-3 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline text-xs text-ink-muted">
                No breaking risks identified for this subgraph.
              </div>
            ) : (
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
            )}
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
  );
}
