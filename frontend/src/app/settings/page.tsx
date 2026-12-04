"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import {
  usePreferences,
  type NumberFormatLocale,
  type RefreshIntervalSeconds,
} from "@/contexts/PreferencesContext";
import { useHealthCheck } from "@/hooks/useHealthCheck";
import { ApiError } from "@/services/apiClient";
import { marketDataService } from "@/services/marketDataService";
import type { MarketDataStatusResponse, ProviderStatusEntry } from "@/types/marketData";

export default function SettingsPage() {
  const { prefs, updatePrefs } = usePreferences();
  const { data, error, isLoading } = useHealthCheck();
  const { showToast } = useToast();

  const [mdStatus, setMdStatus] = useState<MarketDataStatusResponse | null>(null);
  const [mdLoading, setMdLoading] = useState(true);
  const [syncingProvider, setSyncingProvider] = useState<string | null>(null);

  const loadMarketDataStatus = useCallback(() => {
    marketDataService
      .getStatus()
      .then((res) => setMdStatus(res))
      .catch(() => setMdStatus(null))
      .finally(() => setMdLoading(false));
  }, []);

  useEffect(() => {
    loadMarketDataStatus();
  }, [loadMarketDataStatus]);

  const handleSync = async (provider: ProviderStatusEntry["provider"]) => {
    setSyncingProvider(provider);
    try {
      if (provider === "UPSTOX") await marketDataService.syncIndia();
      if (provider === "MASSIVE") await marketDataService.syncUS();
      if (provider === "MFAPI") await marketDataService.syncNav(true);
      if (provider === "FRANKFURTER") await marketDataService.syncExchangeRates();
      showToast(`Synchronization enqueued for ${provider}.`);
      loadMarketDataStatus();
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.message : `Failed to enqueue ${provider} sync.`,
        "error"
      );
    } finally {
      setSyncingProvider(null);
    }
  };

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-4xl space-y-6"
    >
      <header className="border-b pb-4">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Personal display preferences and external market data synchronization.
        </p>
      </header>

      <div className="space-y-5 rounded-xl border bg-card p-6 text-sm shadow-xs">
        <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-medium">Default Display Currency</p>
            <p className="text-xs text-muted-foreground">
              Consolidated portfolio valuations are normalized in INR.
            </p>
          </div>
          <span className="rounded-md border bg-muted px-3 py-1.5 font-mono text-xs font-semibold">
            {prefs.displayCurrency} (₹)
          </span>
        </div>

        <div className="flex flex-col gap-1.5 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-medium">Number Formatting</p>
            <p className="text-xs text-muted-foreground">
              Choose Indian (1,25,000.00) or International (125,000.00) grouping.
            </p>
          </div>
          <select
            value={prefs.numberFormat}
            onChange={(e) =>
              updatePrefs({ numberFormat: e.target.value as NumberFormatLocale })
            }
            className="rounded-md border bg-background px-3 py-1.5 text-xs"
          >
            <option value="en-IN">Indian (en-IN)</option>
            <option value="en-US">International (en-US)</option>
          </select>
        </div>

        <div className="flex flex-col gap-1.5 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-medium">Compact Table Density</p>
            <p className="text-xs text-muted-foreground">
              Reduce row padding in holdings and transaction tables.
            </p>
          </div>
          <input
            type="checkbox"
            checked={prefs.compactTables}
            onChange={(e) => updatePrefs({ compactTables: e.target.checked })}
            className="h-4 w-4 accent-primary"
          />
        </div>

        <div className="flex flex-col gap-1.5 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-medium">Auto-Refresh Interval</p>
            <p className="text-xs text-muted-foreground">
              Automatically refetch backend portfolio data on a timer.
            </p>
          </div>
          <select
            value={prefs.autoRefreshSeconds}
            onChange={(e) =>
              updatePrefs({
                autoRefreshSeconds: Number(e.target.value) as RefreshIntervalSeconds,
              })
            }
            className="rounded-md border bg-background px-3 py-1.5 text-xs"
          >
            <option value={0}>Manual only</option>
            <option value={60}>Every 60 seconds</option>
            <option value={300}>Every 5 minutes</option>
          </select>
        </div>
      </div>

      {/* Market Data Providers */}
      <div className="space-y-4 rounded-xl border bg-card p-6 text-sm shadow-xs">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold">Market Data Providers &amp; Sync</h2>
            <p className="text-xs text-muted-foreground">
              API credentials are stored strictly in backend environment variables.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={loadMarketDataStatus}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh Status
          </Button>
        </div>

        {mdLoading ? (
          <p className="text-xs text-muted-foreground">Loading provider status...</p>
        ) : !mdStatus ? (
          <p className="text-xs text-muted-foreground">
            Unable to load market data provider status from backend.
          </p>
        ) : (
          <div className="divide-y rounded-lg border">
            {mdStatus.providers.map((p) => (
              <div
                key={p.provider}
                className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{p.provider}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        p.configuration_status === "CONFIGURED"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {p.configuration_status}
                    </span>
                    <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                      {p.data_type}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Latest Data Date:{" "}
                    <strong className="text-foreground">{p.latest_data_date ?? "None"}</strong> ·
                    Last Sync:{" "}
                    <strong className="text-foreground">
                      {p.last_successful_sync
                        ? new Date(p.last_successful_sync).toLocaleString()
                        : "Never"}
                    </strong>
                  </p>
                  {p.last_sync?.error_summary && (
                    <p className="text-xs text-rose-600">
                      Last Error: {p.last_sync.error_summary}
                    </p>
                  )}
                </div>

                <Button
                  size="sm"
                  variant="outline"
                  disabled={syncingProvider === p.provider}
                  onClick={() => handleSync(p.provider)}
                >
                  {syncingProvider === p.provider ? "Syncing..." : "Sync Now"}
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Backend Connectivity */}
      <div className="rounded-xl border bg-card p-6 text-sm shadow-xs">
        <h2 className="text-base font-semibold">System Status</h2>
        <div className="mt-3 space-y-1.5 text-xs text-muted-foreground">
          <p>
            API Status:{" "}
            <strong className="text-foreground">
              {isLoading ? "Checking..." : error ? `Offline (${error})` : data?.status}
            </strong>
          </p>
          <p>
            Database:{" "}
            <strong className="text-foreground">
              {isLoading ? "Checking..." : data?.database ?? "Unavailable"}
            </strong>
          </p>
          <p>
            Server Timezone:{" "}
            <strong className="text-foreground">{data?.timezone ?? "Asia/Kolkata"}</strong>
          </p>
        </div>
      </div>
    </motion.section>
  );
}
