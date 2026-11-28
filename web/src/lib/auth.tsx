import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import type { AuthMeResponse, AuthUser, PersonalKey, Usage } from "./types";

type AuthMode = "login" | "register";

type AuthContextValue = {
  user: AuthUser | null;
  usage: Usage | null;
  keys: PersonalKey[];
  loading: boolean;
  hasUsers: boolean;
  registrationOpen: boolean;
  privateMode: boolean;
  initialKey: string | null;
  clearInitialKey: () => void;
  modalOpen: boolean;
  modalMode: AuthMode;
  openAuth: (mode?: AuthMode) => void;
  closeAuth: () => void;
  refresh: () => Promise<void>;
  setUsage: (usage: Usage | null) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<string | null>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [keys, setKeys] = useState<PersonalKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [hasUsers, setHasUsers] = useState(true);
  const [registrationOpen, setRegistrationOpen] = useState(false);
  const [privateMode, setPrivateMode] = useState(true);
  const [initialKey, setInitialKey] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<AuthMode>("login");

  const refresh = useCallback(async () => {
    try {
      const status = await api<{
        has_users: boolean;
        registration_open: boolean;
        private_mode: boolean;
        authenticated: boolean;
      }>("/api/auth/status");
      setHasUsers(status.has_users);
      setRegistrationOpen(status.registration_open);
      setPrivateMode(status.private_mode);
      if (!status.authenticated) {
        setUser(null);
        setUsage(null);
        setKeys([]);
        return;
      }
      const me = await api<AuthMeResponse>("/api/auth/me");
      setUser(me.user);
      setUsage(me.usage);
      setKeys(me.keys);
    } catch {
      setUser(null);
      setUsage(null);
      setKeys([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string) => {
      await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setModalOpen(false);
      await refresh();
    },
    [refresh],
  );

  const register = useCallback(
    async (name: string, email: string, password: string) => {
      const res = await api<{ user: AuthUser; usage: Usage; initial_api_key?: string }>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password }),
      });
      const minted = res.initial_api_key || null;
      setInitialKey(minted);
      setModalOpen(false);
      await refresh();
      return minted;
    },
    [refresh],
  );

  const logout = useCallback(async () => {
    await api("/api/auth/logout", { method: "POST" });
    setUser(null);
    setUsage(null);
    setKeys([]);
    setInitialKey(null);
  }, []);

  const openAuth = useCallback((mode: AuthMode = "login") => {
    setModalMode(mode);
    setModalOpen(true);
  }, []);

  const closeAuth = useCallback(() => setModalOpen(false), []);
  const clearInitialKey = useCallback(() => setInitialKey(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      usage,
      keys,
      loading,
      hasUsers,
      registrationOpen,
      privateMode,
      initialKey,
      clearInitialKey,
      modalOpen,
      modalMode,
      openAuth,
      closeAuth,
      refresh,
      setUsage,
      login,
      register,
      logout,
    }),
    [
      user,
      usage,
      keys,
      loading,
      hasUsers,
      registrationOpen,
      privateMode,
      initialKey,
      clearInitialKey,
      modalOpen,
      modalMode,
      openAuth,
      closeAuth,
      refresh,
      login,
      register,
      logout,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("AuthProvider missing");
  return ctx;
}
