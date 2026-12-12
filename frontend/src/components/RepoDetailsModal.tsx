import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  RiCheckLine,
  RiCloseLine,
  RiFileCopyLine,
  RiGitBranchLine,
  RiGitCommitLine,
  RiHistoryLine,
  RiRefreshLine,
  RiRestartLine,
  RiSettings3Line,
} from '@remixicon/react';
import { apiClient } from '../api/client';
import type {
  IndexRunItem,
  RepoItem,
  RepoStatus,
  RepoUpdatePayload,
} from '../types/api';
import {
  AlertBanner,
  Badge,
  Button,
  FieldLabel,
  FieldMessage,
  Input,
  MetricTile,
  StatusDot,
  UnderlineTabs,
  type BadgeVariant,
  type StatusDotState,
} from './ui';

type DetailsTab = 'runs' | 'settings';

function mapRepoStatusToDot(status: RepoStatus): StatusDotState {
  if (status === 'ready') return 'ready';
  if (status === 'indexing' || status === 'pending') return 'indexing';
  return 'failed';
}

function getRunBadgeVariant(status: string): BadgeVariant {
  if (status === 'succeeded') return 'signal';
  if (status === 'failed') return 'crimson';
  if (status === 'running' || status === 'queued') return 'amber';
  return 'navy';
}

function formatDuration(startedAt: string, finishedAt: string | null): string | null {
  if (!finishedAt) return null;
  const startMs = Date.parse(startedAt);
  const endMs = Date.parse(finishedAt);
  if (Number.isNaN(startMs) || Number.isNaN(endMs) || endMs < startMs) return null;
  const totalSec = Math.round((endMs - startMs) / 100) / 10;
  return `${totalSec}s`;
}

