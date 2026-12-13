import { useEffect, useState } from 'react';
import {
  RiArrowLeftLine,
  RiGitRepositoryCommitsFill,
  RiLockLine,
  RiMailLine,
  RiShieldKeyholeLine,
  RiUserLine,
} from '@remixicon/react';
import { AlertBanner, Badge, Button, Card, FieldLabel, Input } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { navigate, replaceRoute } from '../utils/navigation';

export function AuthPage() {
  const { user, loading, setupRequired, allowSelfRegistration, setupAdmin, login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');

  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && user) {
      replaceRoute('/app');
    }
  }, [loading, user]);

  const isSetup = setupRequired;
  const isRegister = !isSetup && mode === 'register' && allowSelfRegistration;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if ((isSetup || isRegister) && password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      if (isSetup) {
        await setupAdmin({
          email: email.trim(),
          display_name: displayName.trim(),
          password,
        });
      } else if (isRegister) {
        await register({
          email: email.trim(),
          display_name: displayName.trim(),
          password,
        });
      } else {
        await login({
          email: email.trim(),
          password,
        });
      }
      navigate('/app');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-canvas text-ink-primary flex flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        {/* Brand Header */}
        <div className="flex flex-col items-center text-center">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="flex flex-col items-center rounded-[var(--radius-md)] p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70 cursor-pointer hover:opacity-90 transition-opacity"
          >
            <div className="w-10 h-10 rounded-[10px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50 shadow-[var(--shadow-button)]">
              <RiGitRepositoryCommitsFill className="w-5 h-5" />
            </div>
            <div className="mt-3 flex items-center gap-2">
              <h1 className="text-lg font-bold tracking-[-0.02em] text-ink-primary">
                RepoGraph
              </h1>
              <Badge variant="navy" mono>
                v1.0
              </Badge>
            </div>
          </button>
          <p className="mt-1 text-xs text-ink-muted">
            Multi-repository architectural intelligence &amp; blast-radius explorer
          </p>
        </div>

        {/* Auth Card */}
        <Card variant="surface" className="p-6">
          <div className="flex items-start justify-between gap-3 mb-5">
            <div>
              <h2 className="text-[15px] font-semibold text-ink-primary tracking-[-0.015em]">
                {isSetup
                  ? 'Initialize Workspace Admin'
                  : isRegister
                  ? 'Create Viewer Account'
                  : 'Sign In to Workspace'}
              </h2>
              <p className="mt-1 text-xs text-ink-muted leading-relaxed">
                {isSetup
                  ? 'Create the initial administrator account to manage repositories and access.'
                  : isRegister
                  ? 'Register a read-only viewer account to explore dependency graphs.'
                  : 'Authenticate with your workspace email and password.'}
              </p>
            </div>
            {isSetup && (
              <Badge variant="cobalt" icon={<RiShieldKeyholeLine className="w-3 h-3" />}>
                Setup
              </Badge>
            )}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {error && <AlertBanner tone="danger" title={error} />}

            {(isSetup || isRegister) && (
              <div>
                <FieldLabel htmlFor="auth-display-name">Display Name</FieldLabel>
                <Input
                  id="auth-display-name"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  leadingIcon={<RiUserLine className="w-3.5 h-3.5" />}
                  placeholder="Alex Rivera"
                />
              </div>
            )}

            <div>
              <FieldLabel htmlFor="auth-email">Email Address</FieldLabel>
              <Input
                id="auth-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                leadingIcon={<RiMailLine className="w-3.5 h-3.5" />}
                placeholder="admin@repograph.local"
              />
            </div>

            <div>
              <FieldLabel htmlFor="auth-password">Password</FieldLabel>
              <Input
                id="auth-password"
                type="password"
                required
                minLength={isSetup || isRegister ? 8 : 1}
                autoComplete={isSetup || isRegister ? 'new-password' : 'current-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                leadingIcon={<RiLockLine className="w-3.5 h-3.5" />}
                placeholder="••••••••••••"
              />
            </div>

            {(isSetup || isRegister) && (
              <div>
                <FieldLabel htmlFor="auth-confirm-password">Confirm Password</FieldLabel>
                <Input
                  id="auth-confirm-password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  leadingIcon={<RiLockLine className="w-3.5 h-3.5" />}
                  placeholder="••••••••••••"
                />
              </div>
            )}

            <Button
              id="auth-submit-button"
              type="submit"
              variant="primary"
              size="md"
              loading={submitting}
              className="w-full mt-1"
            >
              {isSetup
                ? 'Create Admin & Continue'
                : isRegister
                ? 'Create Account'
                : 'Sign In'}
            </Button>
          </form>

          {!isSetup && allowSelfRegistration && (
            <div className="mt-4 pt-4 border-t border-border-hairline text-center">
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setMode(mode === 'login' ? 'register' : 'login');
                }}
                className="text-xs text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
              >
                {mode === 'login'
                  ? 'Need an account? Create a viewer account'
                  : 'Already have an account? Sign in'}
              </button>
            </div>
          )}
        </Card>

        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="inline-flex items-center gap-1.5 text-xs text-ink-muted hover:text-ink-primary transition-colors cursor-pointer rounded-[var(--radius-sm)] px-2 py-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70"
          >
            <RiArrowLeftLine className="w-3.5 h-3.5" />
            <span>Back to RepoGraph overview</span>
          </button>
        </div>
      </div>
    </div>
  );
}
