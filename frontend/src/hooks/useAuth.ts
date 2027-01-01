import { useState, useEffect, useCallback } from "react";
import { authService } from "../utils/api";

export interface AuthUser {
  id: number | string;
  username: string;
  name: string;
  display_name?: string | null;
  email?: string;
  bio?: string | null;
  avatar: string;
  picture?: string | null;
  joinDate?: string;
  created_at?: string;
}

interface AuthState {
  currentUser: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
}

export function normalizeAuthUser(raw: any): AuthUser {
  const username = raw.username || "";
  const displayName = raw.display_name || raw.name || username;
  const avatar =
    raw.picture ||
    raw.avatar ||
    `https://api.dicebear.com/7.x/avataaars/svg?seed=${encodeURIComponent(username || "user")}`;

  return {
    id: raw.id,
    username,
    name: displayName,
    display_name: raw.display_name ?? raw.name ?? null,
    email: raw.email,
    bio: raw.bio ?? "",
    avatar,
    picture: raw.picture ?? raw.avatar ?? null,
    joinDate: raw.created_at || raw.joinDate,
    created_at: raw.created_at || raw.joinDate,
  };
}

function readAuthState(): AuthState {
  const token = localStorage.getItem("access_token");
  if (!token) {
    return { currentUser: null, token: null, isAuthenticated: false };
  }

  const stored = localStorage.getItem("currentUser");
  if (stored) {
    try {
      const parsed = JSON.parse(stored);
      return {
        currentUser: normalizeAuthUser(parsed),
        token,
        isAuthenticated: true,
      };
    } catch {
      localStorage.removeItem("currentUser");
    }
  }

  return { currentUser: null, token, isAuthenticated: true };
}

let hydrationPromise: Promise<AuthUser | null> | null = null;

export function useAuth() {
  const [authState, setAuthState] = useState<AuthState>(readAuthState);

  // Sync across tabs and within same tab
  useEffect(() => {
    const syncState = () => setAuthState(readAuthState());
    window.addEventListener("storage", syncState);
    window.addEventListener("cinelog-auth-change", syncState);
    return () => {
      window.removeEventListener("storage", syncState);
      window.removeEventListener("cinelog-auth-change", syncState);
    };
  }, []);

  // Hydrate fresh user profile from backend when token exists
  useEffect(() => {
    if (!authState.token) return;
    if (authState.currentUser && authState.currentUser.name && authState.currentUser.username) {
      return;
    }

    let cancelled = false;
    if (!hydrationPromise) {
      hydrationPromise = authService
        .getCurrentUser()
        .then((data) => {
          const normalized = normalizeAuthUser(data);
          localStorage.setItem("currentUser", JSON.stringify(normalized));
          window.dispatchEvent(new Event("cinelog-auth-change"));
          return normalized;
        })
        .catch(() => null)
        .finally(() => {
          hydrationPromise = null;
        });
    }

    hydrationPromise.then((user) => {
      if (!cancelled && user) {
        setAuthState({
          currentUser: user,
          token: localStorage.getItem("access_token"),
          isAuthenticated: true,
        });
      }
    });

    return () => {
      cancelled = true;
    };
  }, [authState.token, authState.currentUser]);

  const login = useCallback((user: any, token?: string) => {
    if (token) {
      localStorage.setItem("access_token", token);
    }
    const normalized = normalizeAuthUser(user);
    localStorage.setItem("currentUser", JSON.stringify(normalized));
    window.dispatchEvent(new Event("cinelog-auth-change"));
    setAuthState({
      currentUser: normalized,
      token: token || localStorage.getItem("access_token"),
      isAuthenticated: true,
    });
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("currentUser");
    localStorage.removeItem("access_token");
    window.dispatchEvent(new Event("cinelog-auth-change"));
    setAuthState({ currentUser: null, token: null, isAuthenticated: false });
  }, []);

  const updateUser = useCallback((updates: Partial<AuthUser>) => {
    setAuthState((prev) => {
      if (!prev.currentUser) return prev;
      const updated = normalizeAuthUser({ ...prev.currentUser, ...updates });
      localStorage.setItem("currentUser", JSON.stringify(updated));
      window.dispatchEvent(new Event("cinelog-auth-change"));
      return { ...prev, currentUser: updated };
    });
  }, []);

  return {
    currentUser: authState.currentUser,
    isAuthenticated: authState.isAuthenticated,
    token: authState.token,
    login,
    logout,
    updateUser,
  };
}
