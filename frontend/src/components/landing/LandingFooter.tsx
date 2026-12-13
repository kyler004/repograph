import {
  RiArrowRightLine,
  RiArrowRightUpLine,
  RiGithubLine,
  RiGitRepositoryCommitsFill,
} from '@remixicon/react';
import { useAuth } from '../../context/AuthContext';
import { navigate } from '../../utils/navigation';
import { Button } from '../ui';

export function LandingFooter() {
  const { user, setupRequired } = useAuth();
  const targetRoute = user ? '/app' : '/login';
  const ctaLabel = user
    ? 'Launch Workspace'
    : setupRequired
    ? 'Initialize Workspace'
    : 'Launch Workspace';

  return (
    <footer className="border-t border-border-hairline bg-shell/40">
      {/* Closing CTA Band */}
      <div className="max-w-[1200px] mx-auto px-5 sm:px-8 py-20 text-center">
        <div className="max-w-xl mx-auto">
          <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            Ready to Explore
          </div>
          <h2 className="mt-3 text-2xl sm:text-3xl font-bold tracking-[-0.025em] text-ink-primary">
            Map your repositories before the next refactor.
          </h2>
          <p className="mt-3 text-sm text-ink-secondary leading-relaxed">
            Inspect cross-service HTTP contracts, spot orphaned routes, and quantify N-hop blast
            radius before opening your next pull request.
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <Button
              id="footer-launch-workspace-btn"
              variant="primary"
              size="lg"
              trailingIcon={<RiArrowRightLine className="w-4 h-4" />}
              onClick={() => navigate(targetRoute)}
            >
              {ctaLabel}
            </Button>
            <a
              href="https://github.com/kyler004/repograph"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center justify-center gap-2 h-10 px-4 rounded-[var(--radius-md)] text-sm font-medium bg-transparent hover:bg-navy-50/[0.04] text-ink-secondary hover:text-ink-primary border border-border-subtle hover:border-border-strong transition-colors"
            >
              <RiGithubLine className="w-4 h-4" />
              <span>View on GitHub</span>
              <RiArrowRightUpLine className="w-3.5 h-3.5 text-ink-muted" />
            </a>
          </div>
        </div>
      </div>

      {/* Bottom Footer Bar */}
      <div className="border-t border-border-hairline">
        <div className="max-w-[1200px] mx-auto px-5 sm:px-8 py-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-ink-muted">
          <div className="flex items-center gap-2.5">
            <span className="w-6 h-6 rounded-[6px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50">
              <RiGitRepositoryCommitsFill className="w-3.5 h-3.5" />
            </span>
            <span className="font-semibold text-ink-primary">RepoGraph</span>
            <span className="text-ink-subtle">·</span>
            <span>Multi-repository architectural intelligence</span>
          </div>

          <div className="flex flex-wrap items-center gap-5">
            <button
              type="button"
              onClick={() => navigate('/app')}
              className="hover:text-ink-primary transition-colors cursor-pointer"
            >
              Workspace
            </button>
            <button
              type="button"
              onClick={() => navigate('/login')}
              className="hover:text-ink-primary transition-colors cursor-pointer"
            >
              Sign In
            </button>
            <button
              id="footer-design-system-link"
              type="button"
              onClick={() => navigate('/design')}
              className="hover:text-ink-primary transition-colors cursor-pointer"
            >
              Design System
            </button>
            <a
              href="https://github.com/kyler004/repograph"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-ink-primary transition-colors"
            >
              <span>GitHub</span>
              <RiArrowRightUpLine className="w-3 h-3" />
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
