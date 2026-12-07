"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CalendarClock,
  Landmark,
  Plus,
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

  const topHoldings = useMemo(() => {
    return [...holdings]
      .sort((a, b) => {
        const valA = Number(a.inr_valuation.market_value_inr ?? a.inr_valuation.invested_capital_inr) || 0;
        const valB = Number(b.inr_valuation.market_value_inr ?? b.inr_valuation.invested_capital_inr) || 0;
        return valB - valA;
      })
      .slice(0, 5);
  }, [holdings]);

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
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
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

      {/* A. Portfolio Summary Cards (4 Primary KPIs) */}
      {summary && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Invested Amount</p>
            <p className="mt-1.5 font-mono text-lg font-semibold">
              {formatCurrency(summary.total_invested_capital_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Current Market Value</p>
            <p className="mt-1.5 font-mono text-lg font-semibold">
              {summary.current_market_value_inr !== null
                ? formatCurrency(summary.current_market_value_inr, "INR", prefs.numberFormat)
                : "Unavailable"}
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

      {/* B. Quick Actions */}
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
        <Link href="/transactions/add?transaction_type=SELL">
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

      {/* D, E & F. Top 5 Holdings, Recent 5 Transactions & SIP Overview */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border bg-card p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold">Top Holdings</h3>
              <p className="text-[11px] text-muted-foreground">
                Top {topHoldings.length} of {holdings.length} active
              </p>
            </div>
            <Link href="/portfolio" className="text-xs text-primary hover:underline">
              View All
            </Link>
          </div>
          {topHoldings.length === 0 ? (
            <div className="rounded-lg border border-dashed p-6 text-center text-xs text-muted-foreground">
              No active holdings found.
            </div>
          ) : (
            <div className="divide-y text-xs">
              {topHoldings.map((h) => (
                <div
                  key={h.asset_id}
                  onClick={() => router.push(`/portfolio/${h.asset_id}`)}
                  className="flex cursor-pointer items-center justify-between py-2.5 transition-colors hover:bg-muted/40"
                >
                  <div className="min-w-0 pr-2">
                    <div className="font-medium text-primary">{h.symbol}</div>
                    <div className="max-w-[140px] truncate text-[11px] text-muted-foreground">
                      {h.asset_name}
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="font-medium">
                      {h.current_market_value !== null
                        ? formatCurrency(h.current_market_value, h.currency)
                        : "Unavailable"}
                    </div>
                    <div className={`text-[11px] ${pnlTextClass(h.total_pnl)}`}>
                      {formatPnL(h.total_pnl, h.currency)} ({formatPercentage(h.return_percentage)})
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border bg-card p-5 shadow-xs space-y-4">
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
            <div className="divide-y text-xs">
              {recentTxs.map((tx) => (
                <div key={tx.id} className="flex items-center justify-between py-2.5">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <Link href={`/transactions/${tx.id}`} className="font-medium hover:underline">
                        {tx.asset_detail.symbol}
                      </Link>
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                          tx.transaction_type === "BUY"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {tx.transaction_type}
                      </span>
                    </div>
                    <div className="text-[11px] font-mono text-muted-foreground">
                      {tx.transaction_date}
                    </div>
                  </div>
                  <div className="text-right font-mono font-semibold">
                    {formatCurrency(tx.net_value, tx.currency)}
                  </div>
                </div>
              ))}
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
