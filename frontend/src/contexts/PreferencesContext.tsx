"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export type NumberFormatLocale = "en-IN" | "en-US";
export type RefreshIntervalSeconds = 0 | 60 | 300;

export interface AppPreferences {
  displayCurrency: "INR";
  numberFormat: NumberFormatLocale;
  compactTables: boolean;
  autoRefreshSeconds: RefreshIntervalSeconds;
}

const DEFAULT_PREFS: AppPreferences = {
  displayCurrency: "INR",
  numberFormat: "en-IN",
  compactTables: false,
  autoRefreshSeconds: 0,
};

const STORAGE_KEY = "investtrack_preferences_v1";

interface PreferencesContextValue {
  prefs: AppPreferences;
  updatePrefs: (patch: Partial<AppPreferences>) => void;
  refreshTick: number;
  triggerRefresh: () => void;
}

const PreferencesContext = createContext<PreferencesContextValue | null>(null);

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [prefs, setPrefs] = useState<AppPreferences>(() => {
    if (typeof window === "undefined") return DEFAULT_PREFS;
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return DEFAULT_PREFS;
      return { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<AppPreferences>) };
    } catch {
      return DEFAULT_PREFS;
    }
  });
  const [refreshTick, setRefreshTick] = useState(0);

  const updatePrefs = useCallback((patch: Partial<AppPreferences>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...patch };
      if (typeof window !== "undefined") {
        try {
          window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        } catch {
          // ignore storage quota errors
        }
      }
      return next;
    });
  }, []);

  const triggerRefresh = useCallback(() => {
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (prefs.autoRefreshSeconds <= 0) return;
    const id = setInterval(() => {
      setRefreshTick((t) => t + 1);
    }, prefs.autoRefreshSeconds * 1000);
    return () => clearInterval(id);
  }, [prefs.autoRefreshSeconds]);

  return (
    <PreferencesContext.Provider
      value={{ prefs, updatePrefs, refreshTick, triggerRefresh }}
    >
      {children}
    </PreferencesContext.Provider>
  );
}

export function usePreferences() {
  const ctx = useContext(PreferencesContext);
  if (!ctx) {
    throw new Error("usePreferences must be used within PreferencesProvider");
  }
  return ctx;
}
