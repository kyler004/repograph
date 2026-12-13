import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  RiArrowRightLine,
  RiCloseLine,
  RiGithubLine,
  RiGitRepositoryCommitsFill,
  RiMenuLine,
} from '@remixicon/react';
import { useAuth } from '../../context/AuthContext';
import { navigate } from '../../utils/navigation';
import { Badge, Button } from '../ui';

const NAV_LINKS = [
  { href: '#pipeline', label: 'Pipeline' },
  { href: '#diagnostics', label: 'Diagnostics' },
  { href: '#quickstart', label: 'Quickstart' },
];

export function LandingNavbar() {
  const { user, setupRequired } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const primaryHref = user ? '/app' : '/login';
  const primaryLabel = user
    ? 'Launch Workspace'
    : setupRequired
    ? 'Initialize Workspace'
    : 'Launch Workspace';

  const scrollToTop = () => {
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <header className="sticky top-0 z-40 border-b border-border-hairline bg-canvas/85 backdrop-blur-md">
      <div className="max-w-[1200px] mx-auto px-4 sm:px-8 h-16 flex items-center justify-between gap-2 sm:gap-4">
        {/* Brand */}
        <button
          type="button"
          onClick={scrollToTop}
          className="flex items-center gap-2 sm:gap-2.5 shrink-0 text-left rounded-[7px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70 cursor-pointer hover:opacity-90 transition-opacity"
        >
          <span className="w-8 h-8 rounded-[8px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50 shadow-[var(--shadow-button)]">
            <RiGitRepositoryCommitsFill className="w-4 h-4" />
          </span>
          <span className="flex items-center gap-2">
            <span className="text-[15px] font-bold tracking-[-0.02em] text-ink-primary">
              RepoGraph
            </span>
            <span className="hidden sm:inline-flex">
              <Badge variant="navy" mono>
                v1.0
              </Badge>
            </span>
          </span>
        </button>

        {/* Desktop Nav Links */}
        <nav aria-label="Primary" className="hidden md:flex items-center gap-1">
          {NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="px-3 py-1.5 rounded-[var(--radius-sm)] text-[13px] font-medium text-ink-secondary hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors"
            >
              {item.label}
            </a>
          ))}
          <a
            href="https://github.com/kyler004/repograph"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[var(--radius-sm)] text-[13px] font-medium text-ink-secondary hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors"
          >
            <RiGithubLine className="w-4 h-4" />
            <span>GitHub</span>
          </a>
        </nav>

        {/* Actions */}
        <div className="flex items-center gap-2 shrink-0">
          {user ? (
            <>
              <span className="hidden sm:inline-flex">
                <Badge variant="navy">{user.display_name}</Badge>
              </span>
              <Button
                id="nav-launch-workspace-btn"
                variant="primary"
                size="sm"
                trailingIcon={<RiArrowRightLine className="w-3.5 h-3.5" />}
                onClick={() => navigate('/app')}
              >
                {primaryLabel}
              </Button>
            </>
          ) : (
            <>
              <span className="hidden sm:inline-flex">
                <Button
                  id="nav-signin-btn"
                  variant="ghost"
                  size="sm"
                  onClick={() => navigate('/login')}
                >
                  Sign In
                </Button>
              </span>
              <Button
                id="nav-launch-workspace-btn"
                variant="primary"
                size="sm"
                trailingIcon={<RiArrowRightLine className="w-3.5 h-3.5" />}
                onClick={() => navigate(primaryHref)}
              >
                {primaryLabel}
              </Button>
            </>
          )}

          {/* Mobile Menu Toggle */}
          <button
            type="button"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
            className="md:hidden h-8 w-8 rounded-[var(--radius-sm)] border border-border-subtle bg-surface-subtle hover:bg-surface text-ink-secondary hover:text-ink-primary inline-flex items-center justify-center transition-colors cursor-pointer"
          >
            {mobileOpen ? <RiCloseLine className="w-4 h-4" /> : <RiMenuLine className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Dropdown */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18 }}
            className="md:hidden overflow-hidden border-t border-border-hairline bg-shell"
          >
            <div className="px-5 py-3 space-y-1">
              {NAV_LINKS.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className="block px-3 py-2 rounded-[var(--radius-sm)] text-sm text-ink-secondary hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors"
                >
                  {item.label}
                </a>
              ))}
              <a
                href="https://github.com/kyler004/repograph"
                target="_blank"
                rel="noreferrer"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 px-3 py-2 rounded-[var(--radius-sm)] text-sm text-ink-secondary hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors"
              >
                <RiGithubLine className="w-4 h-4" />
                <span>GitHub Repository</span>
              </a>
              {!user && (
                <div className="pt-2 border-t border-border-hairline">
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    onClick={() => {
                      setMobileOpen(false);
                      navigate('/login');
                    }}
                  >
                    Sign In
                  </Button>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
