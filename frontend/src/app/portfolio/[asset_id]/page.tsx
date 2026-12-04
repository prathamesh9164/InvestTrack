"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { ApiError } from "@/services/apiClient";
import { portfolioService } from "@/services/portfolioService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { HoldingDetailResponse } from "@/types/portfolio";

function pnlColor(value: string | null): string {
  if (value === null) return "text-muted-foreground";
  const num = Number(value);
  if (num > 0) return "text-emerald-600";
  if (num < 0) return "text-rose-600";
  return "text-foreground";
}

export default function PortfolioAssetDetailPage() {
  const params = useParams<{ asset_id: string }>();
  const [detail, setDetail] = useState<HoldingDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.asset_id) return;
    portfolioService
      .getHoldingDetail(params.asset_id)
      .then((res) => {
        setDetail(res);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load asset holding.");
      })
      .finally(() => setLoading(false));
  }, [params?.asset_id]);

  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading holding details...</div>;
  }

  if (error || !detail) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error ?? "Asset holding not found."}
        </div>
        <Link href="/portfolio" className="text-sm text-primary hover:underline">
          Back to Portfolio
        </Link>
      </div>
    );
  }

  const { holding, breakdown, transactions } = detail;

  return (
    <section className="mx-auto max-w-6xl space-y-6">
      <header className="border-b pb-4">
        <Link
          href="/portfolio"
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Portfolio
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              {holding.symbol} — {holding.asset_name}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {holding.asset_category.replace("_", " ")} · {holding.market} ({holding.exchange}) ·{" "}
              {holding.currency}
            </p>
          </div>
          <span
            className={`rounded-full px-3 py-1 text-xs font-semibold ${
              holding.valuation_status === "AVAILABLE"
                ? "bg-emerald-100 text-emerald-800"
                : "bg-amber-100 text-amber-800"
            }`}
          >
            {holding.valuation_status.replace("_", " ")}
          </span>
        </div>
      </header>

      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Current Quantity</p>
          <p className="mt-1 text-lg font-semibold font-mono">
            {formatQuantity(holding.quantity)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Weighted Avg Cost</p>
          <p className="mt-1 text-lg font-semibold font-mono">
            {formatCurrency(holding.weighted_average_cost, holding.currency)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Remaining Invested Capital</p>
          <p className="mt-1 text-lg font-semibold font-mono">
            {formatCurrency(holding.remaining_cost_basis, holding.currency)}
          </p>
          {holding.currency === "USD" && (
            <p className="text-xs text-muted-foreground">
              Historical INR Basis: {formatCurrency(holding.remaining_cost_basis_inr, "INR")}
            </p>
          )}
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Current Market Value</p>
          <p className="mt-1 text-lg font-semibold font-mono">
            {holding.current_market_value !== null
              ? formatCurrency(holding.current_market_value, holding.currency)
              : "Unavailable"}
          </p>
          {holding.latest_market_price !== null && (
            <p className="text-xs text-muted-foreground">
              Price: {formatCurrency(holding.latest_market_price, holding.currency)} ({holding.market_price_date})
            </p>
          )}
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Realized P&amp;L</p>
          <p className={`mt-1 text-lg font-semibold font-mono ${pnlColor(holding.realized_pnl)}`}>
            {formatCurrency(holding.realized_pnl, holding.currency)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Unrealized P&amp;L</p>
          <p className={`mt-1 text-lg font-semibold font-mono ${pnlColor(holding.unrealized_pnl)}`}>
            {holding.unrealized_pnl !== null
              ? formatCurrency(holding.unrealized_pnl, holding.currency)
              : "Unavailable"}
          </p>
        </div>
      </div>

      {/* Buy / Sell Breakdown */}
      <div className="grid gap-4 rounded-lg border bg-card p-5 sm:grid-cols-4 text-sm">
        <div>
          <p className="text-xs text-muted-foreground">Total Buy Orders</p>
          <p className="mt-1 font-semibold">
            {breakdown.buy_count} ({formatQuantity(breakdown.total_bought_quantity)} units)
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Total Buy Cost</p>
          <p className="mt-1 font-mono font-semibold">
            {formatCurrency(breakdown.total_buy_cost, holding.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Total Sell Orders</p>
          <p className="mt-1 font-semibold">
            {breakdown.sell_count} ({formatQuantity(breakdown.total_sold_quantity)} units)
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Total Net Sale Proceeds</p>
          <p className="mt-1 font-mono font-semibold">
            {formatCurrency(breakdown.total_sell_proceeds, holding.currency)}
          </p>
        </div>
      </div>

      {/* Transaction History */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold">Transaction History</h2>
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-3 py-2.5">Date</th>
                <th className="px-3 py-2.5">Type</th>
                <th className="px-3 py-2.5 text-right">Quantity</th>
                <th className="px-3 py-2.5 text-right">Unit Price</th>
                <th className="px-3 py-2.5 text-right">Charges</th>
                <th className="px-3 py-2.5 text-right">Net Value</th>
                <th className="px-3 py-2.5">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {transactions.map((tx) => (
                <tr key={tx.id} className="hover:bg-muted/30">
                  <td className="px-3 py-2.5 font-mono text-xs">
                    <Link
                      href={`/transactions/${tx.id}`}
                      className="text-primary hover:underline"
                    >
                      {tx.transaction_date}
                    </Link>
                  </td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                        tx.transaction_type === "BUY"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-rose-100 text-rose-800"
                      }`}
                    >
                      {tx.transaction_type}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {formatQuantity(tx.quantity)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {formatCurrency(tx.unit_price, tx.currency)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {formatCurrency(tx.total_charges, tx.currency)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs font-semibold">
                    {formatCurrency(tx.net_value, tx.currency)}
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">{tx.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
