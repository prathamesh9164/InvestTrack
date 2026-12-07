"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Lock, RefreshCw, ServerCrash } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { authService } from "@/services/authService";

type AuthState = "loading" | "authenticated" | "unauthenticated" | "backend_unavailable";

interface AuthContextValue {
  authRequired: boolean;
  locking: boolean;
  lockSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  authRequired: true,
  locking: false,
  lockSession: async () => {},
});

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { showToast } = useToast();
  const [authState, setAuthState] = useState<AuthState>("loading");
  const [authRequired, setAuthRequired] = useState(true);
  const [passcode, setPasscode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [locking, setLocking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAuthStatusCheck = useCallback(async () => {
    try {
      const res = await authService.getStatus();
      setAuthRequired(res.auth_required);
      setAuthState(res.authenticated ? "authenticated" : "unauthenticated");
      setError(null);
    } catch (err) {
      setAuthState("backend_unavailable");
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to reach InvestTrack backend to verify your session."
      );
    }
  }, []);

  const handleRetry = useCallback(() => {
    setAuthState("loading");
    setError(null);
    void runAuthStatusCheck();
  }, [runAuthStatusCheck]);

  useEffect(() => {
    let active = true;
    authService
      .getStatus()
      .then((res) => {
        if (!active) return;
        setAuthRequired(res.auth_required);
        setAuthState(res.authenticated ? "authenticated" : "unauthenticated");
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setAuthState("backend_unavailable");
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to reach InvestTrack backend to verify your session."
        );
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleSessionExpired = () => {
      setAuthState((prev) => {
        if (prev === "authenticated") {
          setError("Your session has expired. Enter your passcode to unlock.");
          return "unauthenticated";
        }
        return prev;
      });
    };
    window.addEventListener("investtrack:session-expired", handleSessionExpired);
    return () => {
      window.removeEventListener("investtrack:session-expired", handleSessionExpired);
    };
  }, []);

  const handleUnlock = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await authService.login(passcode);
      if (res.authenticated) {
        setAuthState("authenticated");
        setPasscode("");
      } else {
        setError("Authentication was not granted by the server.");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid passcode.");
    } finally {
      setSubmitting(false);
    }
  };

  const lockSession = useCallback(async () => {
    setLocking(true);
    try {
      const res = await authService.logout();
      if (res.authenticated === false) {
        setPasscode("");
        setError(null);
        setAuthState("unauthenticated");
        showToast("Session locked.");
      } else {
        showToast("Server did not confirm session invalidation.", "error");
      }
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setPasscode("");
        setError("Your session has already expired.");
        setAuthState("unauthenticated");
        return;
      }
      showToast(
        err instanceof ApiError
          ? `Could not lock server session: ${err.message}`
          : "Could not lock server session. Backend may be unreachable.",
        "error"
      );
    } finally {
      setLocking(false);
    }
  }, [showToast]);

  if (authState === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-muted-foreground">
        Verifying session...
      </div>
    );
  }

  if (authState === "backend_unavailable") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4">
        <div className="w-full max-w-sm space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6 text-slate-100 shadow-2xl">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500 text-slate-950">
              <ServerCrash className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold">Backend Unavailable</h1>
              <p className="text-xs text-slate-400">
                Session status could not be verified.
              </p>
            </div>
          </div>

          <div className="rounded-md border border-amber-500/40 bg-amber-950/50 px-3 py-2 text-xs text-amber-200">
            {error ?? "Unable to reach InvestTrack backend."}
          </div>

          <Button
            type="button"
            className="w-full"
            onClick={handleRetry}
          >
            <RefreshCw className="mr-2 h-4 w-4" />
            Retry
          </Button>
        </div>
      </div>
    );
  }

  if (authState === "unauthenticated") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4">
        <form
          onSubmit={handleUnlock}
          className="w-full max-w-sm space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6 text-slate-100 shadow-2xl"
        >
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500 text-slate-950">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold">InvestTrack Private Access</h1>
              <p className="text-xs text-slate-400">
                Enter your personal passcode to unlock.
              </p>
            </div>
          </div>

          {error && (
            <div className="rounded-md border border-rose-500/40 bg-rose-950/60 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}

          <input
            type="password"
            required
            autoFocus
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            placeholder="Personal passcode"
            className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500"
          />

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Unlocking..." : "Unlock InvestTrack"}
          </Button>
        </form>
      </div>
    );
  }

  return (
    <AuthContext.Provider value={{ authRequired, locking, lockSession }}>
      {children}
    </AuthContext.Provider>
  );
}
