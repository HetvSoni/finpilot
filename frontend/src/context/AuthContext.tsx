import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { api, ApiError, setUnauthorizedHandler } from "@/services/api";
import type { User } from "@/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  loginDemo: () => Promise<void>;
  register: (data: { email: string; full_name: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (u: User) => void;
}

const AuthContext = React.createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<User | null>(null);
  const [loading, setLoading] = React.useState(true);
  const qc = useQueryClient();

  React.useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      qc.clear();
    });
    api.auth
      .me()
      .then(setUser)
      .catch((e) => {
        if (!(e instanceof ApiError) || e.status !== 401) console.warn("Session check failed");
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, [qc]);

  const value = React.useMemo<AuthState>(
    () => ({
      user,
      loading,
      setUser,
      login: async (email, password) => {
        qc.clear();
        setUser(await api.auth.login(email, password));
      },
      loginDemo: async () => {
        qc.clear();
        setUser(await api.auth.demo());
      },
      register: async (data) => {
        qc.clear();
        setUser(await api.auth.register(data));
      },
      logout: async () => {
        await api.auth.logout().catch(() => undefined);
        qc.clear();
        setUser(null);
      },
    }),
    [user, loading, qc],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = React.useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
