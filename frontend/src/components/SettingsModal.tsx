import { useCallback, useEffect, useState } from 'react';
import {
  RiAddLine,
  RiCheckLine,
  RiCloseLine,
  RiDeleteBinLine,
  RiFileCopyLine,
  RiKey2Line,
  RiLockPasswordLine,
  RiTeamLine,
} from '@remixicon/react';
import { apiClient } from '../api/client';
import type {
  ApiKeyCreatedResponse,
  ApiKeyItem,
  AuthUser,
  UserRole,
} from '../types/api';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  FieldLabel,
  Input,
  Select,
  UnderlineTabs,
  type TabItem,
} from './ui';

export type SettingsTab = 'keys' | 'password' | 'users';

interface SettingsModalProps {
  open: boolean;
  user: AuthUser;
  initialTab?: SettingsTab;
  onClose: () => void;
}

export function SettingsModal({
  open,
  user,
  initialTab = 'keys',
  onClose,
}: SettingsModalProps) {
  const isAdmin = user.role === 'admin';
  const [activeTab, setActiveTab] = useState<SettingsTab>(initialTab);

  // API Keys state
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [keysLoading, setKeysLoading] = useState(false);
  const [keyName, setKeyName] = useState('');
  const [keyScope, setKeyScope] = useState<UserRole>('viewer');
  const [keyExpiry, setKeyExpiry] = useState<string>('90');
  const [createdKey, setCreatedKey] = useState<ApiKeyCreatedResponse | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [keySubmitting, setKeySubmitting] = useState(false);

  // Password state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [pwSubmitting, setPwSubmitting] = useState(false);
  const [pwSuccess, setPwSuccess] = useState<string | null>(null);

  // Users state (admin)
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [newUserName, setNewUserName] = useState('');
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState<UserRole>('viewer');
  const [userSubmitting, setUserSubmitting] = useState(false);

  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setActiveTab(initialTab === 'users' && !isAdmin ? 'keys' : initialTab);
      setError(null);
      setPwSuccess(null);
    }
  }, [open, initialTab, isAdmin]);

  const loadApiKeys = useCallback(async () => {
    setKeysLoading(true);
    try {
      const list = await apiClient.listApiKeys();
      setApiKeys(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load API keys');
    } finally {
      setKeysLoading(false);
    }
  }, []);

  const loadUsers = useCallback(async () => {
    if (!isAdmin) return;
    setUsersLoading(true);
    try {
      const list = await apiClient.listUsers();
      setUsers(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users');
    } finally {
      setUsersLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    if (!open) return;
    if (activeTab === 'keys') {
      loadApiKeys();
    } else if (activeTab === 'users' && isAdmin) {
      loadUsers();
    }
  }, [open, activeTab, isAdmin, loadApiKeys, loadUsers]);

  if (!open) return null;

  const tabs: Array<TabItem<SettingsTab>> = [
    {
      id: 'keys',
      label: 'API Keys',
      buttonId: 'settings-tab-keys',
      icon: <RiKey2Line className="w-3.5 h-3.5" />,
    },
    {
      id: 'password',
      label: 'Password',
      buttonId: 'settings-tab-password',
      icon: <RiLockPasswordLine className="w-3.5 h-3.5" />,
    },
    ...(isAdmin
      ? [
          {
            id: 'users' as const,
            label: 'Users',
            buttonId: 'settings-tab-users',
            icon: <RiTeamLine className="w-3.5 h-3.5" />,
          },
        ]
      : []),
  ];

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setKeySubmitting(true);
    try {
      const created = await apiClient.createApiKey({
        name: keyName.trim(),
        scope_role: isAdmin ? keyScope : 'viewer',
        expires_in_days: keyExpiry === 'never' ? null : Number(keyExpiry),
      });
      setCreatedKey(created);
      setCopiedKey(false);
      setKeyName('');
      await loadApiKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create API key');
    } finally {
      setKeySubmitting(false);
    }
  };

  const handleRevokeKey = async (keyId: string) => {
    setError(null);
    try {
      await apiClient.revokeApiKey(keyId);
      await loadApiKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to revoke API key');
    }
  };

  const handleCopyKey = async () => {
    if (!createdKey) return;
    await navigator.clipboard.writeText(createdKey.api_key);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 1800);
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setPwSuccess(null);
    if (newPassword !== confirmPassword) {
      setError('New passwords do not match.');
      return;
    }
    setPwSubmitting(true);
    try {
      await apiClient.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setPwSuccess('Password updated. Active refresh sessions have been revoked.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update password');
    } finally {
      setPwSubmitting(false);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setUserSubmitting(true);
    try {
      await apiClient.createUser({
        email: newUserEmail.trim(),
        display_name: newUserName.trim(),
        password: newUserPassword,
        role: newUserRole,
      });
      setNewUserName('');
      setNewUserEmail('');
      setNewUserPassword('');
      setNewUserRole('viewer');
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user');
    } finally {
      setUserSubmitting(false);
    }
  };

  const handleToggleRole = async (target: AuthUser) => {
    setError(null);
    try {
      await apiClient.updateUser(target.id, {
        role: target.role === 'admin' ? 'viewer' : 'admin',
      });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update user role');
    }
  };

  const handleToggleActive = async (target: AuthUser) => {
    setError(null);
    try {
      await apiClient.updateUser(target.id, { is_active: !target.is_active });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update user status');
    }
  };

  const handleDeleteUser = async (target: AuthUser) => {
    setError(null);
    try {
      await apiClient.deleteUser(target.id);
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete user');
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-canvas/75 backdrop-blur-xs flex items-center justify-center px-4 py-6"
      onClick={onClose}
    >
      <div
        id="settings-modal"
        className="w-full max-w-2xl max-h-[85vh] flex flex-col rounded-[var(--radius-lg)] bg-surface border border-border-subtle shadow-[var(--shadow-modal)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-border-hairline">
          <div className="flex items-center gap-2.5 min-w-0">
            <h2 className="text-sm font-semibold text-ink-primary truncate">
              Account &amp; Access
            </h2>
            <Badge variant={isAdmin ? 'cobalt' : 'navy'} mono>
              {user.role}
            </Badge>
            <span className="text-xs font-mono text-ink-muted truncate hidden sm:inline">
              {user.email}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings modal"
            className="p-1 rounded-[4px] text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.05] transition-colors cursor-pointer"
          >
            <RiCloseLine className="w-4 h-4" />
          </button>
        </div>

        <div className="px-5 pt-3 bg-shell border-b border-border-hairline">
          <UnderlineTabs
            tabs={tabs}
            activeId={activeTab}
            onChange={(tab) => {
              setError(null);
              setPwSuccess(null);
              setActiveTab(tab);
            }}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {error && <AlertBanner tone="danger" title={error} onDismiss={() => setError(null)} />}

          {activeTab === 'keys' && (
            <div className="space-y-4">
              {createdKey && (
                <div id="created-api-key-banner" className="space-y-2">
                  <AlertBanner
                    tone="warning"
                    title="Copy your new API key now — it will not be shown again."
                  />
                  <Card variant="canvas" className="p-3 flex items-center justify-between gap-2">
                    <code
                      id="created-api-key-value"
                      className="text-xs font-mono text-signal-300 break-all"
                    >
                      {createdKey.api_key}
                    </code>
                    <Button
                      id="copy-api-key-button"
                      variant="secondary"
                      size="xs"
                      leadingIcon={
                        copiedKey ? (
                          <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                        ) : (
                          <RiFileCopyLine className="w-3.5 h-3.5" />
                        )
                      }
                      onClick={handleCopyKey}
                      className="shrink-0"
                    >
                      {copiedKey ? 'Copied' : 'Copy'}
                    </Button>
                  </Card>
                </div>
              )}

              <Card variant="subtle" className="p-4">
                <form onSubmit={handleCreateKey} className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
                  <div className="sm:col-span-5">
                    <FieldLabel htmlFor="api-key-name-input">Key Name</FieldLabel>
                    <Input
                      id="api-key-name-input"
                      required
                      value={keyName}
                      onChange={(e) => setKeyName(e.target.value)}
                      placeholder="e.g. github-actions-ci"
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <FieldLabel htmlFor="api-key-scope-select">Scope Role</FieldLabel>
                    <Select
                      id="api-key-scope-select"
                      value={isAdmin ? keyScope : 'viewer'}
                      onChange={(e) => setKeyScope(e.target.value as UserRole)}
                      disabled={!isAdmin}
                      className="w-full"
                    >
                      <option value="viewer">viewer</option>
                      {isAdmin && <option value="admin">admin</option>}
                    </Select>
                  </div>
                  <div className="sm:col-span-2">
                    <FieldLabel htmlFor="api-key-expiry-select">Expires</FieldLabel>
                    <Select
                      id="api-key-expiry-select"
                      value={keyExpiry}
                      onChange={(e) => setKeyExpiry(e.target.value)}
                      className="w-full"
                    >
                      <option value="30">30d</option>
                      <option value="90">90d</option>
                      <option value="365">365d</option>
                      <option value="never">Never</option>
                    </Select>
                  </div>
                  <div className="sm:col-span-2">
                    <Button
                      id="create-api-key-button"
                      type="submit"
                      variant="primary"
                      size="md"
                      loading={keySubmitting}
                      leadingIcon={<RiAddLine className="w-3.5 h-3.5" />}
                      className="w-full"
                    >
                      Create
                    </Button>
                  </div>
                </form>
              </Card>

              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                  Personal API Keys ({apiKeys.length})
                </div>
                {keysLoading && apiKeys.length === 0 && (
                  <div className="text-xs text-ink-muted py-4">Loading API keys...</div>
                )}
                {!keysLoading && apiKeys.length === 0 && (
                  <Card variant="subtle" className="p-4 text-center text-xs text-ink-muted">
                    No API keys created yet. Use a key via{' '}
                    <code className="font-mono text-ink-secondary">X-API-Key: rg_...</code> in CI.
                  </Card>
                )}
                {apiKeys.map((k) => {
                  const isRevoked = Boolean(k.revoked_at);
                  return (
                    <Card
                      key={k.id}
                      variant="subtle"
                      className="px-3.5 py-2.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-medium text-ink-primary">{k.name}</span>
                          <code className="text-[11px] font-mono text-ink-muted">
                            {k.key_prefix}…
                          </code>
                          <Badge variant={k.scope_role === 'admin' ? 'cobalt' : 'navy'} mono>
                            {k.scope_role}
                          </Badge>
                          {isRevoked ? (
                            <Badge variant="crimson">Revoked</Badge>
                          ) : (
                            <Badge variant="signal">Active</Badge>
                          )}
                        </div>
                        <div className="mt-1 text-[11px] font-mono text-ink-muted flex items-center gap-2 flex-wrap">
                          <span>
                            Created {new Date(k.created_at).toLocaleDateString()}
                          </span>
                          {k.expires_at && (
                            <span>· Expires {new Date(k.expires_at).toLocaleDateString()}</span>
                          )}
                          {k.last_used_at && (
                            <span>· Last used {new Date(k.last_used_at).toLocaleDateString()}</span>
                          )}
                        </div>
                      </div>

                      {!isRevoked && (
                        <Button
                          variant="danger"
                          size="xs"
                          aria-label={`Revoke ${k.name}`}
                          onClick={() => handleRevokeKey(k.id)}
                          className="shrink-0"
                        >
                          Revoke
                        </Button>
                      )}
                    </Card>
                  );
                })}
              </div>
            </div>
          )}

          {activeTab === 'password' && (
            <Card variant="subtle" className="p-4">
              <form onSubmit={handleChangePassword} className="space-y-3.5 max-w-md">
                {pwSuccess && <AlertBanner tone="success" title={pwSuccess} />}

                <div>
                  <FieldLabel htmlFor="current-password-input">Current Password</FieldLabel>
                  <Input
                    id="current-password-input"
                    type="password"
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="new-password-input">New Password</FieldLabel>
                  <Input
                    id="new-password-input"
                    type="password"
                    required
                    minLength={8}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="confirm-new-password-input">Confirm New Password</FieldLabel>
                  <Input
                    id="confirm-new-password-input"
                    type="password"
                    required
                    minLength={8}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                  />
                </div>
                <Button
                  id="change-password-submit"
                  type="submit"
                  variant="primary"
                  size="sm"
                  loading={pwSubmitting}
                >
                  Update Password
                </Button>
              </form>
            </Card>
          )}

          {activeTab === 'users' && isAdmin && (
            <div className="space-y-4">
              <Card variant="subtle" className="p-4">
                <form onSubmit={handleCreateUser} className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
                  <div className="sm:col-span-3">
                    <FieldLabel htmlFor="create-user-name-input">Name</FieldLabel>
                    <Input
                      id="create-user-name-input"
                      required
                      value={newUserName}
                      onChange={(e) => setNewUserName(e.target.value)}
                      placeholder="Jane Doe"
                    />
                  </div>
                  <div className="sm:col-span-4">
                    <FieldLabel htmlFor="create-user-email-input">Email</FieldLabel>
                    <Input
                      id="create-user-email-input"
                      type="email"
                      required
                      value={newUserEmail}
                      onChange={(e) => setNewUserEmail(e.target.value)}
                      placeholder="viewer@repograph.local"
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <FieldLabel htmlFor="create-user-password-input">Password</FieldLabel>
                    <Input
                      id="create-user-password-input"
                      type="password"
                      required
                      minLength={8}
                      value={newUserPassword}
                      onChange={(e) => setNewUserPassword(e.target.value)}
                      placeholder="Min 8 chars"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <FieldLabel htmlFor="create-user-role-select">Role</FieldLabel>
                    <Select
                      id="create-user-role-select"
                      value={newUserRole}
                      onChange={(e) => setNewUserRole(e.target.value as UserRole)}
                      className="w-full"
                    >
                      <option value="viewer">viewer</option>
                      <option value="admin">admin</option>
                    </Select>
                  </div>
                  <div className="sm:col-span-12 flex justify-end">
                    <Button
                      id="create-user-submit"
                      type="submit"
                      variant="primary"
                      size="sm"
                      loading={userSubmitting}
                      leadingIcon={<RiAddLine className="w-3.5 h-3.5" />}
                    >
                      Add User
                    </Button>
                  </div>
                </form>
              </Card>

              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                  Workspace Users ({users.length})
                </div>
                {usersLoading && users.length === 0 && (
                  <div className="text-xs text-ink-muted py-4">Loading users...</div>
                )}
                {users.map((u) => {
                  const isSelf = u.id === user.id;
                  return (
                    <Card
                      key={u.id}
                      variant="subtle"
                      className="px-3.5 py-2.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-medium text-ink-primary">
                            {u.display_name}
                          </span>
                          <Badge variant={u.role === 'admin' ? 'cobalt' : 'navy'} mono>
                            {u.role}
                          </Badge>
                          <Badge variant={u.is_active ? 'signal' : 'crimson'}>
                            {u.is_active ? 'Active' : 'Disabled'}
                          </Badge>
                          {isSelf && <Badge variant="outline">You</Badge>}
                        </div>
                        <div className="mt-0.5 text-[11px] font-mono text-ink-muted truncate">
                          {u.email}
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => handleToggleRole(u)}
                        >
                          {u.role === 'admin' ? 'Demote' : 'Make Admin'}
                        </Button>
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => handleToggleActive(u)}
                        >
                          {u.is_active ? 'Disable' : 'Enable'}
                        </Button>
                        <Button
                          variant="danger"
                          size="xs"
                          disabled={isSelf}
                          aria-label={`Delete ${u.email}`}
                          onClick={() => handleDeleteUser(u)}
                        >
                          <RiDeleteBinLine className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </Card>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
