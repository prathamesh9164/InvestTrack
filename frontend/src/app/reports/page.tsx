"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Download, FileSpreadsheet, FileText, SlidersHorizontal, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import { usePreferences } from "@/contexts/PreferencesContext";
import { ApiError } from "@/services/apiClient";
import { assetService } from "@/services/assetService";
import { reportService } from "@/services/reportService";
import type { GenericReportResponse, ReportType } from "@/types/report";
import type { Asset } from "@/types/transaction";

const REPORT_OPTIONS: { value: ReportType; label: string }[] = [
  { value: "portfolio_summary", label: "Portfolio Summary" },
  { value: "holdings", label: "Current Holdings" },
  { value: "transactions", label: "Transaction History" },
  { value: "realized_pnl", label: "Realized P&L" },
  { value: "mutual_funds", label: "Mutual Funds" },
  { value: "sips", label: "SIP Summary" },
  { value: "performance", label: "Historical Performance" },
];

const PERIODS = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "ALL", "CUSTOM"];

export default function ReportsPage() {
  const { refreshTick } = usePreferences();
  const { showToast } = useToast();

  const [reportType, setReportType] = useState<ReportType>("portfolio_summary");
  const [period, setPeriod] = useState("ALL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [market, setMarket] = useState("");
  const [category, setCategory] = useState("");
  const [assetId, setAssetId] = useState("");

  const [assets, setAssets] = useState<Asset[]>([]);
  const [reportData, setReportData] = useState<GenericReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showFilters, setShowFilters] = useState(false);

  const secondaryFilterCount =
    (market ? 1 : 0) + (category ? 1 : 0) + (assetId ? 1 : 0);

  const clearSecondaryFilters = () => {
    setMarket("");
    setCategory("");
    setAssetId("");
  };

  useEffect(() => {
    assetService
      .search({ q: "" })
      .then((res) => setAssets(res.results))
      .catch(() => setAssets([]));
  }, []);

  useEffect(() => {
    let active = true;
    const filters = {
      period: period === "CUSTOM" ? undefined : period,
      start_date: period === "CUSTOM" ? startDate || undefined : undefined,
      end_date: period === "CUSTOM" ? endDate || undefined : undefined,
      market: market || undefined,
      asset_category: category || undefined,
      asset_id: assetId || undefined,
    };

    reportService
      .fetchPreview(reportType, filters)
      .then((res) => {
        if (!active) return;
        setReportData(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load report preview.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [reportType, period, startDate, endDate, market, category, assetId, refreshTick]);

  const currentFilters = {
    period: period === "CUSTOM" ? undefined : period,
    start_date: period === "CUSTOM" ? startDate || undefined : undefined,
    end_date: period === "CUSTOM" ? endDate || undefined : undefined,
    market: market || undefined,
    asset_category: category || undefined,
    asset_id: assetId || undefined,
  };

  const handleExport = async (format: "pdf" | "excel" | "csv") => {
    setExporting(format);
    try {
      if (format === "pdf") await reportService.exportPdf(reportType, currentFilters);
      if (format === "excel") await reportService.exportExcel(reportType, currentFilters);
      if (format === "csv") await reportService.exportCsv(reportType, currentFilters);
      showToast(`Exported ${format.toUpperCase()} report.`);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : `Failed to export ${format.toUpperCase()}.`,
        "error"
      );
    } finally {
      setExporting(null);
    }
  };

  const rows = reportData?.rows ?? [];
  const columns =
    rows.length > 0
      ? Object.keys(rows[0]).filter((k) => typeof rows[0][k] !== "object" || rows[0][k] === null)
      : [];

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Reports &amp; Exports</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Preview live investment reports and export to PDF, Excel (XLSX), or CSV.
          </p>
        </div>
      </header>

      {/* Consolidated Toolbar */}
      <div className="space-y-3 rounded-xl border bg-card p-4 shadow-xs">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value as ReportType)}
              aria-label="Report type"
              className="rounded-md border bg-background px-3 py-1.5 text-xs font-medium"
            >
              {REPORT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              aria-label="Reporting period"
              className="rounded-md border bg-background px-3 py-1.5 text-xs"
            >
              {PERIODS.map((p) => (
                <option key={p} value={p}>
                  Period: {p}
                </option>
              ))}
            </select>

            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-expanded={showFilters}
              onClick={() => setShowFilters((v) => !v)}
            >
              <SlidersHorizontal className="mr-1.5 h-3.5 w-3.5" />
              Filters
              {secondaryFilterCount > 0 && (
                <span className="ml-1.5 rounded-full bg-primary px-1.5 py-0.5 text-[10px] font-semibold text-primary-foreground">
                  {secondaryFilterCount}
                </span>
              )}
            </Button>

            {secondaryFilterCount > 0 && (
              <Button type="button" variant="ghost" size="sm" onClick={clearSecondaryFilters}>
                <X className="mr-1 h-3.5 w-3.5" />
                Clear Filters
              </Button>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={exporting !== null}
              onClick={() => handleExport("pdf")}
            >
              <FileText className="mr-1.5 h-4 w-4" />
              {exporting === "pdf" ? "Exporting..." : "Export PDF"}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={exporting !== null}
              onClick={() => handleExport("excel")}
            >
              <FileSpreadsheet className="mr-1.5 h-4 w-4" />
              {exporting === "excel" ? "Exporting..." : "Export Excel"}
            </Button>
            <Button
              size="sm"
              disabled={exporting !== null}
              onClick={() => handleExport("csv")}
            >
              <Download className="mr-1.5 h-4 w-4" />
              {exporting === "csv" ? "Exporting..." : "Export CSV"}
            </Button>
          </div>
        </div>

        {(period === "CUSTOM" || showFilters) && (
          <div className="grid gap-3 border-t pt-3 sm:grid-cols-2 lg:grid-cols-5">
            {period === "CUSTOM" && (
              <>
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  aria-label="Start date"
                  className="rounded-md border bg-background px-3 py-1.5 text-xs"
                />
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  aria-label="End date"
                  className="rounded-md border bg-background px-3 py-1.5 text-xs"
                />
              </>
            )}

            {showFilters && (
              <>
                <select
                  value={market}
                  onChange={(e) => setMarket(e.target.value)}
                  aria-label="Market filter"
                  className="rounded-md border bg-background px-3 py-1.5 text-xs"
                >
                  <option value="">All Markets</option>
                  <option value="INDIA">India</option>
                  <option value="US">United States</option>
                </select>

                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  aria-label="Category filter"
                  className="rounded-md border bg-background px-3 py-1.5 text-xs"
                >
                  <option value="">All Categories</option>
                  <option value="STOCK">Stock</option>
                  <option value="MUTUAL_FUND">Mutual Fund</option>
                  <option value="ETF">ETF</option>
                </select>

                <select
                  value={assetId}
                  onChange={(e) => setAssetId(e.target.value)}
                  aria-label="Asset filter"
                  className="rounded-md border bg-background px-3 py-1.5 text-xs"
                >
                  <option value="">All Assets</option>
                  {assets.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.symbol} — {a.name}
                    </option>
                  ))}
                </select>
              </>
            )}
          </div>
        )}
      </div>

      {/* Preview */}
      {loading ? (
        <Skeleton className="h-64 rounded-xl" />
      ) : error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error}
        </div>
      ) : reportType === "portfolio_summary" && reportData?.summary ? (
        <div className="grid gap-4 rounded-xl border bg-card p-6 sm:grid-cols-2 lg:grid-cols-4 text-sm shadow-xs">
          {Object.entries(reportData.summary)
            .filter(([, v]) => typeof v !== "object" || v === null)
            .map(([k, v]) => (
              <div key={k} className="rounded-md border p-3">
                <p className="text-[11px] uppercase text-muted-foreground">
                  {k.replace(/_/g, " ")}
                </p>
                <p className="mt-1 font-mono font-semibold">
                  {v !== null ? String(v) : "Unavailable"}
                </p>
              </div>
            ))}
        </div>
      ) : rows.length === 0 ? (
        <div className="rounded-xl border border-dashed bg-card p-12 text-center text-sm text-muted-foreground">
          No records match the selected report filters.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b bg-muted/50 uppercase text-muted-foreground">
              <tr>
                {columns.map((col) => (
                  <th key={col} className="whitespace-nowrap px-3 py-2.5">
                    {col.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-muted/30">
                  {columns.map((col) => (
                    <td key={col} className="whitespace-nowrap px-3 py-2 font-mono">
                      {row[col] !== null && row[col] !== undefined
                        ? String(row[col])
                        : "Unavailable"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </motion.section>
  );
}
