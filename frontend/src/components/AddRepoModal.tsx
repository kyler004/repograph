import { useState } from 'react';
import { RiCloseLine } from '@remixicon/react';
import { apiClient } from '../api/client';
import type { RepoItem } from '../types/api';
import { AlertBanner, Button, FieldLabel, FieldMessage, Input } from './ui';

interface AddRepoModalProps {
  open: boolean;
  onClose: () => void;
  onRepoAdded: (repo: RepoItem) => void;
}

export function AddRepoModal({ open, onClose, onRepoAdded }: AddRepoModalProps) {
  const [name, setName] = useState('');
  const [gitUrl, setGitUrl] = useState('');
  const [defaultBranch, setDefaultBranch] = useState('main');
  const [authToken, setAuthToken] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const repo = await apiClient.registerRepo({
        name: name.trim(),
        git_url: gitUrl.trim(),
        default_branch: defaultBranch.trim() || 'main',
        auth_token: authToken.trim() || null,
        webhook_secret: webhookSecret.trim() || null,
      });
      setName('');
      setGitUrl('');
      setDefaultBranch('main');
      setAuthToken('');
      setWebhookSecret('');
      onRepoAdded(repo);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register repository');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-canvas/75 backdrop-blur-xs flex items-center justify-center px-4"
      onClick={onClose}
    >
      <div
        id="add-repo-modal"
        className="w-full max-w-md rounded-[var(--radius-lg)] bg-surface border border-border-subtle shadow-[var(--shadow-modal)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-border-hairline">
          <h2 className="text-sm font-semibold text-ink-primary">Register Git Repository</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1 rounded-[4px] text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.05] transition-colors cursor-pointer"
          >
            <RiCloseLine className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && <AlertBanner tone="danger" title={error} />}

          <div>
            <FieldLabel htmlFor="repo-name-input">Repository Name</FieldLabel>
            <Input
              id="repo-name-input"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. billing-api"
            />
          </div>

          <div>
            <FieldLabel htmlFor="repo-url-input">Git Clone URL</FieldLabel>
            <Input
              id="repo-url-input"
              required
              mono
              value={gitUrl}
              onChange={(e) => setGitUrl(e.target.value)}
              placeholder="https://github.com/org/repo.git"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel htmlFor="repo-branch-input">Default Branch</FieldLabel>
              <Input
                id="repo-branch-input"
                mono
                value={defaultBranch}
                onChange={(e) => setDefaultBranch(e.target.value)}
                placeholder="main"
              />
            </div>
            <div>
              <FieldLabel htmlFor="repo-token-input" optional>
                Auth Token
              </FieldLabel>
              <Input
                id="repo-token-input"
                type="password"
                mono
                value={authToken}
                onChange={(e) => setAuthToken(e.target.value)}
                placeholder="ghp_..."
              />
            </div>
          </div>

          <div>
            <FieldLabel htmlFor="repo-webhook-input" optional>
              Webhook Secret
            </FieldLabel>
            <Input
              id="repo-webhook-input"
              type="password"
              mono
              value={webhookSecret}
              onChange={(e) => setWebhookSecret(e.target.value)}
              placeholder="HMAC secret for GitHub/GitLab sync"
            />
            <FieldMessage>
              Required to accept incoming GitHub or GitLab webhook deliveries.
            </FieldMessage>
          </div>

          <div className="pt-2 flex items-center justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button
              id="submit-add-repo"
              type="submit"
              variant="primary"
              size="sm"
              loading={submitting}
            >
              {submitting ? 'Registering...' : 'Register & Index'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
