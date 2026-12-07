"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { AlertTriangle, ArrowUpDown, Plus, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/Skeleton";
import { usePreferences } from "@/contexts/PreferencesContext";
import { ApiError } from "@/services/apiClient";
import { portfolioService } from "@/services/portfolioService";
import {
  formatCurrency,
  formatPercentage,
  formatPnL,
  formatQuantity,
} from "@/lib/formatters";
import type { PortfolioHolding, PortfolioSummary } from "@/types/portfolio";

type SortKey = "symbol" | "market_value" | "total_pnl" | "return_pct";

function pnlColor(value: string | null): string {
  if (value === null) return "text-muted-foreground";
  const num = Number(value);
  if (num > 0) return "text-emerald-600";
  if (num < 0) return "text-rose-600";
  return "text-foreground";
}

export default function PortfolioPage() {
  const { prefs, refreshTick } = usePreferences();

  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [holdings, setHoldings] = useState<PortfolioHolding[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [marketFilter, setMarketFilter] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("symbol");
  const [sortAsc, setSortAsc] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  useEffect(() => {
    let active = true;
    Promise.all([portfolioService.getSummary(), portfolioService.getHoldings()])
      .then(([summaryRes, holdingsRes]) => {
        if (!active) return;
        setSummary(summaryRes);
        setHoldings(holdingsRes.results);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load portfolio.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshTick]);

  const filteredAndSorted = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = holdings.filter((h) => {
      if (categoryFilter && h.asset_category !== categoryFilter) return false;
      if (marketFilter && h.market !== marketFilter) return false;
      if (
        q &&
        !h.symbol.toLowerCase().includes(q) &&
        !h.asset_name.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });

    return [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortKey === "symbol") {
        cmp = a.symbol.localeCompare(b.symbol);
      } else if (sortKey === "market_value") {
        cmp =
          (Number(a.inr_valuation.market_value_inr) || -Infinity) -
          (Number(b.inr_valuation.market_value_inr) || -Infinity);
      } else if (sortKey === "total_pnl") {
        cmp =
          (Number(a.inr_valuation.total_pnl_inr) || -Infinity) -
          (Number(b.inr_valuation.total_pnl_inr) || -Infinity);
      } else {
        cmp =
          (Number(a.return_percentage) || -Infinity) -
          (Number(b.return_percentage) || -Infinity);
      }
      return sortAsc ? cmp : -cmp;
    });
  }, [holdings, search, categoryFilter, marketFilter, sortKey, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(filteredAndSorted.length / pageSize));
  const pagedHoldings = filteredAndSorted.slice(
    (page - 1) * pageSize,
    page * pageSize
  );

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc((v) => !v);
    } else {
      setSortKey(key);
      setSortAsc(key === "symbol");
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-72 rounded-xl" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="mx-auto max-w-7xl rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        {error}
      </div>
    );
  }

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Portfolio Holdings</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Weighted Average Cost (WAC) positions across Indian and US markets.
          </p>
        </div>
        <Link href="/transactions/add">
          <Button>
            <Plus className="mr-2 h-4 w-4" />
            Add Transaction
          </Button>
        </Link>
      </header>

      {summary &&
        (summary.valuation_completeness === "PARTIAL" ||
          summary.valuation_completeness === "UNAVAILABLE") && (
          <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <span className="font-medium">Incomplete Market Valuation:</span>{" "}
              {summary.missing_price_count > 0 &&
                `${summary.missing_price_count} held asset(s) lack a stored market price. `}
              {summary.missing_fx_count > 0 &&
                `${summary.missing_fx_count} USD asset(s) lack a stored USD/INR exchange rate. `}
              Unavailable valuations are excluded from Market Value and Unrealized P&amp;L.
            </div>
          </div>
        )}

      {/* Summary Cards */}
      {summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Invested Capital</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {formatCurrency(summary.total_invested_capital_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Current Market Value</p>
            <p className="mt-1 font-mono text-lg font-semibold">
              {summary.current_market_value_inr !== null
                ? formatCurrency(summary.current_market_value_inr, "INR", prefs.numberFormat)
                : "Unavailable"}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Realized P&amp;L</p>
            <p className={`mt-1 font-mono text-lg font-semibold ${pnlColor(summary.realized_pnl_inr)}`}>
              {formatPnL(summary.realized_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Unrealized P&amp;L</p>
            <p className={`mt-1 font-mono text-lg font-semibold ${pnlColor(summary.unrealized_pnl_inr)}`}>
              {formatPnL(summary.unrealized_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Total P&amp;L</p>
            <p className={`mt-1 font-mono text-lg font-semibold ${pnlColor(summary.total_pnl_inr)}`}>
              {formatPnL(summary.total_pnl_inr, "INR", prefs.numberFormat)}
            </p>
          </div>
          <div className="rounded-xl border bg-card p-4 shadow-xs">
            <p className="text-xs text-muted-foreground">Return %</p>
            <p
              className={`mt-1 font-mono text-lg font-semibold ${pnlColor(summary.overall_return_percentage)}`}
            >
              {formatPercentage(summary.overall_return_percentage)}
            </p>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search symbol or asset name..."
            className="w-full rounded-md border bg-background py-2 pr-3 pl-9 text-sm"
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border bg-background px-3 py-2 text-sm"
        >
          <option value="">All Categories</option>
          <option value="STOCK">Stock</option>
          <option value="MUTUAL_FUND">Mutual Fund</option>
          <option value="ETF">ETF</option>
        </select>
        <select
          value={marketFilter}
          onChange={(e) => {
            setMarketFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border bg-background px-3 py-2 text-sm"
        >
          <option value="">All Markets</option>
          <option value="INDIA">India</option>
          <option value="US">United States</option>
        </select>
      </div>

      {/* Holdings Table */}
      {pagedHoldings.length === 0 ? (
        <div className="rounded-xl border border-dashed bg-card p-12 text-center text-sm text-muted-foreground">
          No holdings match your current filters.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b bg-muted/50 uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-3 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort("symbol")}
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    Asset <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3">Category</th>
                <th className="px-3 py-3">Market</th>
                <th className="px-3 py-3">Exchange</th>
                <th className="px-3 py-3">Ccy</th>
                <th className="px-3 py-3 text-right">Qty</th>
                <th className="px-3 py-3 text-right">Avg Cost</th>
                <th className="px-3 py-3 text-right">Latest Price</th>
                <th className="px-3 py-3 text-right">Invested</th>
                <th className="px-3 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("market_value")}
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    Market Value <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3 text-right">Realized P&amp;L</th>
                <th className="px-3 py-3 text-right">Unrealized P&amp;L</th>
                <th className="px-3 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("total_pnl")}
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    Total P&amp;L <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("return_pct")}
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    Return <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {pagedHoldings.map((h) => (
                <tr key={h.asset_id} className="hover:bg-muted/30">
                  <td className={`px-3 ${prefs.compactTables ? "py-2" : "py-3"}`}>
                    <Link
                      href={`/portfolio/${h.asset_id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {h.symbol}
                    </Link>
                    <div className="max-w-[160px] truncate text-[11px] text-muted-foreground">
                      {h.asset_name}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3">{h.asset_category.replace("_", " ")}</td>
                  <td className="whitespace-nowrap px-3">{h.market}</td>
                  <td className="whitespace-nowrap px-3">{h.exchange || "—"}</td>
                  <td className="whitespace-nowrap px-3">{h.currency}</td>
                  <td className="whitespace-nowrap px-3 text-right font-mono">
                    {formatQuantity(h.quantity)}
                  </td>
                  <td className="whitespace-nowrap px-3 text-right font-mono">
                    {formatCurrency(h.weighted_average_cost, h.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 text-right font-mono">
                    {h.latest_market_price !== null ? (
                      <div>
                        <div>{formatCurrency(h.latest_market_price, h.currency)}</div>
                        <div className="flex items-center justify-end gap-1 text-[10px] text-muted-foreground">
                          <span>{h.market_price_date}</span>
                          {h.is_stale_price && (
                            <span className="rounded bg-amber-100 px-1 text-amber-800">
                              Stale
                            </span>
                          )}
                        </div>
                      </div>
                    ) : (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">
                        Missing
                      </span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 text-right font-mono">
                    {formatCurrency(h.remaining_cost_basis, h.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 text-right font-mono">
                    {h.current_market_value !== null
                      ? formatCurrency(h.current_market_value, h.currency)
                      : "Unavailable"}
                  </td>
                  <td className={`whitespace-nowrap px-3 text-right font-mono ${pnlColor(h.realized_pnl)}`}>
                    {formatPnL(h.realized_pnl, h.currency)}
                  </td>
                  <td className={`whitespace-nowrap px-3 text-right font-mono ${pnlColor(h.unrealized_pnl)}`}>
                    {formatPnL(h.unrealized_pnl, h.currency)}
                  </td>
                  <td
                    className={`whitespace-nowrap px-3 text-right font-mono font-semibold ${pnlColor(h.total_pnl)}`}
                  >
                    {formatPnL(h.total_pnl, h.currency)}
                  </td>
                  <td
                    className={`whitespace-nowrap px-3 text-right font-mono font-semibold ${pnlColor(h.return_percentage)}`}
                  >
                    {formatPercentage(h.return_percentage)}
                  </td>
                  <td className="whitespace-nowrap px-3 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Link
                        href={`/transactions/add?asset_id=${h.asset_id}`}
                        className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-100"
                      >
                        Buy
                      </Link>
                      <Link
                        href={`/transactions/add?asset_id=${h.asset_id}&transaction_type=SELL`}
                        className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
                      >
                        Sell
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </motion.section>
  );
}
