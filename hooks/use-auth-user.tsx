"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, getAuthToken, setAuthToken } from "@/lib/api";

export interface AuthUser {
  id: string;
  organization_id: string;
  email: string;
  full_name: string;
  department: string;
  roles: string[];
  permissions: string[];
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  loginAsGuest: () => Promise<void>;
  register: (payload: {
    full_name: string;
    email: string;
    password: string;
    department: string;
    organization_name?: string;
    organization_slug?: string;
    headquarters?: string;
    currency?: string;
  }) => Promise<void>;
  logout: () => void;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const PUBLIC_PATHS = ["/login", "/register"];

export function AuthUserProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const pathname = usePathname();
  const router = useRouter();

  const refreshMe = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
    } catch {
      setAuthToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshMe();
  }, [refreshMe]);

  useEffect(() => {
    if (loading) return;
    const isPublic = PUBLIC_PATHS.some((p) => pathname.startsWith(p));
    if (!user && !isPublic) {
      router.replace("/login");
    } else if (user && isPublic) {
      router.replace("/");
    }
  }, [user, loading, pathname, router]);

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    setAuthToken(res.access_token);
    setUser(res.user);
    router.push("/");
  };

  const loginAsGuest = async () => {
    const res = await api.guestLogin();
    setAuthToken(res.access_token);
    setUser(res.user);
    router.push("/");
  };

  const register = async (payload: {
    full_name: string;
    email: string;
    password: string;
    department: string;
    organization_name?: string;
    organization_slug?: string;
    headquarters?: string;
    currency?: string;
  }) => {
    const res = await api.register(payload);
    setAuthToken(res.access_token);
    setUser(res.user);
    router.push("/");
  };

  const logout = () => {
    setAuthToken(null);
    setUser(null);
    router.push("/login");
  };

  const hasPermission = (perm: string) => {
    if (!user) return false;
    return user.permissions.includes("admin:manage") || user.permissions.includes(perm);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, loginAsGuest, register, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuthUser() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuthUser must be used inside AuthUserProvider");
  return ctx;
}
