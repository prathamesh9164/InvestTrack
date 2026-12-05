"use client";

import { useState, type ChangeEvent } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeft, CheckCircle2, FileSpreadsheet, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { mutualFundService } from "@/services/mutualFundService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { StatementConfirmItem, StatementPreviewResponse } from "@/types/mutualFund";

const FIELD_LABELS: Record<string, string> = {
  amc_name: "AMC Name",
  scheme_name: "Scheme Name",
  scheme_code: "Scheme Code",
  isin: "ISIN",
  folio_number: "Folio Number",
  transaction_date: "Transaction Date",
  transaction_type: "Transaction Type",
  investment_amount: "Investment Amount",
  units_allotted: "Units Allotted",
  nav: "NAV (Optional)",
  reference_number: "Reference No",
  bank_debit_amount: "Bank Debit (Optional)",
};

export default function StatementImportPage() {
  const { showToast } = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<StatementPreviewResponse | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [rowActions, setRowActions] = useState<Record<number, "IMPORT" | "SKIP">>({});
  const [loading, setLoading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [showConfirmDialog, setShowConfirmDialog] = useState(false);

  const runPreview = async (targetFile: File, customMapping?: Record<string, string>) => {
    setLoading(true);
    try {
      const res = await mutualFundService.previewStatement(targetFile, customMapping);
      setPreview(res);
      setMapping(res.suggested_mapping);
      const initialActions: Record<number, "IMPORT" | "SKIP"> = {};
      for (const r of res.rows) {
        initialActions[r.row_number] = r.recommended_action;
      }
      setRowActions(initialActions);
      showToast(`Parsed ${res.summary.total_rows} row(s) from ${res.filename}.`);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to parse statement.", "error");
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0] ?? null;
    setFile(selected);
    setPreview(null);
    if (selected) {
      void runPreview(selected);
    }
  };

  const handleReparse = () => {
    if (!file) return;
    void runPreview(file, mapping);
  };

  const importItems: StatementConfirmItem[] = preview
    ? preview.rows
        .filter((r) => rowActions[r.row_number] === "IMPORT" && r.match_status !== "INVALID")
        .map((r) => ({
          action: "IMPORT",
          scheme_id: r.scheme_id,
          transaction_date: r.transaction_date,
          transaction_type: r.transaction_type ?? "BUY",
          investment_amount: r.investment_amount,
          units_allotted: r.units_allotted,
          effective_nav: r.effective_nav,
          nav_source: r.nav_source,
          folio_number: r.folio_number,
          reference_number: r.reference_number,
          matched_installment_id: r.matched_installment_id,
        }))
    : [];

  const handleConfirmImport = async () => {
    if (!preview || importItems.length === 0) return;
    setConfirming(true);
    try {
      const res = await mutualFundService.confirmStatement({
        filename: preview.filename,
        file_type: preview.file_type,
        file_hash: preview.file_hash,
        items: importItems,
      });
      showToast(
        `Imported ${res.imported_count} transaction(s) (${res.matched_sip_executed_count} SIP reconciled, ${res.duplicate_skipped_count} duplicate(s) skipped).`
      );
      setShowConfirmDialog(false);
      setPreview(null);
      setFile(null);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Statement import failed.", "error");
    } finally {
      setConfirming(false);
    }
  };

  return (
    <section className="mx-auto max-w-7xl space-y-6">
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/mutual-funds"
            className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Mutual Funds
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight">Import AMC Statement</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload Excel (.xlsx), CSV, or text-based PDF statements. Missing historical NAVs are
            calculated as Investment Amount / Units Allotted without external API calls.
          </p>
        </div>
      </header>

      {/* File Upload */}
      <div className="rounded-xl border bg-card p-5 shadow-xs">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold">1. Upload Statement File</h2>
            <p className="text-xs text-muted-foreground">
              Supported formats: .xlsx, .csv, .pdf (CAMS / KFintech / AMC transaction statements)
            </p>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border bg-background px-4 py-2 text-sm font-medium hover:bg-muted">
            <Upload className="h-4 w-4" />
            <span>{file ? file.name : "Choose Statement File"}</span>
            <input
              type="file"
              accept=".xlsx,.csv,.pdf"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>
        </div>
        {loading && (
          <p className="mt-3 text-xs text-muted-foreground">
            Parsing statement, calculating historical NAVs, and matching SIP installments...
          </p>
        )}
      </div>

      {preview && (
        <>
          {/* Column Mapping */}
          <div className="space-y-3 rounded-xl border bg-card p-5 shadow-xs">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold">2. Column Mapping</h2>
                <p className="text-xs text-muted-foreground">
                  Adjust column mapping if your AMC statement uses custom headers, then re-parse.
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={handleReparse} disabled={loading}>
                <FileSpreadsheet className="mr-1.5 h-3.5 w-3.5" />
                Re-parse with Mapping
              </Button>
            </div>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {preview.canonical_fields.map((field) => (
                <div key={field}>
                  <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                    {FIELD_LABELS[field] ?? field}
                  </label>
                  <select
                    value={mapping[field] ?? ""}
                    onChange={(e) =>
                      setMapping((prev) => ({ ...prev, [field]: e.target.value }))
                    }
                    className="w-full rounded-md border bg-background px-2.5 py-1.5 text-xs"
                  >
                    <option value="">— Not Mapped —</option>
                    {preview.headers.map((h) => (
                      <option key={h} value={h}>
                        {h}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </div>

          {/* Summary Cards */}
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">Total Rows</p>
              <p className="mt-1 font-mono text-lg font-semibold">{preview.summary.total_rows}</p>
            </div>
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">Matched SIPs</p>
              <p className="mt-1 font-mono text-lg font-semibold text-emerald-600">
                {preview.summary.matched_sip_count}
              </p>
            </div>
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">New Transactions</p>
              <p className="mt-1 font-mono text-lg font-semibold text-blue-600">
                {preview.summary.unmatched_new_count}
              </p>
            </div>
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">Duplicates</p>
              <p className="mt-1 font-mono text-lg font-semibold text-amber-600">
                {preview.summary.duplicate_count}
              </p>
            </div>
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">Discrepancies</p>
              <p className="mt-1 font-mono text-lg font-semibold text-orange-600">
                {preview.summary.discrepancy_count}
              </p>
            </div>
            <div className="rounded-lg border bg-card p-3">
              <p className="text-xs text-muted-foreground">Missing SIPs</p>
              <p className="mt-1 font-mono text-lg font-semibold">
                {preview.summary.missing_historical_sip_count}
              </p>
            </div>
          </div>

          {/* Preview Table */}
          <div className="space-y-3 rounded-xl border bg-card p-5 shadow-xs">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold">3. Extraction &amp; Reconciliation Preview</h2>
                <p className="text-xs text-muted-foreground">
                  Review calculated NAVs, duplicate detections, and discrepancy warnings before
                  committing to the ledger.
                </p>
              </div>
              <Button
                disabled={importItems.length === 0 || confirming}
                onClick={() => setShowConfirmDialog(true)}
              >
                <CheckCircle2 className="mr-1.5 h-4 w-4" />
                Confirm Import ({importItems.length})
              </Button>
            </div>

            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-left text-xs">
                <thead className="border-b bg-muted/50 uppercase text-muted-foreground">
                  <tr>
                    <th className="px-2.5 py-2">#</th>
                    <th className="px-2.5 py-2">Action</th>
                    <th className="px-2.5 py-2">Date</th>
                    <th className="px-2.5 py-2">Scheme / Folio</th>
                    <th className="px-2.5 py-2">Type</th>
                    <th className="px-2.5 py-2 text-right">Amount</th>
                    <th className="px-2.5 py-2 text-right">Units</th>
                    <th className="px-2.5 py-2 text-right">Stmt NAV</th>
                    <th className="px-2.5 py-2 text-right">Calculated NAV</th>
                    <th className="px-2.5 py-2">NAV Source</th>
                    <th className="px-2.5 py-2">Status &amp; Warnings</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {preview.rows.map((row) => {
                    const action = rowActions[row.row_number] ?? "SKIP";
                    return (
                      <tr key={row.row_number} className="hover:bg-muted/30">
                        <td className="px-2.5 py-2 font-mono">{row.row_number}</td>
                        <td className="px-2.5 py-2">
                          <select
                            value={action}
                            disabled={row.match_status === "INVALID"}
                            onChange={(e) =>
                              setRowActions((prev) => ({
                                ...prev,
                                [row.row_number]: e.target.value as "IMPORT" | "SKIP",
                              }))
                            }
                            className="rounded border bg-background px-2 py-1 text-xs"
                          >
                            <option value="IMPORT">
                              {row.match_status === "MATCHED_SIP_INSTALLMENT"
                                ? "Reconcile SIP"
                                : "Import Tx"}
                            </option>
                            <option value="SKIP">Skip</option>
                          </select>
                        </td>
                        <td className="px-2.5 py-2 font-mono">{row.transaction_date ?? "—"}</td>
                        <td className="px-2.5 py-2">
                          <div className="font-medium">{row.scheme_name || "Unknown"}</div>
                          <div className="text-[10px] text-muted-foreground">
                            {row.scheme_code || row.isin || "No code"}
                            {row.folio_number ? ` · Folio ${row.folio_number}` : ""}
                          </div>
                        </td>
                        <td className="px-2.5 py-2">{row.transaction_type ?? "—"}</td>
                        <td className="px-2.5 py-2 text-right font-mono">
                          {row.investment_amount
                            ? formatCurrency(row.investment_amount, "INR")
                            : "—"}
                        </td>
                        <td className="px-2.5 py-2 text-right font-mono">
                          {row.units_allotted ? formatQuantity(row.units_allotted) : "—"}
                        </td>
                        <td className="px-2.5 py-2 text-right font-mono">
                          {row.statement_nav ?? "—"}
                        </td>
                        <td className="px-2.5 py-2 text-right font-mono font-semibold">
                          {row.calculated_nav ?? "—"}
                        </td>
                        <td className="px-2.5 py-2">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              row.nav_source === "CALCULATED_FROM_UNITS"
                                ? "bg-indigo-100 text-indigo-800"
                                : row.nav_source === "STATEMENT_NAV"
                                  ? "bg-emerald-100 text-emerald-800"
                                  : "bg-rose-100 text-rose-800"
                            }`}
                          >
                            {row.nav_source}
                          </span>
                        </td>
                        <td className="px-2.5 py-2 space-y-1">
                          <span
                            className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              row.match_status === "MATCHED_SIP_INSTALLMENT"
                                ? "bg-emerald-100 text-emerald-800"
                                : row.match_status === "UNMATCHED_NEW_TX"
                                  ? "bg-blue-100 text-blue-800"
                                  : row.match_status === "DUPLICATE"
                                    ? "bg-amber-100 text-amber-800"
                                    : "bg-rose-100 text-rose-800"
                            }`}
                          >
                            {row.match_status}
                          </span>
                          {row.duplicate_reason && (
                            <p className="text-[10px] text-amber-700">{row.duplicate_reason}</p>
                          )}
                          {row.discrepancy_warning && (
                            <p className="flex items-start gap-1 text-[10px] text-orange-700">
                              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                              <span>{row.discrepancy_warning}</span>
                            </p>
                          )}
                          {row.errors.length > 0 && (
                            <p className="text-[10px] text-rose-700">{row.errors.join(" ")}</p>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Missing Historical SIP Installments */}
          {preview.missing_historical_installments.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-4 text-xs">
              <h3 className="font-semibold text-amber-900">
                Missing Historical SIP Installments ({preview.missing_historical_installments.length})
              </h3>
              <p className="mt-0.5 text-amber-800">
                These historical scheduled SIP installments were not found in the uploaded statement
                and remain SCHEDULED (never auto-executed):
              </p>
              <ul className="mt-2 list-disc space-y-0.5 pl-4 text-amber-900">
                {preview.missing_historical_installments.map((m) => (
                  <li key={m.installment_id}>
                    {m.scheme_name} — Due {m.due_date} ({formatCurrency(m.expected_amount, "INR")})
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      <ConfirmDialog
        open={showConfirmDialog}
        title="Confirm AMC Statement Import"
        description={`Import ${importItems.length} confirmed transaction(s) into the portfolio ledger and reconcile matched SIP installments? Duplicates and skipped rows will not be imported.`}
        confirmLabel="Confirm Import"
        isLoading={confirming}
        onConfirm={handleConfirmImport}
        onCancel={() => setShowConfirmDialog(false)}
      />
    </section>
  );
}
