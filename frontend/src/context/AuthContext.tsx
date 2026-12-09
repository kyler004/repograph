import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { apiClient, refreshAccessToken, setAccessToken, setOnAuthFailure } from '../api/client';
import type { AuthUser } from '../types/api';

interface AuthContextValue {
  user: AuthUser | null;
  isAdmin: boolean;
  loading: boolean;
  setupRequired: boolean;
  allowSelfRegistration: boolean;
  setupAdmin: (payload: { email: string; display_name: string; password: string }) => Promise<void>;
  login: (payload: { email: string; password: string }) => Promise<void>;
  register: (payload: { email: string; display_name: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [setupRequired, setSetupRequired] = useState(false);
  const [allowSelfRegistration, setAllowSelfRegistration] = useState(false);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    try {
      const status = await apiClient.getAuthStatus();
      setSetupRequired(status.setup_required);
      setAllowSelfRegistration(status.allow_self_registration);

      if (!status.setup_required) {
        const refreshed = await refreshAccessToken();
        if (refreshed) {
          setUser(refreshed.user);
        } else {
          setUser(null);
        }
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setOnAuthFailure(() => {
      setAccessToken(null);
      setUser(null);
    });
    bootstrap();
    return () => setOnAuthFailure(null);
  }, [bootstrap]);

  const setupAdmin = useCallback(
    async (payload: { email: string; display_name: string; password: string }) => {
      const res = await apiClient.setupAdmin(payload);
      setSetupRequired(false);
      setUser(res.user);
    },
    []
  );

  const login = useCallback(async (payload: { email: string; password: string }) => {
    const res = await apiClient.login(payload);
    setUser(res.user);
  }, []);

  const register = useCallback(
    async (payload: { email: string; display_name: string; password: string }) => {
      const res = await apiClient.register(payload);
      setUser(res.user);
    },
    []
  );

  const logout = useCallback(async () => {
    await apiClient.logout();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const me = await apiClient.getMe();
    setUser(me);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAdmin: user?.role === 'admin',
        loading,
        setupRequired,
        allowSelfRegistration,
        setupAdmin,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider');
  }
  return ctx;
}
