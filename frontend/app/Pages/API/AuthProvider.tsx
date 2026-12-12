"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type JSX, type ReactNode } from "react";
import { ApiError, apiClient } from "../../libs/api";

interface AuthUser {
  id: string;
  username: string;
  email: string;
  first_name?: string;
  last_name?: string;
  user_type?: string;
  provider_status?: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  error: string | null;
  logout: () => Promise<void>;
  refreshAuth: () => Promise<boolean>;
}

// Create context with default values
const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }): JSX.Element => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const isMounted = useRef(false);

  const performCheck = useCallback(async (): Promise<boolean> => {
    if (typeof window === "undefined") return false;

    try {
      setLoading(true);
      setError(null);
      // apiFetch already retries once through /auth/refresh/ on a 401, so a single
      // /me probe is enough here.
      const userInfo = await apiClient.get<AuthUser>("/user/api/v1/auth/me/");
      setUser(userInfo);
      return true;
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        setUser(null);
      } else {
        // Offline/CORS/5xx: do not sign the user out of the UI for a transient error.
        setError("We could not check your session. Check your connection and try again.");
      }
      return false;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isMounted.current) return;
    isMounted.current = true;

    void performCheck();
  }, [performCheck]);

  const logout = async (): Promise<void> => {
    try {
      setLoading(true);
      setError(null);

      await apiClient.post("/user/logout/");
    } catch (err) {
      console.error("Logout failed:", err);
      const message = err instanceof Error ? err.message : "Logout failed";
      setError(message);
    } finally {
      setUser(null);
      setLoading(false);
    }
  };

  const refreshAuth = async (): Promise<boolean> => {
    return performCheck();
  };

  const value: AuthContextValue = {
    user,
    loading,
    error,
    logout,
    refreshAuth,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
