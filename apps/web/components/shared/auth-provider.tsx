"use client";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
} from "react";
import { api, ApiError } from "@/lib/api";
import { User } from "@/lib/types";
const AuthContext = createContext<{
  user: User | null;
  loading: boolean;
  error: string;
  setUser: (user: User | null) => void;
  retry: () => void;
} | null>(null);
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setUser(await api<User>("/api/auth/me"));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else setError(e instanceof Error ? e.message : "服务不可用");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    const timeout = setTimeout(() => void load(), 0);
    const expired = () => setUser(null);
    window.addEventListener("loopmate:unauthorized", expired);
    return () => {
      clearTimeout(timeout);
      window.removeEventListener("loopmate:unauthorized", expired);
    };
  }, [load]);
  return (
    <AuthContext.Provider
      value={{ user, loading, error, setUser, retry: load }}
    >
      {children}
    </AuthContext.Provider>
  );
}
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("AuthProvider missing");
  return context;
}
