import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api, getToken, setToken } from "./api";
import { Ctx } from "./auth-context";
import type { Role, User } from "./types";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!!getToken());

  const logout = useCallback(() => { setToken(null); setUser(null); }, []);

  useEffect(() => {
    if (getToken()) {
      api.get<User>("/api/v1/auth/me").then(setUser).catch(() => setToken(null)).finally(() => setLoading(false));
    }
    window.addEventListener("auth-expired", logout);
    return () => window.removeEventListener("auth-expired", logout);
  }, [logout]);

  const login = async (username: string, password: string) => {
    const { access_token } = await api.login(username, password);
    setToken(access_token);
    setUser(await api.get<User>("/api/v1/auth/me"));
  };

  const can = (...roles: Role[]) => !!user && roles.includes(user.role);
  return <Ctx.Provider value={{ user, loading, login, logout, can }}>{children}</Ctx.Provider>;
}