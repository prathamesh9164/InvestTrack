"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Camera, SlidersHorizontal, X } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import { usePreferences } from "@/contexts/PreferencesContext";
import { ApiError } from "@/services/apiClient";
import { analyticsService } from "@/services/analyticsService";
import {
  formatCurrency,
  formatPercentage,
  formatPnL,
  formatQuantity,
} from "@/lib/formatters";
import type {
  AllocationHistoryPoint,
  AnalyticsOverview,
  AnalyticsPeriod,
  AssetPerformanceDetail,
  AssetPerformanceItem,
  PerformancePoint,
} from "@/types/analytics";

const PERIODS: AnalyticsPeriod[] = ["1W", "1M", "3M", "6M", "1Y", "3Y", "5Y", "ALL", "CUSTOM"];

export default function AnalyticsPage() {
  const { prefs, refreshTick, triggerRefresh } = usePreferences();
  const { showToast } = useToast();

  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [series, setSeries] = useState<PerformancePoint[]>([]);
  const [allocHistory, setAllocHistory] = useState<AllocationHistoryPoint[]>([]);
  const [assets, setAssets] = useState<AssetPerformanceItem[]>([]);
  const [selectedAssetId, setSelectedAssetId] = useState<string>("");
  const [assetDetail, setAssetDetail] = useState<AssetPerformanceDetail | null>(null);

  const [period, setPeriod] = useState<AnalyticsPeriod>("ALL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [market, setMarket] = useState("");
  const [category, setCategory] = useState("");

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showFilters, setShowFilters] = useState(false);
  const [activeTab, setActiveTab] = useState<"performance" | "allocation" | "asset_breakdown">(
    "performance"
  );
  const filterPopoverRef = useRef<HTMLDivElement>(null);

  const activeFilterCount =
    (market ? 1 : 0) + (category ? 1 : 0) + (selectedAssetId ? 1 : 0);

  const clearSecondaryFilters = () => {
    setMarket("");
    setCategory("");
    setSelectedAssetId("");
  };

  useEffect(() => {
    if (!showFilters) return;
    const handleOutside = (e: MouseEvent) => {
      if (filterPopoverRef.current && !filterPopoverRef.current.contains(e.target as Node)) {
        setShowFilters(false);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowFilters(false);
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [showFilters]);

  useEffect(() => {
    let active = true;
    const queryParams =
      period === "CUSTOM"
        ? {
            start_date: startDate || undefined,
            end_date: endDate || undefined,
            market: market || undefined,
            asset_category: category || undefined,
            asset_id: selectedAssetId || undefined,
          }
        : {
            period,
            market: market || undefined,
            asset_category: category || undefined,
            asset_id: selectedAssetId || undefined,
          };

    Promise.all([
      analyticsService.getOverview(),
      analyticsService.getPerformance(queryParams),
      analyticsService.getAllocationHistory(queryParams),
      analyticsService.getAssetPerformanceList(),
      selectedAssetId
        ? analyticsService.getAssetPerformanceDetail(selectedAssetId, queryParams)
        : Promise.resolve(null),
    ])
      .then(([ov, perf, alloc, assetList, detail]) => {
        if (!active) return;
        setOverview(ov);
        setSeries(perf.series);
        setAllocHistory(alloc.series);
        setAssets(assetList.results);
        setAssetDetail(detail);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load analytics.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [period, startDate, endDate, market, category, selectedAssetId, refreshTick]);

  const handleGenerateSnapshot = async () => {
    setGenerating(true);
    try {
      const res = await analyticsService.generateSnapshot();
      showToast(
        res.created
          ? `Snapshot generated for ${res.snapshot.snapshot_date}.`
          : `Snapshot already exists for ${res.snapshot.snapshot_date}.`
      );
      triggerRefresh();
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.message : "Failed to generate snapshot.",
        "error"
      );
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-72 rounded-xl" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="mx-auto max-w-5xl rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        {error}
      </div>
    );
  }

  const perfChartData = series.map((p) => ({
    date: p.snapshot_date,
    marketValue: p.market_value_inr !== null ? Number(p.market_value_inr) : null,
    invested: Number(p.cost_basis_inr),
    realizedPnl: Number(p.realized_pnl_inr),
    unrealizedPnl: p.unrealized_pnl_inr !== null ? Number(p.unrealized_pnl_inr) : null,
  }));

  const allocChartData = allocHistory.map((a) => ({
    date: a.snapshot_date,
    India: Number(a.india_inr),
    US: Number(a.us_inr),
  }));

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Historical Analytics</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Daily portfolio snapshots, P&amp;L trends, allocation history, and XIRR returns.
          </p>
        </div>
        <Button onClick={handleGenerateSnapshot} disabled={generating} size="sm">
          <Camera className="mr-2 h-4 w-4" />
          {generating ? "Capturing..." : "Capture Daily Snapshot"}
        </Button>
      </header>

      {/* Summary Cards */}
      {overview && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Current Portfolio Value</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {overview.current_market_value_inr !== null
                ? formatCurrency(overview.current_market_value_inr, "INR", prefs.numberFormat)
                : "Unavailable"}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Total Invested</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {formatCurrency(overview.total_invested_capital_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Total P&amp;L</p>
            <p
              className={`mt-1 font-mono text-lg font-semibold ${
                overview.total_pnl_inr === null
                  ? "text-muted-foreground"
                  : Number(overview.total_pnl_inr) >= 0
                    ? "text-emerald-600"
                    : "text-rose-600"
              }`}
            >
              {formatPnL(overview.total_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Absolute Return</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {formatPercentage(overview.overall_return_percentage)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Portfolio XIRR</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {overview.xirr_percentage !== null
                ? formatPercentage(overview.xirr_percentage)
                : "Unavailable"}
            </p>
            {overview.xirr_status !== "CALCULATED" && (
              <p className="mt-0.5 text-[10px] text-muted-foreground">
                {overview.xirr_reason}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Main Filter Bar */}
      <div className="space-y-3 rounded-xl border bg-card p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                  period === p
                    ? "bg-primary text-primary-foreground"
                    : "bg-background text-muted-foreground hover:bg-accent"
                }`}
              >
                {p}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <div className="relative" ref={filterPopoverRef}>
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-expanded={showFilters}
                onClick={() => setShowFilters((v) => !v)}
              >
                <SlidersHorizontal className="mr-1.5 h-3.5 w-3.5" />
                Filters
                {activeFilterCount > 0 && (
                  <span className="ml-1.5 rounded-full bg-primary px-1.5 py-0.5 text-[10px] font-semibold text-primary-foreground">
                    {activeFilterCount}
                  </span>
                )}
              </Button>

              {showFilters && (
                <div className="absolute left-0 sm:left-auto sm:right-0 z-20 mt-1.5 w-72 space-y-3 rounded-lg border bg-popover p-4 shadow-md">
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                      Market
                    </label>
                    <select
                      value={market}
                      onChange={(e) => setMarket(e.target.value)}
                      className="w-full rounded-md border bg-background px-3 py-1.5 text-xs"
                    >
                      <option value="">All Markets</option>
                      <option value="INDIA">India</option>
                      <option value="US">United States</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                      Asset Category
                    </label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full rounded-md border bg-background px-3 py-1.5 text-xs"
                    >
                      <option value="">All Categories</option>
                      <option value="STOCK">Stock</option>
                      <option value="MUTUAL_FUND">Mutual Fund</option>
                      <option value="ETF">ETF</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                      Asset
                    </label>
                    <select
                      value={selectedAssetId}
                      onChange={(e) => setSelectedAssetId(e.target.value)}
                      className="w-full rounded-md border bg-background px-3 py-1.5 text-xs"
                    >
                      <option value="">All Assets (Consolidated)</option>
                      {assets.map((a) => (
                        <option key={a.asset_id} value={a.asset_id}>
                          {a.symbol} — {a.asset_name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>

            {activeFilterCount > 0 && (
              <Button type="button" variant="ghost" size="sm" onClick={clearSecondaryFilters}>
                <X className="mr-1 h-3.5 w-3.5" />
                Clear Filters
              </Button>
            )}
          </div>
        </div>

        {period === "CUSTOM" && (
          <div className="flex flex-wrap items-center gap-2 border-t pt-3">
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              aria-label="Start date"
              className="rounded-md border bg-background px-3 py-1.5 text-xs"
            />
            <span className="text-xs text-muted-foreground">to</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              aria-label="End date"
              className="rounded-md border bg-background px-3 py-1.5 text-xs"
            />
          </div>
        )}
      </div>

      {/* Chart Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b pb-2" role="tablist">
        {(
          [
            { id: "performance", label: "Performance" },
            { id: "allocation", label: "Allocation" },
            { id: "asset_breakdown", label: "Asset Breakdown" },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === tab.id
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-accent hover:text-foreground"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === "performance" &&
        (perfChartData.length === 0 ? (
          <div className="rounded-xl border border-dashed bg-card p-12 text-center text-sm text-muted-foreground">
            No historical snapshots found for the selected range/filters. Click &ldquo;Capture Daily
            Snapshot&rdquo; or wait for the scheduled daily snapshot job.
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Portfolio Value vs Invested */}
            <div className="rounded-xl border bg-card p-5 shadow-xs">
              <h3 className="text-sm font-semibold">Portfolio Value vs Invested Capital</h3>
              <p className="mb-4 text-xs text-muted-foreground">Daily snapshot values (INR)</p>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={perfChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val) => formatCurrency(Number(val ?? 0), "INR")} />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey="marketValue"
                      name="Market Value"
                      stroke="#0f172a"
                      fill="#0f172a"
                      fillOpacity={0.12}
                    />
                    <Area
                      type="monotone"
                      dataKey="invested"
                      name="Invested Capital"
                      stroke="#10b981"
                      fill="#10b981"
                      fillOpacity={0.08}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Realized vs Unrealized P&L */}
            <div className="rounded-xl border bg-card p-5 shadow-xs">
              <h3 className="text-sm font-semibold">Realized vs Unrealized P&amp;L</h3>
              <p className="mb-4 text-xs text-muted-foreground">Historical P&amp;L trend (INR)</p>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={perfChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val) => formatCurrency(Number(val ?? 0), "INR")} />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="unrealizedPnl"
                      name="Unrealized P&L"
                      stroke="#3b82f6"
                      strokeWidth={2}
                    />
                    <Line
                      type="monotone"
                      dataKey="realizedPnl"
                      name="Realized P&L"
                      stroke="#10b981"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        ))}

      {activeTab === "allocation" &&
        (allocChartData.length === 0 ? (
          <div className="rounded-xl border border-dashed bg-card p-12 text-center text-sm text-muted-foreground">
            No allocation history found for the selected range/filters.
          </div>
        ) : (
          <div className="rounded-xl border bg-card p-5 shadow-xs">
            <h3 className="text-sm font-semibold">Market Allocation Over Time (India vs US)</h3>
            <p className="mb-4 text-xs text-muted-foreground">INR Market Value</p>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={allocChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(val) => formatCurrency(Number(val ?? 0), "INR")} />
                  <Legend />
                  <Bar dataKey="India" stackId="a" fill="#0f172a" />
                  <Bar dataKey="US" stackId="a" fill="#10b981" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        ))}

      {activeTab === "asset_breakdown" && (
        <div className="space-y-4 rounded-xl border bg-card p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold">
                {assetDetail
                  ? `${assetDetail.holding.symbol} — ${assetDetail.holding.asset_name}`
                  : "Asset Breakdown"}
              </h3>
              {assetDetail && (
                <p className="text-xs text-muted-foreground">
                  Asset XIRR:{" "}
                  <strong>
                    {assetDetail.xirr_percentage !== null
                      ? formatPercentage(assetDetail.xirr_percentage)
                      : `Unavailable (${assetDetail.xirr_reason})`}
                  </strong>
                </p>
              )}
            </div>
            <select
              value={selectedAssetId}
              onChange={(e) => setSelectedAssetId(e.target.value)}
              aria-label="Select asset for breakdown"
              className="rounded-md border bg-background px-3 py-1.5 text-xs"
            >
              <option value="">Select an asset...</option>
              {assets.map((a) => (
                <option key={a.asset_id} value={a.asset_id}>
                  {a.symbol} — {a.asset_name}
                </option>
              ))}
            </select>
          </div>
          {!assetDetail ? (
            <p className="text-xs text-muted-foreground">
              Select an asset above (or via Filters) to view asset-level XIRR and snapshot history.
            </p>
          ) : assetDetail.history.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No snapshot history recorded for this asset in the selected range.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-[11px] uppercase text-muted-foreground">
                  <tr>
                    <th className="px-2 py-2">Date</th>
                    <th className="px-2 py-2 text-right">Qty</th>
                    <th className="px-2 py-2 text-right">Cost Basis (INR)</th>
                    <th className="px-2 py-2 text-right">Market Value (INR)</th>
                    <th className="px-2 py-2 text-right">Unrealized P&amp;L (INR)</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {assetDetail.history.map((pt) => (
                    <tr key={pt.snapshot_date}>
                      <td className="px-2 py-2 font-mono">{pt.snapshot_date}</td>
                      <td className="px-2 py-2 text-right font-mono">
                        {formatQuantity(pt.quantity)}
                      </td>
                      <td className="px-2 py-2 text-right font-mono">
                        {formatCurrency(pt.cost_basis_inr, "INR")}
                      </td>
                      <td className="px-2 py-2 text-right font-mono">
                        {pt.market_value_inr !== null
                          ? formatCurrency(pt.market_value_inr, "INR")
                          : "Unavailable"}
                      </td>
                      <td className="px-2 py-2 text-right font-mono">
                        {pt.unrealized_pnl_inr !== null
                          ? formatPnL(pt.unrealized_pnl_inr, "INR")
                          : "Unavailable"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </motion.section>
  );
}
