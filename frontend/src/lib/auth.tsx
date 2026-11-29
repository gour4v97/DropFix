import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { getMe, loginUser, registerUser, type AuthUser } from "./api";

const TOKEN_KEY = "dropfix_token";

interface AuthCtx {
  user: AuthUser | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
}

const Ctx = createContext<AuthCtx | null>(null);

function applyIdentity(user: AuthUser | null) {
  try {
    // Verify page reads this key as the voter id
    if (user) localStorage.setItem("dropfix_user_id", `user_${user.id}`);
  } catch { /* storage unavailable */ }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let token: string | null = null;
    try { token = localStorage.getItem(TOKEN_KEY); } catch { /* ignore */ }
    if (!token) { setReady(true); return; }
    getMe(token)
      .then((u) => { setUser(u); applyIdentity(u); })
      .catch(() => { try { localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ } })
      .finally(() => setReady(true));
  }, []);

  const finish = useCallback((token: string, u: AuthUser) => {
    try { localStorage.setItem(TOKEN_KEY, token); } catch { /* ignore */ }
    applyIdentity(u);
    setUser(u);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await loginUser(email, password);
    finish(res.token, res.user);
  }, [finish]);

  const register = useCallback(async (name: string, email: string, password: string) => {
    const res = await registerUser(name, email, password);
    finish(res.token, res.user);
  }, [finish]);

  const logout = useCallback(() => {
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, ready, login, register, logout }), [user, ready, login, register, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth must be used inside AuthProvider");
  return c;
}
