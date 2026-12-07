"use client";

import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { ChevronDown, Plus, Search, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { mutualFundService } from "@/services/mutualFundService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { MutualFundScheme, NAVImportPreviewResponse } from "@/types/mutualFund";

export default function MutualFundsPage() {
  const { showToast } = useToast();
  const [schemes, setSchemes] = useState<MutualFundScheme[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // NAV CSV Import modal
  const [showNavImport, setShowNavImport] = useState(false);
  const [navFile, setNavFile] = useState<File | null>(null);
  const [navPreview, setNavPreview] = useState<NAVImportPreviewResponse | null>(null);
  const [importingNav, setImportingNav] = useState(false);

  // Import dropdown menu
  const [showImportMenu, setShowImportMenu] = useState(false);
  const importMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!showImportMenu) return;
    const handleOutside = (e: MouseEvent) => {
      if (importMenuRef.current && !importMenuRef.current.contains(e.target as Node)) {
        setShowImportMenu(false);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowImportMenu(false);
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [showImportMenu]);

  const loadSchemes = () => {
    setLoading(true);
    mutualFundService
      .list({
        search: search.trim() || undefined,
        category: category || undefined,
      })
      .then((res) => {
        setSchemes(res.results);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load mutual funds.");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    const timer = setTimeout(loadSchemes, 150);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, category]);

  const summary = useMemo(() => {
    let invested = 0;
    let marketValue = 0;
    let realized = 0;
    let unrealized = 0;
    let hasAllNav = schemes.length > 0;
    let anyNav = false;

    for (const s of schemes) {
      invested += Number(s.holding.remaining_cost_basis) || 0;
      realized += Number(s.holding.realized_pnl) || 0;
      const qty = Number(s.holding.quantity) || 0;
      if (qty > 0) {
        if (s.holding.current_market_value !== null) {
          marketValue += Number(s.holding.current_market_value) || 0;
          unrealized += Number(s.holding.unrealized_pnl) || 0;
          anyNav = true;
        } else {
          hasAllNav = false;
        }
      }
    }

    return {
      count: schemes.length,
      invested,
      marketValue: anyNav || hasAllNav ? marketValue : null,
      realized,
      unrealized: anyNav || hasAllNav ? unrealized : null,
      incompleteNav: !hasAllNav,
    };
  }, [schemes]);

  const handleNavFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    setNavFile(e.target.files?.[0] ?? null);
    setNavPreview(null);
  };

  const handlePreviewNav = async () => {
    if (!navFile) return;
    setImportingNav(true);
    try {
      const preview = await mutualFundService.previewNavCsv(navFile);
      setNavPreview(preview);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to parse NAV CSV.", "error");
    } finally {
      setImportingNav(false);
    }
  };

  const handleConfirmNav = async () => {
    if (!navPreview) return;
    setImportingNav(true);
    try {
      const res = await mutualFundService.confirmNavCsv(navPreview.rows);
      showToast(`Imported ${res.imported_count} NAV record(s).`);
      setShowNavImport(false);
      setNavPreview(null);
      setNavFile(null);
      loadSchemes();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to import NAVs.", "error");
    } finally {
      setImportingNav(false);
    }
  };

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Mutual Funds</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage Indian mutual fund schemes, lump-sum investments, redemptions, and NAV history.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative" ref={importMenuRef}>
            <Button
              type="button"
              variant="outline"
              aria-haspopup="menu"
              aria-expanded={showImportMenu}
              onClick={() => setShowImportMenu((v) => !v)}
            >
              <Upload className="mr-2 h-4 w-4" />
              Import
              <ChevronDown className="ml-1.5 h-3.5 w-3.5" />
            </Button>
            {showImportMenu && (
              <div
                role="menu"
                className="absolute right-0 z-20 mt-1.5 w-52 rounded-md border bg-popover p-1 shadow-md"
              >
                <Link
                  href="/mutual-funds/statement-import"
                  role="menuitem"
                  onClick={() => setShowImportMenu(false)}
                  className="flex w-full items-center gap-2 rounded px-3 py-2 text-sm hover:bg-accent"
                >
                  <Upload className="h-3.5 w-3.5 text-muted-foreground" />
                  Import AMC Statement
                </Link>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setShowImportMenu(false);
                    setShowNavImport(true);
                  }}
                  className="flex w-full items-center gap-2 rounded px-3 py-2 text-left text-sm hover:bg-accent"
                >
                  <Upload className="h-3.5 w-3.5 text-muted-foreground" />
                  Import NAV CSV
                </button>
              </div>
            )}
          </div>
          <Link href="/mutual-funds/add">
            <Button>
              <Plus className="mr-2 h-4 w-4" />
              Add Scheme
            </Button>
          </Link>
        </div>
      </header>

      {/* Overview Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Mutual Fund Schemes</p>
          <p className="mt-1 text-lg font-semibold">{summary.count}</p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Total Invested Amount</p>
          <p className="mt-1 text-lg font-semibold">{formatCurrency(summary.invested, "INR")}</p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Current Market Value</p>
          <p className="mt-1 text-lg font-semibold">
            {summary.marketValue !== null
              ? formatCurrency(summary.marketValue, "INR")
              : "Missing NAV"}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Realized P&amp;L</p>
          <p
            className={`mt-1 text-lg font-semibold ${
              summary.realized >= 0 ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {formatCurrency(summary.realized, "INR")}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Unrealized P&amp;L</p>
          <p
            className={`mt-1 text-lg font-semibold ${
              summary.unrealized === null
                ? "text-muted-foreground"
                : summary.unrealized >= 0
                  ? "text-emerald-600"
                  : "text-rose-600"
            }`}
          >
            {summary.unrealized !== null
              ? formatCurrency(summary.unrealized, "INR")
              : "Missing NAV"}
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 rounded-lg border bg-card p-4 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search scheme name, code, fund house, or ISIN..."
            className="w-full rounded-md border bg-background py-2 pr-3 pl-9 text-sm"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-md border bg-background px-3 py-2 text-sm sm:w-52"
        >
          <option value="">All Categories</option>
          <option value="EQUITY">Equity</option>
          <option value="DEBT">Debt</option>
          <option value="HYBRID">Hybrid</option>
          <option value="INDEX">Index</option>
          <option value="ELSS">ELSS</option>
          <option value="LIQUID">Liquid</option>
          <option value="OTHER">Other</option>
        </select>
      </div>

      {/* Table */}
      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error}
        </div>
      ) : loading ? (
        <div className="rounded-lg border bg-card p-10 text-center text-sm text-muted-foreground">
          Loading mutual fund schemes...
        </div>
      ) : schemes.length === 0 ? (
        <div className="rounded-lg border border-dashed bg-card p-12 text-center">
          <p className="text-sm text-muted-foreground">
            No mutual fund schemes added yet.
          </p>
          <Link href="/mutual-funds/add" className="mt-4 inline-block">
            <Button size="sm">Add First Scheme</Button>
          </Link>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-3 py-3">Scheme</th>
                <th className="px-3 py-3">Category / Plan</th>
                <th className="px-3 py-3 text-right">Units Held</th>
                <th className="px-3 py-3 text-right">Avg NAV</th>
                <th className="px-3 py-3 text-right">Latest NAV</th>
                <th className="px-3 py-3 text-right">Invested</th>
                <th className="px-3 py-3 text-right">Market Value</th>
                <th className="px-3 py-3 text-right">Unrealized P&amp;L</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {schemes.map((s) => (
                <tr key={s.id} className="hover:bg-muted/30">
                  <td className="px-3 py-3">
                    <Link
                      href={`/mutual-funds/${s.id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {s.scheme_name}
                    </Link>
                    <div className="text-xs text-muted-foreground">
                      {s.scheme_code} · {s.fund_house}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs">
                    {s.category} · {s.plan_type} ({s.option_type})
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatQuantity(s.holding.quantity)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(s.holding.weighted_average_cost, "INR")}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {s.holding.latest_market_price !== null ? (
                      <div>
                        <div>{formatCurrency(s.holding.latest_market_price, "INR")}</div>
                        <div className="text-[10px] text-muted-foreground">
                          {s.holding.market_price_date}
                        </div>
                      </div>
                    ) : (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] text-amber-800">
                        Missing NAV
                      </span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(s.holding.remaining_cost_basis, "INR")}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {s.holding.current_market_value !== null
                      ? formatCurrency(s.holding.current_market_value, "INR")
                      : "Unavailable"}
                  </td>
                  <td
                    className={`whitespace-nowrap px-3 py-3 text-right font-mono text-xs font-semibold ${
                      s.holding.unrealized_pnl === null
                        ? "text-muted-foreground"
                        : Number(s.holding.unrealized_pnl) >= 0
                          ? "text-emerald-600"
                          : "text-rose-600"
                    }`}
                  >
                    {s.holding.unrealized_pnl !== null
                      ? formatCurrency(s.holding.unrealized_pnl, "INR")
                      : "Unavailable"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* NAV CSV Import Modal */}
      {showNavImport && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-2xl space-y-4 rounded-lg border bg-card p-6 shadow-xl">
            <h2 className="text-lg font-semibold">Import Mutual Fund NAVs (CSV)</h2>
            <p className="text-xs text-muted-foreground">
              Required CSV columns: <code>scheme_code, nav_date (YYYY-MM-DD), nav, source</code>
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input type="file" accept=".csv" onChange={handleNavFileChange} className="text-sm" />
              <Button size="sm" onClick={handlePreviewNav} disabled={!navFile || importingNav}>
                Preview NAVs
              </Button>
            </div>
            {navPreview && (
              <div className="space-y-2 text-xs">
                <p>
                  Total: <strong>{navPreview.total_rows}</strong> · Valid:{" "}
                  <strong className="text-emerald-700">{navPreview.valid_rows_count}</strong> ·
                  Invalid:{" "}
                  <strong className="text-rose-700">{navPreview.invalid_rows_count}</strong> ·
                  Duplicates:{" "}
                  <strong className="text-amber-700">{navPreview.duplicate_rows_count}</strong>
                </p>
                <div className="max-h-48 overflow-y-auto rounded border">
                  <table className="w-full text-left">
                    <thead className="border-b bg-muted/50">
                      <tr>
                        <th className="px-2 py-1.5">Row</th>
                        <th className="px-2 py-1.5">Status</th>
                        <th className="px-2 py-1.5">Code</th>
                        <th className="px-2 py-1.5">Date</th>
                        <th className="px-2 py-1.5">NAV</th>
                        <th className="px-2 py-1.5">Notes</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {navPreview.rows.map((r) => (
                        <tr key={r.row_number}>
                          <td className="px-2 py-1">{r.row_number}</td>
                          <td className="px-2 py-1 font-semibold">{r.status}</td>
                          <td className="px-2 py-1">{r.scheme_code}</td>
                          <td className="px-2 py-1">{r.nav_date}</td>
                          <td className="px-2 py-1">{r.nav}</td>
                          <td className="px-2 py-1 text-rose-700">{r.errors.join(" ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button
                variant="outline"
                onClick={() => {
                  setShowNavImport(false);
                  setNavPreview(null);
                }}
              >
                Close
              </Button>
              {navPreview && navPreview.valid_rows_count > 0 && (
                <Button onClick={handleConfirmNav} disabled={importingNav}>
                  Import {navPreview.valid_rows_count} NAVs
                </Button>
              )}
            </div>
          </div>
        </div>
      )}
    </motion.section>
  );
}
