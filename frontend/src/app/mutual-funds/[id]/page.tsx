"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { mutualFundService } from "@/services/mutualFundService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { MutualFundScheme, NAVEntry } from "@/types/mutualFund";
import type { Transaction } from "@/types/transaction";

export default function MutualFundDetailPage() {
  const params = useParams<{ id: string }>();
  const schemeId = params?.id;
  const { showToast } = useToast();

  const [scheme, setScheme] = useState<MutualFundScheme | null>(null);
  const [navs, setNavs] = useState<NAVEntry[]>([]);
  const [txs, setTxs] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // Lump-sum Purchase form
  const [buyDate, setBuyDate] = useState(new Date().toISOString().slice(0, 10));
  const [buyAmount, setBuyAmount] = useState("");
  const [buyNav, setBuyNav] = useState("");
  const [buyUnitsOverride, setBuyUnitsOverride] = useState("");
  const [buyCharges, setBuyCharges] = useState("0");
  const [buyNotes, setBuyNotes] = useState("");

  // Redemption form
  const [sellDate, setSellDate] = useState(new Date().toISOString().slice(0, 10));
  const [sellUnits, setSellUnits] = useState("");
  const [sellNav, setSellNav] = useState("");
  const [sellCharges, setSellCharges] = useState("0");
  const [sellNotes, setSellNotes] = useState("");

  // Manual NAV form
  const [navDate, setNavDate] = useState(new Date().toISOString().slice(0, 10));
  const [navVal, setNavVal] = useState("");

  const [busyAction, setBusyAction] = useState(false);

  const loadAll = useCallback(() => {
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (!schemeId) return;
    let active = true;
    Promise.all([
      mutualFundService.getById(schemeId),
      mutualFundService.getNavHistory(schemeId),
      mutualFundService.getTransactions(schemeId),
    ])
      .then(([s, n, t]) => {
        if (!active) return;
        setScheme(s);
        setNavs(n.results);
        setTxs(t.results);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load scheme.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [schemeId, refreshTick]);

  const computedBuyUnits =
    Number(buyAmount) > 0 && Number(buyNav) > 0
      ? (Number(buyAmount) / Number(buyNav)).toFixed(6)
      : "—";

  const handlePurchase = async (e: FormEvent) => {
    e.preventDefault();
    if (!scheme) return;
    setBusyAction(true);
    try {
      await mutualFundService.purchase(scheme.id, {
        investment_date: buyDate,
        investment_amount: buyAmount,
        nav: buyNav,
        units_allotted: buyUnitsOverride.trim() || null,
        charges: buyCharges || "0",
        notes: buyNotes,
      });
      showToast("Lump-sum purchase recorded.");
      setBuyAmount("");
      setBuyNav("");
      setBuyUnitsOverride("");
      setBuyNotes("");
      await loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Purchase failed.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleRedemption = async (e: FormEvent) => {
    e.preventDefault();
    if (!scheme) return;
    setBusyAction(true);
    try {
      await mutualFundService.redeem(scheme.id, {
        redemption_date: sellDate,
        units_redeemed: sellUnits,
        redemption_nav: sellNav,
        charges: sellCharges || "0",
        notes: sellNotes,
      });
      showToast("Redemption recorded.");
      setSellUnits("");
      setSellNav("");
      setSellNotes("");
      await loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Redemption failed.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleAddNav = async (e: FormEvent) => {
    e.preventDefault();
    if (!scheme) return;
    setBusyAction(true);
    try {
      await mutualFundService.addNav(scheme.id, {
        nav_date: navDate,
        nav: navVal,
        source: "MANUAL",
      });
      showToast("NAV recorded.");
      setNavVal("");
      await loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to save NAV.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading mutual fund scheme...</div>;
  }

  if (error || !scheme) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error ?? "Scheme not found."}
        </div>
        <Link href="/mutual-funds" className="text-sm text-primary hover:underline">
          Back to Mutual Funds
        </Link>
      </div>
    );
  }

  return (
    <section className="mx-auto max-w-6xl space-y-6">
      <header className="border-b pb-4">
        <Link
          href="/mutual-funds"
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Mutual Funds
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">{scheme.scheme_name}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Code: {scheme.scheme_code} · {scheme.fund_house} · {scheme.category} · {scheme.plan_type}{" "}
          ({scheme.option_type})
        </p>
      </header>

      {/* Holding Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Units Held</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {formatQuantity(scheme.holding.quantity)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Average Purchase NAV</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {formatCurrency(scheme.holding.weighted_average_cost, "INR")}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Invested Capital</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {formatCurrency(scheme.holding.remaining_cost_basis, "INR")}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Current Market Value</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {scheme.holding.current_market_value !== null
              ? formatCurrency(scheme.holding.current_market_value, "INR")
              : "Missing NAV"}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Realized / Unrealized P&amp;L</p>
          <p className="mt-1 font-mono text-sm font-semibold">
            R: {formatCurrency(scheme.holding.realized_pnl, "INR")}
          </p>
          <p className="font-mono text-sm font-semibold">
            U:{" "}
            {scheme.holding.unrealized_pnl !== null
              ? formatCurrency(scheme.holding.unrealized_pnl, "INR")
              : "Missing NAV"}
          </p>
        </div>
      </div>

      {/* Purchase & Redemption Forms */}
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={handlePurchase} className="space-y-3 rounded-lg border bg-card p-5 text-sm">
          <h2 className="text-base font-semibold">Lump-Sum Purchase (BUY)</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Investment Date</label>
              <input
                type="date"
                required
                value={buyDate}
                onChange={(e) => setBuyDate(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Amount (INR)</label>
              <input
                type="number"
                step="any"
                min="0.01"
                required
                value={buyAmount}
                onChange={(e) => setBuyAmount(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">NAV</label>
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={buyNav}
                onChange={(e) => setBuyNav(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">
                Units Override (Auto: {computedBuyUnits})
              </label>
              <input
                type="number"
                step="any"
                value={buyUnitsOverride}
                onChange={(e) => setBuyUnitsOverride(e.target.value)}
                placeholder="Optional"
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Charges</label>
              <input
                type="number"
                step="any"
                min="0"
                value={buyCharges}
                onChange={(e) => setBuyCharges(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Notes</label>
              <input
                type="text"
                value={buyNotes}
                onChange={(e) => setBuyNotes(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
          </div>
          <Button type="submit" size="sm" disabled={busyAction}>
            Record Purchase
          </Button>
        </form>

        <form onSubmit={handleRedemption} className="space-y-3 rounded-lg border bg-card p-5 text-sm">
          <h2 className="text-base font-semibold">Redemption (SELL)</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Redemption Date</label>
              <input
                type="date"
                required
                value={sellDate}
                onChange={(e) => setSellDate(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Units Redeemed</label>
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={sellUnits}
                onChange={(e) => setSellUnits(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Redemption NAV</label>
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={sellNav}
                onChange={(e) => setSellNav(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">Charges / Exit Load</label>
              <input
                type="number"
                step="any"
                min="0"
                value={sellCharges}
                onChange={(e) => setSellCharges(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs text-muted-foreground">Notes</label>
              <input
                type="text"
                value={sellNotes}
                onChange={(e) => setSellNotes(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-1.5"
              />
            </div>
          </div>
          <Button type="submit" variant="destructive" size="sm" disabled={busyAction}>
            Record Redemption
          </Button>
        </form>
      </div>

      {/* NAV History & Manual Entry */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3 rounded-lg border bg-card p-5 text-sm">
          <h2 className="text-base font-semibold">Manual NAV Entry &amp; History</h2>
          <form onSubmit={handleAddNav} className="flex flex-wrap items-end gap-2">
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">NAV Date</label>
              <input
                type="date"
                required
                value={navDate}
                onChange={(e) => setNavDate(e.target.value)}
                className="rounded-md border bg-background px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">NAV (INR)</label>
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={navVal}
                onChange={(e) => setNavVal(e.target.value)}
                className="w-32 rounded-md border bg-background px-2.5 py-1.5 text-xs"
              />
            </div>
            <Button type="submit" size="sm" disabled={busyAction}>
              Save NAV
            </Button>
          </form>

          {navs.length === 0 ? (
            <p className="text-xs text-muted-foreground">No NAV entries stored yet.</p>
          ) : (
            <div className="max-h-56 overflow-y-auto rounded border">
              <table className="w-full text-left text-xs">
                <thead className="border-b bg-muted/50">
                  <tr>
                    <th className="px-2.5 py-2">Date</th>
                    <th className="px-2.5 py-2 text-right">NAV</th>
                    <th className="px-2.5 py-2">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {navs.map((n) => (
                    <tr key={n.id}>
                      <td className="px-2.5 py-1.5 font-mono">{n.nav_date}</td>
                      <td className="px-2.5 py-1.5 text-right font-mono">
                        {formatCurrency(n.nav, "INR")}
                      </td>
                      <td className="px-2.5 py-1.5 text-muted-foreground">{n.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Scheme Transactions */}
        <div className="space-y-3 rounded-lg border bg-card p-5 text-sm">
          <h2 className="text-base font-semibold">Scheme Ledger Transactions</h2>
          {txs.length === 0 ? (
            <p className="text-xs text-muted-foreground">No transactions recorded yet.</p>
          ) : (
            <div className="max-h-64 overflow-y-auto rounded border">
              <table className="w-full text-left text-xs">
                <thead className="border-b bg-muted/50">
                  <tr>
                    <th className="px-2.5 py-2">Date</th>
                    <th className="px-2.5 py-2">Type</th>
                    <th className="px-2.5 py-2 text-right">Units</th>
                    <th className="px-2.5 py-2 text-right">NAV</th>
                    <th className="px-2.5 py-2 text-right">Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {txs.map((t) => (
                    <tr key={t.id}>
                      <td className="px-2.5 py-1.5 font-mono">
                        <Link href={`/transactions/${t.id}`} className="text-primary hover:underline">
                          {t.transaction_date}
                        </Link>
                      </td>
                      <td className="px-2.5 py-1.5 font-semibold">{t.transaction_type}</td>
                      <td className="px-2.5 py-1.5 text-right font-mono">
                        {formatQuantity(t.quantity)}
                      </td>
                      <td className="px-2.5 py-1.5 text-right font-mono">
                        {formatCurrency(t.unit_price, "INR")}
                      </td>
                      <td className="px-2.5 py-1.5 text-right font-mono">
                        {formatCurrency(t.net_value, "INR")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
