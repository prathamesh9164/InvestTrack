"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpDown,
  ArrowUpRight,
  CalendarClock,
  Landmark,
  Plus,
  Search,
  Upload,
} from "lucide-react";
import { AllocationDonut } from "@/components/dashboard/AllocationDonut";
import {
  PerformanceChart,
  type HistoricalSnapshotPoint,
} from "@/components/dashboard/PerformanceChart";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/Skeleton";
import { usePreferences } from "@/contexts/PreferencesContext";
import { ApiError } from "@/services/apiClient";
import { analyticsService } from "@/services/analyticsService";
import { portfolioService } from "@/services/portfolioService";
import { sipService } from "@/services/sipService";
import { transactionService } from "@/services/transactionService";
import {
  formatCurrency,
  formatPercentage,
  formatPnL,
  formatQuantity,
} from "@/lib/formatters";
import type {
  PortfolioAllocationResponse,
  PortfolioHolding,
  PortfolioSummary,
} from "@/types/portfolio";
import type { SIPPlan } from "@/types/mutualFund";
import type { Transaction } from "@/types/transaction";

function pnlTextClass(val: string | null): string {
  if (val === null) return "text-muted-foreground";
  const num = Number(val);
  if (num > 0) return "text-emerald-600";
  if (num < 0) return "text-rose-600";
  return "text-foreground";
}

