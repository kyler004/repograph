import { useCallback, useEffect, useRef, useState } from 'react';
import {
  RiCheckLine,
  RiFileCopyLine,
  RiRefreshLine,
  RiRestartLine,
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
  isAdmin?: boolean;
}

function formatProviderName(provider: AIProviderStatus['provider']): string {
  return provider === 'gemini' ? 'Gemini' : 'OpenAI';
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback to execCommand below for non-HTTPS contexts
    }
  }

  if (typeof document !== 'undefined') {
    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    textarea.style.pointerEvents = 'none';
    document.body.appendChild(textarea);
    try {
      textarea.select();
      return document.execCommand('copy');
    } catch {
      return false;
    } finally {
      document.body.removeChild(textarea);
    }
  }

  return false;
}

function formatFullBriefMarkdown(brief: ImpactBriefResponse): string {
  const lines: string[] = [
    `## Impact Brief: \`${brief.qualified_name}\``,
    '',
    `- **Risk Level:** ${brief.risk_level}`,
    `- **Engine:** ${getBriefProviderLabel(brief)}${brief.model ? ` (\`${brief.model}\`)` : ''}`,
    `- **Impacted Symbols:** ${brief.total_impacted_nodes}`,
    `- **Cross-Repo Links:** ${brief.cross_repo_edges}`,
    '',
    '### Summary',
    brief.summary,
  ];

  if (brief.impacted_repositories.length > 0) {
    lines.push('', '### Impacted Repositories');
    for (const repo of brief.impacted_repositories) {
      const directPart = repo.direct_callers > 0 ? `, ${repo.direct_callers} direct callers` : '';
      lines.push(
        `- **${repo.repo_name}**: ${repo.affected_nodes} symbols across ${repo.affected_files} files${directPart}`
      );
    }
  }

  lines.push('', '### Breaking Risks');
  if (brief.breaking_risks.length === 0) {
    lines.push('- No breaking risks identified for this subgraph.');
  } else {
    for (const risk of brief.breaking_risks) {
      lines.push(`- ${risk}`);
    }
  }

  lines.push('', brief.migration_checklist_markdown);
  return lines.join('\n');
}

export function ImpactBriefPanel({
  selectedNodeId,
  direction,
  depth,
  isAdmin = false,
}: ImpactBriefPanelProps) {
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [cooldownSecondsLeft, setCooldownSecondsLeft] = useState<number | null>(null);
  const [resettingCircuit, setResettingCircuit] = useState(false);
  const [changeDesc, setChangeDesc] = useState('');
  const [brief, setBrief] = useState<ImpactBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);
  const [briefSnapshot, setBriefSnapshot] = useState<{
    nodeId: string;
    direction: BlastDirection;
    depth: number;
    changeDescription: string;
  } | null>(null);
  const [copiedTarget, setCopiedTarget] = useState<'checklist' | 'brief' | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const [copyErrorTarget, setCopyErrorTarget] = useState<'checklist' | 'brief' | null>(null);

  const briefAbortRef = useRef<AbortController | null>(null);
  const briefRequestIdRef = useRef(0);
  const copyTimeoutRef = useRef<number | null>(null);
  const mountedRef = useRef(true);

  const configuredProviders = aiStatus?.configured_providers ?? [];
  const activeProvider =
    configuredProviders.find((p) => !p.circuit_open) ?? configuredProviders[0] ?? null;
  const openCircuits = configuredProviders.filter((p) => p.circuit_open);
  const hasOpenCircuits = openCircuits.length > 0;
  const statusMaxCooldown = openCircuits.reduce<number | null>((maxVal, item) => {
    const ttl = item.circuit_retry_after_seconds;
    if (typeof ttl !== 'number' || ttl <= 0) return maxVal;
    return maxVal === null ? ttl : Math.max(maxVal, ttl);
  }, null);

  const refreshAIStatus = useCallback((signal?: AbortSignal) => {
    apiClient
      .getAIStatus(signal)
      .then((data) => {
        if (mountedRef.current && !signal?.aborted) {
          setAiStatus(data);
        }
      })
      .catch(() => {
        // Degrade silently if status check is unavailable or aborted
      });
  }, []);

  // Track mount lifecycle and fetch AI runtime status once on mount
  useEffect(() => {
    mountedRef.current = true;
    const controller = new AbortController();
    refreshAIStatus(controller.signal);

    return () => {
      mountedRef.current = false;
      controller.abort();
      briefAbortRef.current?.abort();
      briefAbortRef.current = null;
      if (copyTimeoutRef.current !== null) {
        window.clearTimeout(copyTimeoutRef.current);
        copyTimeoutRef.current = null;
      }
    };
  }, [refreshAIStatus]);

  // Sync cooldown countdown whenever fresh server status arrives
  useEffect(() => {
    setCooldownSecondsLeft(statusMaxCooldown);
    setStatusError(null);
  }, [aiStatus, statusMaxCooldown]);

  // Tick circuit cooldown countdown each second and refresh status at 0
  useEffect(() => {
    if (!hasOpenCircuits || cooldownSecondsLeft === null || cooldownSecondsLeft <= 0) {
      return;
    }
    const timer = window.setTimeout(() => {
      const next = cooldownSecondsLeft - 1;
      setCooldownSecondsLeft(next);
      if (next === 0) {
        refreshAIStatus();
      }
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [hasOpenCircuits, cooldownSecondsLeft, refreshAIStatus]);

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
    setCopiedTarget(null);
    setCopyError(null);
    setCopyErrorTarget(null);
    setStatusError(null);
  }, [selectedNodeId]);

  const handleGenerateBrief = async (forceRefresh = false) => {
    if (!selectedNodeId || briefLoading) return;
    briefAbortRef.current?.abort();
    const controller = new AbortController();
    briefAbortRef.current = controller;
    const requestId = ++briefRequestIdRef.current;
    const reqNodeId = selectedNodeId;
    const reqDirection = direction;
    const reqDepth = depth;
    const trimmedDesc = changeDesc.trim();
    const hadOpenCircuit = hasOpenCircuits;

    setBriefLoading(true);
    setBriefError(null);
    try {
      const resp = await apiClient.generateImpactBrief({
        nodeId: reqNodeId,
        direction: reqDirection,
        depth: reqDepth,
        maxNodes: 250,
        changeDescription: trimmedDesc || undefined,
        forceRefresh,
        signal: controller.signal,
      });
      if (requestId !== briefRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      setBrief(resp);
      setBriefSnapshot({
        nodeId: reqNodeId,
        direction: reqDirection,
        depth: reqDepth,
        changeDescription: trimmedDesc,
      });
      if (resp.source_mode === 'heuristic' || hadOpenCircuit) {
        refreshAIStatus();
      }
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

  const handleResetCircuit = async () => {
    if (!isAdmin || resettingCircuit) return;
    setResettingCircuit(true);
    setStatusError(null);
    try {
      const res = await apiClient.resetAICircuitBreaker();
      if (mountedRef.current) {
        setAiStatus(res.status);
      }
    } catch (err) {
      if (mountedRef.current) {
        setStatusError(
          err instanceof Error ? err.message : 'Failed to reset AI circuit breaker'
        );
      }
    } finally {
      if (mountedRef.current) {
        setResettingCircuit(false);
      }
    }
  };

  const handleCopy = async (text: string, target: 'checklist' | 'brief') => {
    const copiedOk = await copyTextToClipboard(text);
    if (copyTimeoutRef.current !== null) {
      window.clearTimeout(copyTimeoutRef.current);
      copyTimeoutRef.current = null;
    }

    if (copiedOk) {
      setCopyError(null);
      setCopyErrorTarget(null);
      setCopiedTarget(target);
      copyTimeoutRef.current = window.setTimeout(() => {
        setCopiedTarget(null);
        copyTimeoutRef.current = null;
      }, 1800);
    } else {
      setCopiedTarget(null);
      setCopyErrorTarget(target);
      setCopyError('Clipboard access unavailable — select and copy manually.');
    }
  };

  const controlsChanged =
    briefSnapshot !== null &&
    (briefSnapshot.direction !== direction || briefSnapshot.depth !== depth);
  const changeDescEdited =
    briefSnapshot !== null && briefSnapshot.changeDescription !== changeDesc.trim();
  const isBriefStale = controlsChanged || changeDescEdited;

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
          {hasOpenCircuits && (
            <div className="flex items-center gap-1.5 shrink-0">
              <span className="text-bridge-300">
                {openCircuits.map((p) => formatProviderName(p.provider)).join('/')} cooldown
                {cooldownSecondsLeft !== null && cooldownSecondsLeft > 0
                  ? ` · ${cooldownSecondsLeft}s`
                  : ''}
              </span>
              {isAdmin && (
                <Button
                  id="reset-ai-circuit-button"
                  size="xs"
                  variant="ghost"
                  loading={resettingCircuit}
                  onClick={handleResetCircuit}
                  title="Reset tripped AI circuit breakers"
                  leadingIcon={<RiRestartLine className="w-3 h-3" />}
                  className="h-6 px-1.5 text-[10px]"
                >
                  Reset
                </Button>
              )}
            </div>
          )}
        </div>
      )}

      {statusError && <AlertBanner tone="danger" title={statusError} />}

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
                void handleGenerateBrief(false);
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
            onClick={() => void handleGenerateBrief(false)}
            leadingIcon={<RiSparkling2Fill className="w-3.5 h-3.5" />}
            className="flex-1"
          >
            {briefLoading ? 'Analyzing Subgraph...' : 'Generate Impact Brief'}
          </Button>
          {!briefLoading && brief && (
            <Button
              id="refresh-impact-brief-button"
              variant="outline"
              onClick={() => void handleGenerateBrief(true)}
              title="Bypass cache and regenerate brief"
              aria-label="Force refresh brief"
              leadingIcon={<RiRefreshLine className="w-3.5 h-3.5" />}
            >
              Refresh
            </Button>
          )}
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
          {isBriefStale && briefSnapshot && (
            <AlertBanner
              tone="warning"
              title={
                controlsChanged && changeDescEdited
                  ? 'Graph controls & change context updated'
                  : controlsChanged
                    ? 'Graph controls changed'
                    : 'Change context updated'
              }
              description={
                controlsChanged
                  ? `Showing brief for ${briefSnapshot.direction} (${briefSnapshot.depth} hops). Canvas is now ${direction} (${depth} hops) — regenerate to update.`
                  : 'Proposed change context edited — regenerate to update the brief.'
              }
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
              <div className="flex items-center gap-1.5 flex-wrap justify-end">
                {brief.cached && (
                  <Badge variant="navy" mono>
                    Cached
                  </Badge>
                )}
                <Badge
                  variant={brief.source_mode === 'llm' ? 'cobalt' : 'navy'}
                  mono
                  title={brief.model ?? undefined}
                >
                  {getBriefProviderLabel(brief)}
                </Badge>
                <Button
                  id="copy-full-brief-button"
                  size="xs"
                  variant="ghost"
                  onClick={() => void handleCopy(formatFullBriefMarkdown(brief), 'brief')}
                  title="Copy full impact brief as Markdown"
                  leadingIcon={
                    copiedTarget === 'brief' ? (
                      <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                    ) : (
                      <RiFileCopyLine className="w-3.5 h-3.5" />
                    )
                  }
                >
                  {copiedTarget === 'brief' ? 'Copied' : 'Copy Brief'}
                </Button>
              </div>
            </div>
            {copyError && copyErrorTarget === 'brief' && (
              <p className="text-[11px] text-crimson-300">{copyError}</p>
            )}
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
                onClick={() => void handleCopy(brief.migration_checklist_markdown, 'checklist')}
                leadingIcon={
                  copiedTarget === 'checklist' ? (
                    <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                  ) : (
                    <RiFileCopyLine className="w-3.5 h-3.5" />
                  )
                }
              >
                {copiedTarget === 'checklist' ? 'Copied' : 'Copy MD'}
              </Button>
            </div>
            {copyError && copyErrorTarget === 'checklist' && (
              <p className="text-[11px] text-crimson-300">{copyError}</p>
            )}
            <pre className="p-3 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline text-[11px] font-mono text-ink-secondary whitespace-pre-wrap leading-relaxed">
              {brief.migration_checklist_markdown}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
