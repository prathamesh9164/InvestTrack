"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError, apiRequest } from "@/services/apiClient";

interface AuthStatusResponse {
  authenticated: boolean;
  auth_required: boolean;
}

export function AuthGate({ children }: { children: ReactNode }) {
  const [checked, setChecked] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [passcode, setPasscode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiRequest<AuthStatusResponse>("/auth/status/")
      .then((res) => {
        if (!active) return;
        setAuthenticated(res.authenticated);
      })
      .catch(() => {
        if (!active) return;
        // If backend is unreachable, allow AppShell to render its own API error states
        setAuthenticated(true);
      })
      .finally(() => {
        if (active) setChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleUnlock = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiRequest<{ authenticated: boolean }>("/auth/login/", {
        method: "POST",
        body: JSON.stringify({ passcode }),
      });
      setAuthenticated(true);
      setPasscode("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid passcode.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!checked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-muted-foreground">
        Verifying session...
      </div>
    );
  }

  if (!authenticated) {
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

  return <>{children}</>;
}