export function DashboardView() {
  const router = useRouter();
  const { prefs, refreshTick } = usePreferences();

  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [holdings, setHoldings] = useState<PortfolioHolding[]>([]);
  const [allocation, setAllocation] = useState<PortfolioAllocationResponse | null>(null);
  const [recentTxs, setRecentTxs] = useState<Transaction[]>([]);
  const [sips, setSips] = useState<SIPPlan[]>([]);
  const [perfSeries, setPerfSeries] = useState<HistoricalSnapshotPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [holdingSearch, setHoldingSearch] = useState("");
  const [holdingSortAsc, setHoldingSortAsc] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      portfolioService.getSummary(),
      portfolioService.getHoldings(),
      portfolioService.getAllocation(),
      transactionService.list({ page: 1 }),
      sipService.list(),
      analyticsService.getPerformance({ period: "ALL" }).catch(() => ({ series: [], count: 0 })),
    ])
      .then(([sumRes, holdRes, allocRes, txRes, sipRes, perfRes]) => {
        if (!active) return;
        setSummary(sumRes);
        setHoldings(holdRes.results);
        setAllocation(allocRes);
        setRecentTxs(txRes.results.slice(0, 5));
        setSips(sipRes.results);
        setPerfSeries(
          perfRes.series
            .filter((p) => p.market_value_inr !== null)
            .map((p) => ({
              date: p.snapshot_date,
              market_value_inr: Number(p.market_value_inr),
              invested_capital_inr: Number(p.cost_basis_inr),
            }))
        );
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to connect to InvestTrack backend."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshTick]);

  const filteredHoldings = useMemo(() => {
    const q = holdingSearch.trim().toLowerCase();
    const list = q
      ? holdings.filter(
          (h) =>
            h.symbol.toLowerCase().includes(q) ||
            h.asset_name.toLowerCase().includes(q)
        )
      : holdings;
    return [...list].sort((a, b) =>
      holdingSortAsc
        ? a.symbol.localeCompare(b.symbol)
        : b.symbol.localeCompare(a.symbol)
    );
  }, [holdings, holdingSearch, holdingSortAsc]);

  const sipMetrics = useMemo(() => {
    let activeCount = 0;
    let monthlyCommitment = 0;
    let totalInvested = 0;
    let upcoming = 0;
    let executed = 0;
    let nextDate: string | null = null;

    for (const s of sips) {
      if (s.status === "ACTIVE") {
        activeCount += 1;
        monthlyCommitment += Number(s.monthly_amount) || 0;
        if (s.next_installment_date && (!nextDate || s.next_installment_date < nextDate)) {
          nextDate = s.next_installment_date;
        }
      }
      totalInvested += Number(s.total_invested_amount) || 0;
      upcoming += s.scheduled_count;
      executed += s.executed_count;
    }

    return { activeCount, monthlyCommitment, totalInvested, upcoming, executed, nextDate };
  }, [sips]);

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-72 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
        <p className="font-semibold">Backend Connection Error</p>
        <p className="mt-1">{error}</p>
        <p className="mt-2 text-xs text-red-700">
          Ensure the Django API server and PostgreSQL database are running, then click Refresh.
        </p>
      </div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      {/* Incomplete Valuation Alert */}
      {summary &&
        (summary.valuation_completeness === "PARTIAL" ||
          summary.valuation_completeness === "UNAVAILABLE") && (
          <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <span className="font-semibold">Incomplete Valuation:</span>{" "}
              {summary.missing_price_count > 0 &&
                `${summary.missing_price_count} asset(s) missing market price. `}
              {summary.missing_fx_count > 0 &&
                `${summary.missing_fx_count} USD asset(s) missing USD/INR rate. `}
              Market Value and Unrealized P&amp;L reflect only assets with available prices.
            </div>
          </div>
        )}

      {/* A. Portfolio Summary Cards */}
      {summary && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Invested Capital</p>
            <p className="mt-1.5 font-mono text-lg font-semibold">
              {formatCurrency(summary.total_invested_capital_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Market Value</p>
            <p className="mt-1.5 font-mono text-lg font-semibold">
              {summary.current_market_value_inr !== null
                ? formatCurrency(summary.current_market_value_inr, "INR", prefs.numberFormat)
                : "Unavailable"}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Realized P&amp;L</p>
            <p className={`mt-1.5 font-mono text-lg font-semibold ${pnlTextClass(summary.realized_pnl_inr)}`}>
              {formatPnL(summary.realized_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Unrealized P&amp;L</p>
            <p className={`mt-1.5 font-mono text-lg font-semibold ${pnlTextClass(summary.unrealized_pnl_inr)}`}>
              {formatPnL(summary.unrealized_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Total P&amp;L</p>
            <p className={`mt-1.5 font-mono text-lg font-semibold ${pnlTextClass(summary.total_pnl_inr)}`}>
              {formatPnL(summary.total_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Overall Return</p>
            <p
              className={`mt-1.5 font-mono text-lg font-semibold ${pnlTextClass(summary.overall_return_percentage)}`}
            >
              {formatPercentage(summary.overall_return_percentage)}
            </p>
          </div>
        </section>
      )}

      {/* G. Quick Actions */}
      <section className="flex flex-wrap items-center gap-2 rounded-xl border bg-card p-4 shadow-xs">
        <span className="mr-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Quick Actions
        </span>
        <Link href="/transactions/add">
          <Button size="sm" variant="outline">
            <ArrowDownRight className="mr-1.5 h-3.5 w-3.5 text-emerald-600" />
            Add BUY
          </Button>
        </Link>
        <Link href="/transactions/add">
          <Button size="sm" variant="outline">
            <ArrowUpRight className="mr-1.5 h-3.5 w-3.5 text-rose-600" />
            Add SELL
          </Button>
        </Link>
        <Link href="/mutual-funds">
          <Button size="sm" variant="outline">
            <Landmark className="mr-1.5 h-3.5 w-3.5" />
            Mutual Fund Investment
          </Button>
        </Link>
        <Link href="/sip-manager/add">
          <Button size="sm" variant="outline">
            <CalendarClock className="mr-1.5 h-3.5 w-3.5" />
            Create SIP
          </Button>
        </Link>
        <Link href="/transactions/import">
          <Button size="sm" variant="outline">
            <Upload className="mr-1.5 h-3.5 w-3.5" />
            Import CSV / XLSX
          </Button>
        </Link>
      </section>

      {/* B & C. Charts */}
      <section className="grid gap-6 lg:grid-cols-2">
        <PerformanceChart data={perfSeries} />
        <AllocationDonut allocation={allocation} />
      </section>

      {/* D. Holdings Overview */}
      <section className="rounded-xl border bg-card p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-sm font-semibold">Holdings Overview</h3>
            <p className="text-xs text-muted-foreground">
              {holdings.length} active position(s)
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-muted-foreground" />
              <input
                type="text"
                value={holdingSearch}
                onChange={(e) => setHoldingSearch(e.target.value)}
                placeholder="Filter holdings..."
                className="rounded-md border bg-background py-1 pr-2.5 pl-8 text-xs"
              />
            </div>
            <Link href="/portfolio">
              <Button variant="outline" size="sm">
                View All
              </Button>
            </Link>
          </div>
        </div>

        {filteredHoldings.length === 0 ? (
          <div className="rounded-lg border border-dashed p-8 text-center text-xs text-muted-foreground">
            No active holdings found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b text-[11px] uppercase text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">
                    <button
                      type="button"
                      onClick={() => setHoldingSortAsc((s) => !s)}
                      className="inline-flex items-center gap-1 hover:text-foreground"
                    >
                      Asset <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Market</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2 text-right">Avg Cost</th>
                  <th className="px-3 py-2 text-right">Current Price</th>
                  <th className="px-3 py-2 text-right">Market Value</th>
                  <th className="px-3 py-2 text-right">Total P&amp;L</th>
                  <th className="py-2 pl-3 text-right">Return</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {filteredHoldings.slice(0, 8).map((h) => (
                  <tr
                    key={h.asset_id}
                    onClick={() => router.push(`/portfolio/${h.asset_id}`)}
                    className="cursor-pointer transition-colors hover:bg-muted/40"
                  >
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-primary">{h.symbol}</div>
                      <div className="max-w-[160px] truncate text-[11px] text-muted-foreground">
                        {h.asset_name}
                      </div>
                    </td>
                    <td className="px-3 py-2.5">{h.asset_category.replace("_", " ")}</td>
                    <td className="px-3 py-2.5">{h.market}</td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {formatQuantity(h.quantity)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {formatCurrency(h.weighted_average_cost, h.currency)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {h.latest_market_price !== null ? (
                        <div>
                          <div>{formatCurrency(h.latest_market_price, h.currency)}</div>
                          {h.is_stale_price && (
                            <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800">
                              Stale ({h.market_price_date})
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">
                          Unavailable
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {h.current_market_value !== null
                        ? formatCurrency(h.current_market_value, h.currency)
                        : "Unavailable"}
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right font-mono font-semibold ${pnlTextClass(h.total_pnl)}`}
                    >
                      {formatPnL(h.total_pnl, h.currency)}
                    </td>
                    <td
                      className={`py-2.5 pl-3 text-right font-mono font-semibold ${pnlTextClass(h.return_percentage)}`}
                    >
                      {formatPercentage(h.return_percentage)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* E & F. Recent Transactions + SIP Overview */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border bg-card p-5 shadow-xs lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Recent Transactions</h3>
            <Link href="/transactions" className="text-xs text-primary hover:underline">
              View All
            </Link>
          </div>
          {recentTxs.length === 0 ? (
            <div className="rounded-lg border border-dashed p-6 text-center text-xs text-muted-foreground">
              No transactions recorded yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-[11px] uppercase text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-2">Asset</th>
                    <th className="px-2 py-2">Type</th>
                    <th className="px-2 py-2">Date</th>
                    <th className="px-2 py-2 text-right">Qty</th>
                    <th className="px-2 py-2 text-right">Price</th>
                    <th className="py-2 pl-2 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {recentTxs.map((tx) => (
                    <tr key={tx.id} className="hover:bg-muted/30">
                      <td className="py-2 pr-2 font-medium">
                        <Link href={`/transactions/${tx.id}`} className="hover:underline">
                          {tx.asset_detail.symbol}
                        </Link>
                      </td>
                      <td className="px-2 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            tx.transaction_type === "BUY"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {tx.transaction_type}
                        </span>
                      </td>
                      <td className="px-2 py-2 font-mono">{tx.transaction_date}</td>
                      <td className="px-2 py-2 text-right font-mono">
                        {formatQuantity(tx.quantity)}
                      </td>
                      <td className="px-2 py-2 text-right font-mono">
                        {formatCurrency(tx.unit_price, tx.currency)}
                      </td>
                      <td className="py-2 pl-2 text-right font-mono font-semibold">
                        {formatCurrency(tx.net_value, tx.currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-xl border bg-card p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">SIP Overview</h3>
            <Link href="/sip-manager" className="text-xs text-primary hover:underline">
              Manage
            </Link>
          </div>
          <div className="space-y-3 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Active SIPs</span>
              <span className="font-semibold">{sipMetrics.activeCount}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Monthly Commitment</span>
              <span className="font-mono font-semibold">
                {formatCurrency(sipMetrics.monthlyCommitment, "INR", prefs.numberFormat)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Invested via SIPs</span>
              <span className="font-mono font-semibold">
                {formatCurrency(sipMetrics.totalInvested, "INR", prefs.numberFormat)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Executed / Upcoming</span>
              <span className="font-mono font-semibold">
                {sipMetrics.executed} / {sipMetrics.upcoming}
              </span>
            </div>
            <div className="flex justify-between border-t pt-2.5 text-xs">
              <span className="text-muted-foreground">Next Installment</span>
              <span className="font-mono">{sipMetrics.nextDate ?? "—"}</span>
            </div>
          </div>
          <Link href="/sip-manager/add" className="block pt-1">
            <Button size="sm" variant="outline" className="w-full">
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              New SIP Plan
            </Button>
          </Link>
        </div>
      </section>
    </motion.div>
  );
}
