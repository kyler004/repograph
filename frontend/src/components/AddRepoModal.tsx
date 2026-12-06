import { useState } from 'react';
import { X } from 'lucide-react';
import { apiClient } from '../api/client';
import type { RepoItem } from '../types/api';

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
      className="fixed inset-0 z-50 bg-black/65 backdrop-blur-[2px] flex items-center justify-center px-4"
      onClick={onClose}
    >
      <div
        id="add-repo-modal"
        className="w-full max-w-md rounded-lg bg-[#121922] border border-[#2a394b] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-[#222f3e]">
          <h2 className="text-sm font-semibold text-[#e6edf3]">Register Git Repository</h2>
          <button
            type="button"
            onClick={onClose}
            className="text-[#6e8197] hover:text-[#e6edf3] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-3.5">
          {error && (
            <div className="px-3 py-2 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-[#9fb0c4] mb-1">
              Repository Name
            </label>
            <input
              id="repo-name-input"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. billing-api"
              className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-sm text-[#e6edf3] focus:outline-none focus:border-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[#9fb0c4] mb-1">
              Git Clone URL
            </label>
            <input
              id="repo-url-input"
              required
              value={gitUrl}
              onChange={(e) => setGitUrl(e.target.value)}
              placeholder="https://github.com/org/repo.git or file:///..."
              className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-sm font-mono text-[#e6edf3] focus:outline-none focus:border-teal-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#9fb0c4] mb-1">
                Default Branch
              </label>
              <input
                value={defaultBranch}
                onChange={(e) => setDefaultBranch(e.target.value)}
                placeholder="main"
                className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-sm font-mono text-[#e6edf3] focus:outline-none focus:border-teal-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#9fb0c4] mb-1">
                Auth Token (optional)
              </label>
              <input
                type="password"
                value={authToken}
                onChange={(e) => setAuthToken(e.target.value)}
                placeholder="ghp_..."
                className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-sm font-mono text-[#e6edf3] focus:outline-none focus:border-teal-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[#9fb0c4] mb-1">
              Webhook Secret (optional)
            </label>
            <input
              type="password"
              value={webhookSecret}
              onChange={(e) => setWebhookSecret(e.target.value)}
              placeholder="HMAC secret for GitHub/GitLab sync"
              className="w-full px-3 py-2 rounded-md bg-[#0b0f14] border border-[#243040] text-sm font-mono text-[#e6edf3] focus:outline-none focus:border-teal-500"
            />
          </div>

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 rounded-md border border-[#243040] text-xs font-medium text-[#8b9bb0] hover:text-[#e6edf3] cursor-pointer"
            >
              Cancel
            </button>
            <button
              id="submit-add-repo"
              type="submit"
              disabled={submitting}
              className="px-4 py-1.5 rounded-md bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-xs font-medium text-white cursor-pointer"
            >
              {submitting ? 'Registering...' : 'Register & Index'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