export function RepoDetailsModal({
  open,
  repo,
  isAdmin,
  onClose,
  onRepoUpdated,
}: {
  open: boolean;
  repo: RepoItem | null;
  isAdmin: boolean;
  onClose: () => void;
  onRepoUpdated: () => void;
}) {
  const [activeTab, setActiveTab] = useState<DetailsTab>('runs');

  const [runs, setRuns] = useState<IndexRunItem[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);
  const [runsError, setRunsError] = useState<string | null>(null);
  const [reindexingMode, setReindexingMode] = useState<'incremental' | 'full' | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [gitUrl, setGitUrl] = useState('');
  const [defaultBranch, setDefaultBranch] = useState('');
  const [authToken, setAuthToken] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [clearAuthToken, setClearAuthToken] = useState(false);
  const [clearWebhookSecret, setClearWebhookSecret] = useState(false);
  const [reindexAfterSave, setReindexAfterSave] = useState(false);

  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);
  const [copiedWebhook, setCopiedWebhook] = useState<'github' | 'gitlab' | null>(null);

  const fetchRuns = useCallback(async () => {
    if (!repo) return;
    setRunsLoading(true);
    setRunsError(null);
    try {
      const data = await apiClient.listRepoRuns(repo.id);
      setRuns(data);
    } catch (err) {
      setRunsError(err instanceof Error ? err.message : 'Failed to load index run history');
    } finally {
      setRunsLoading(false);
    }
  }, [repo]);

  useEffect(() => {
    if (!open || !repo) return;
    setName(repo.name);
    setGitUrl(repo.git_url);
    setDefaultBranch(repo.default_branch);
    setAuthToken('');
    setWebhookSecret('');
    setClearAuthToken(false);
    setClearWebhookSecret(false);
    setReindexAfterSave(false);
    setFormError(null);
    setFormSuccess(null);
    setActionError(null);
    void fetchRuns();
  }, [open, repo?.id, repo?.updated_at, fetchRuns]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open || !repo) return null;

  const trimmedName = name.trim();
  const trimmedUrl = gitUrl.trim();
  const trimmedBranch = defaultBranch.trim();
  const sourceChanged = trimmedUrl !== repo.git_url || trimmedBranch !== repo.default_branch;

  const hasChanges =
    trimmedName !== repo.name ||
    sourceChanged ||
    authToken.trim().length > 0 ||
    webhookSecret.trim().length > 0 ||
    clearAuthToken ||
    clearWebhookSecret ||
    reindexAfterSave;

  const handleGitUrlChange = (nextUrl: string) => {
    setGitUrl(nextUrl);
    if (nextUrl.trim() !== repo.git_url || trimmedBranch !== repo.default_branch) {
      setReindexAfterSave(true);
    }
  };

  const handleBranchChange = (nextBranch: string) => {
    setDefaultBranch(nextBranch);
    if (trimmedUrl !== repo.git_url || nextBranch.trim() !== repo.default_branch) {
      setReindexAfterSave(true);
    }
  };

  const handleReindex = async (forceFull: boolean) => {
    setReindexingMode(forceFull ? 'full' : 'incremental');
    setActionError(null);
    try {
      await apiClient.reindexRepo(repo.id, forceFull);
      await fetchRuns();
      onRepoUpdated();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Failed to trigger re-index');
    } finally {
      setReindexingMode(null);
    }
  };

  const handleCopyWebhook = async (provider: 'github' | 'gitlab') => {
    const origin = typeof window !== 'undefined' ? window.location.origin : '';
    const url = `${origin}/api/v1/webhooks/${provider}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedWebhook(provider);
      setTimeout(() => setCopiedWebhook((cur) => (cur === provider ? null : cur)), 1600);
    } catch {
      // Clipboard write unavailable in non-HTTPS test context
    }
  };

  const handleSaveSettings = async (e: FormEvent) => {
    e.preventDefault();
    if (!isAdmin) return;
    setFormError(null);
    setFormSuccess(null);

    const payload: RepoUpdatePayload = {};
    if (trimmedName !== repo.name) payload.name = trimmedName;
    if (trimmedUrl !== repo.git_url) payload.git_url = trimmedUrl;
    if (trimmedBranch !== repo.default_branch) payload.default_branch = trimmedBranch;

    if (clearAuthToken) {
      payload.clear_auth_token = true;
    } else if (authToken.trim()) {
      payload.auth_token = authToken.trim();
    }

    if (clearWebhookSecret) {
      payload.clear_webhook_secret = true;
    } else if (webhookSecret.trim()) {
      payload.webhook_secret = webhookSecret.trim();
    }

    if (reindexAfterSave) {
      payload.reindex = true;
    }

    if (Object.keys(payload).length === 0) return;

    setSaving(true);
    try {
      await apiClient.updateRepo(repo.id, payload);
      setAuthToken('');
      setWebhookSecret('');
      setClearAuthToken(false);
      setClearWebhookSecret(false);
      setReindexAfterSave(false);
      setFormSuccess(
        payload.reindex
          ? 'Repository settings saved and indexing queued.'
          : 'Repository settings updated.'
      );
      await fetchRuns();
      onRepoUpdated();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to update repository');
    } finally {
      setSaving(false);
    }
  };

  const origin = typeof window !== 'undefined' ? window.location.origin : '';

  return (
    <div
      className="fixed inset-0 z-50 bg-canvas/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Repository details for ${repo.name}`}
        className="bg-surface border border-border-subtle rounded-[var(--radius-lg)] shadow-[var(--shadow-modal)] w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden"
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-border-hairline flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold text-ink-primary truncate">{repo.name}</h2>
              <StatusDot state={mapRepoStatusToDot(repo.status)} label={repo.status} />
              <Badge variant="navy" mono icon={<RiGitBranchLine className="w-3 h-3" />}>
                {repo.default_branch}
              </Badge>
              {repo.last_indexed_commit && (
                <Badge variant="outline" mono icon={<RiGitCommitLine className="w-3 h-3" />}>
                  {repo.last_indexed_commit.slice(0, 8)}
                </Badge>
              )}
            </div>
            <p className="mt-1 text-xs font-mono text-ink-muted truncate" title={repo.git_url}>
              {repo.git_url}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={onClose}
            aria-label="Close repository details"
          >
            <RiCloseLine className="w-4 h-4" />
          </Button>
        </div>

        {/* Navigation tabs */}
        <div className="px-5 pt-3 bg-shell">
          <UnderlineTabs
            activeId={activeTab}
            onChange={setActiveTab}
            tabs={[
              {
                id: 'runs',
                label: 'Index Runs',
                count: runs.length,
                icon: <RiHistoryLine className="w-3.5 h-3.5" />,
              },
              {
                id: 'settings',
                label: 'Settings & Credentials',
                icon: <RiSettings3Line className="w-3.5 h-3.5" />,
              },
            ]}
          />
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          {activeTab === 'runs' && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-border-hairline rounded-[var(--radius-md)] border border-border-hairline bg-shell">
                <MetricTile label="Nodes" value={repo.node_count} />
                <MetricTile label="Edges" value={repo.edge_count} />
                <MetricTile label="Routes" value={repo.endpoint_count} />
                <MetricTile
                  label="Credentials"
                  value={`${Number(repo.has_auth_token) + Number(repo.has_webhook_secret)}/2 set`}
                  tone={repo.has_auth_token || repo.has_webhook_secret ? 'signal' : 'default'}
                />
              </div>

              {repo.last_error && (
                <AlertBanner
                  tone="danger"
                  title="Last indexing error"
                  description={repo.last_error}
                />
              )}

              {actionError && (
                <AlertBanner
                  tone="danger"
                  title={actionError}
                  onDismiss={() => setActionError(null)}
                />
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <Button
                  variant="outline"
                  size="xs"
                  leadingIcon={<RiRefreshLine className="w-3.5 h-3.5" />}
                  loading={runsLoading}
                  onClick={() => void fetchRuns()}
                >
                  Refresh Runs
                </Button>

                {isAdmin && (
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      size="xs"
                      leadingIcon={<RiRefreshLine className="w-3.5 h-3.5" />}
                      loading={reindexingMode === 'incremental'}
                      disabled={reindexingMode !== null}
                      onClick={() => void handleReindex(false)}
                    >
                      Incremental Sync
                    </Button>
                    <Button
                      variant="cobalt-soft"
                      size="xs"
                      leadingIcon={<RiRestartLine className="w-3.5 h-3.5" />}
                      loading={reindexingMode === 'full'}
                      disabled={reindexingMode !== null}
                      onClick={() => void handleReindex(true)}
                    >
                      Force Full Re-index
                    </Button>
                  </div>
                )}
              </div>

              {runsError && (
                <AlertBanner
                  tone="danger"
                  title={runsError}
                  onDismiss={() => setRunsError(null)}
                />
              )}

              {!runsLoading && runs.length === 0 ? (
                <div className="rounded-[var(--radius-md)] border border-border-hairline bg-surface-subtle p-6 text-center text-xs text-ink-muted">
                  No indexing runs recorded yet for this repository.
                </div>
              ) : (
                <div className="space-y-2">
                  {runs.map((run) => {
                    const duration = formatDuration(run.started_at, run.finished_at);
                    return (
                      <div
                        key={run.id}
                        className="p-3 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={getRunBadgeVariant(run.status)}>{run.status}</Badge>
                            <Badge variant="navy">{run.trigger}</Badge>
                            <span className="text-[11px] font-mono tabular-nums text-ink-secondary">
                              {run.commit_sha ? run.commit_sha.slice(0, 8) : 'pending'}
                            </span>
                            {duration && (
                              <span className="text-[11px] font-mono tabular-nums text-ink-muted">
                                ({duration})
                              </span>
                            )}
                          </div>
                          <span className="text-[11px] font-mono tabular-nums text-ink-muted">
                            {new Date(run.started_at).toLocaleString()}
                          </span>
                        </div>

                        <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono tabular-nums text-ink-muted">
                          <span>scanned: {run.files_scanned}</span>
                          <span className="text-ink-subtle">·</span>
                          <span>changed: {run.files_changed}</span>
                          <span className="text-ink-subtle">·</span>
                          <span>nodes: {run.nodes_upserted}</span>
                          <span className="text-ink-subtle">·</span>
                          <span>edges: {run.edges_created}</span>
                        </div>

                        {run.error_message && (
                          <div className="text-[11px] font-mono text-crimson-300 bg-crimson-500/8 border border-crimson-500/20 rounded-[var(--radius-xs)] px-2.5 py-1.5 break-words">
                            {run.error_message}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          )}

          {activeTab === 'settings' && (
            <>
              <div className="rounded-[var(--radius-md)] border border-border-hairline bg-shell p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-secondary">
                    Webhook Receivers &amp; Credential Status
                  </span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant={repo.has_auth_token ? 'signal' : 'outline'}>
                      {repo.has_auth_token ? 'Auth token set' : 'No auth token'}
                    </Badge>
                    <Badge variant={repo.has_webhook_secret ? 'signal' : 'outline'}>
                      {repo.has_webhook_secret ? 'Webhook secret set' : 'No webhook secret'}
                    </Badge>
                  </div>
                </div>

                {(['github', 'gitlab'] as const).map((provider) => {
                  const url = `${origin}/api/v1/webhooks/${provider}`;
                  const isCopied = copiedWebhook === provider;
                  return (
                    <div
                      key={provider}
                      className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-[var(--radius-xs)] bg-canvas border border-border-hairline"
                    >
                      <div className="min-w-0 flex items-center gap-2">
                        <Badge variant="navy" className="uppercase text-[10px]">
                          {provider}
                        </Badge>
                        <span className="text-[11px] font-mono text-ink-secondary truncate">
                          {url}
                        </span>
                      </div>
                      <Button
                        variant="ghost"
                        size="xs"
                        onClick={() => void handleCopyWebhook(provider)}
                        leadingIcon={
                          isCopied ? (
                            <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                          ) : (
                            <RiFileCopyLine className="w-3.5 h-3.5" />
                          )
                        }
                      >
                        {isCopied ? 'Copied' : 'Copy'}
                      </Button>
                    </div>
                  );
                })}
              </div>

              {!isAdmin ? (
                <div className="space-y-3">
                  <div className="rounded-[var(--radius-md)] border border-border-hairline bg-surface-subtle p-3.5 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-ink-muted">Name</span>
                      <span className="font-medium text-ink-primary">{repo.name}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-ink-muted">Git URL</span>
                      <span className="font-mono text-ink-secondary truncate">{repo.git_url}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-ink-muted">Default Branch</span>
                      <span className="font-mono text-ink-secondary">{repo.default_branch}</span>
                    </div>
                  </div>
                  <AlertBanner
                    tone="info"
                    title="Admin access required"
                    description="Only workspace administrators can update repository settings or rotate credentials."
                  />
                </div>
              ) : (
                <form onSubmit={(e) => void handleSaveSettings(e)} className="space-y-3.5">
                  {formError && (
                    <AlertBanner
                      tone="danger"
                      title={formError}
                      onDismiss={() => setFormError(null)}
                    />
                  )}
                  {formSuccess && (
                    <AlertBanner
                      tone="success"
                      title={formSuccess}
                      onDismiss={() => setFormSuccess(null)}
                    />
                  )}

                  <div>
                    <FieldLabel htmlFor="repo-edit-name">Repository Name</FieldLabel>
                    <Input
                      id="repo-edit-name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  </div>

                  <div>
                    <FieldLabel htmlFor="repo-edit-url">Git Repository URL</FieldLabel>
                    <Input
                      id="repo-edit-url"
                      mono
                      value={gitUrl}
                      onChange={(e) => handleGitUrlChange(e.target.value)}
                      required
                    />
                  </div>

                  <div>
                    <FieldLabel htmlFor="repo-edit-branch">Default Branch</FieldLabel>
                    <Input
                      id="repo-edit-branch"
                      mono
                      value={defaultBranch}
                      onChange={(e) => handleBranchChange(e.target.value)}
                      required
                    />
                  </div>

                  <div>
                    <FieldLabel
                      htmlFor="repo-edit-token"
                      optional
                      trailing={
                        repo.has_auth_token ? (
                          <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-muted cursor-pointer select-none">
                            <input
                              type="checkbox"
                              checked={clearAuthToken}
                              onChange={(e) => {
                                setClearAuthToken(e.target.checked);
                                if (e.target.checked) setAuthToken('');
                              }}
                              className="accent-crimson-400"
                            />
                            <span>Clear saved token</span>
                          </label>
                        ) : null
                      }
                    >
                      Rotate Auth Token / PAT
                    </FieldLabel>
                    <Input
                      id="repo-edit-token"
                      type="password"
                      mono
                      value={authToken}
                      disabled={clearAuthToken}
                      onChange={(e) => setAuthToken(e.target.value)}
                      placeholder={
                        clearAuthToken
                          ? 'Stored auth token will be removed on save'
                          : repo.has_auth_token
                          ? 'Leave blank to keep existing encrypted token'
                          : 'ghp_... or oauth2 token'
                      }
                    />
                  </div>

                  <div>
                    <FieldLabel
                      htmlFor="repo-edit-wh"
                      optional
                      trailing={
                        repo.has_webhook_secret ? (
                          <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-muted cursor-pointer select-none">
                            <input
                              type="checkbox"
                              checked={clearWebhookSecret}
                              onChange={(e) => {
                                setClearWebhookSecret(e.target.checked);
                                if (e.target.checked) setWebhookSecret('');
                              }}
                              className="accent-crimson-400"
                            />
                            <span>Clear saved secret</span>
                          </label>
                        ) : null
                      }
                    >
                      Rotate Webhook Secret
                    </FieldLabel>
                    <Input
                      id="repo-edit-wh"
                      type="password"
                      mono
                      value={webhookSecret}
                      disabled={clearWebhookSecret}
                      onChange={(e) => setWebhookSecret(e.target.value)}
                      placeholder={
                        clearWebhookSecret
                          ? 'Stored webhook secret will be removed on save'
                          : repo.has_webhook_secret
                          ? 'Leave blank to keep existing encrypted secret'
                          : 'Shared HMAC / GitLab token'
                      }
                    />
                  </div>

                  <label className="flex items-center gap-2 pt-1 text-xs text-ink-secondary cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={reindexAfterSave}
                      onChange={(e) => setReindexAfterSave(e.target.checked)}
                      className="accent-signal-400"
                    />
                    <span>Re-index repository immediately after saving</span>
                  </label>
                  {sourceChanged && (
                    <FieldMessage tone="hint">
                      Changing the Git URL or branch cleans the local clone cache before indexing.
                    </FieldMessage>
                  )}

                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-border-hairline">
                    <Button variant="outline" size="sm" onClick={onClose}>
                      Close
                    </Button>
                    <Button
                      type="submit"
                      variant="primary"
                      size="sm"
                      loading={saving}
                      disabled={!hasChanges || !trimmedName || !trimmedUrl || !trimmedBranch}
                    >
                      Save Changes
                    </Button>
                  </div>
                </form>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
