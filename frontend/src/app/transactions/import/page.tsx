"use client";

import { useState, type ChangeEvent } from "react";
import Link from "next/link";
import { ArrowLeft, Download, FileSpreadsheet, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { transactionService } from "@/services/transactionService";
import type { ImportBatchResponse, ImportPreviewResponse } from "@/types/transaction";

export default function ImportTransactionsPage() {
  const { showToast } = useToast();

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [batchResult, setBatchResult] = useState<ImportBatchResponse | null>(null);
  const [uploading, setUploading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setSelectedFile(file);
    setPreview(null);
    setBatchResult(null);
    setError(null);
  };

  const handlePreview = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    try {
      const res = await transactionService.previewImport(selectedFile);
      setPreview(res);
      showToast("File parsed and validated. Review the preview before confirming.");
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to parse import file.";
      setError(msg);
      showToast(msg, "error");
    } finally {
      setUploading(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!preview) return;
    setConfirming(true);
    try {
      const batch = await transactionService.confirmImport(preview);
      setBatchResult(batch);
      setShowConfirmModal(false);
      showToast(`Imported ${batch.successful_rows} transaction(s).`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Import confirmation failed.";
      showToast(msg, "error");
    } finally {
      setConfirming(false);
    }
  };

  const downloadErrorReportCsv = () => {
    if (!batchResult || batchResult.error_report.length === 0) return;
    const header = "row_number,status,asset_symbol,transaction_date,reasons\n";
    const lines = batchResult.error_report
      .map((item) => {
        const reasons = item.reasons.join("; ").replace(/"/g, '""');
        return `${item.row_number},${item.status},"${item.asset_symbol ?? ""}","${item.transaction_date ?? ""}","${reasons}"`;
      })
      .join("\n");
    const blob = new Blob([header + lines], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `import_errors_${batchResult.id}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/transactions"
            className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Transactions
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight">
            Import Transactions (CSV / Excel)
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload CSV or XLSX files, preview validation &amp; duplicates, and confirm import.
          </p>
        </div>

        <a href={transactionService.getTemplateUrl()} download>
          <Button variant="outline">
            <Download className="mr-2 h-4 w-4" />
            Download CSV Template
          </Button>
        </a>
      </header>

      {/* Step 1: Upload */}
      <div className="rounded-lg border bg-card p-6 space-y-4">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <FileSpreadsheet className="h-6 w-6 text-muted-foreground" />
            <div>
              <p className="text-sm font-medium">Select CSV or XLSX File</p>
              <p className="text-xs text-muted-foreground">
                Follows standard InvestTrack headers. Nothing is saved until you confirm.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="file"
              accept=".csv,.xlsx,.xls"
              onChange={handleFileChange}
              className="text-sm"
            />
            <Button
              onClick={handlePreview}
              disabled={!selectedFile || uploading}
            >
              <Upload className="mr-2 h-4 w-4" />
              {uploading ? "Validating..." : "Preview Import"}
            </Button>
          </div>
        </div>

        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        )}
      </div>

      {/* Step 2: Preview */}
      {preview && !batchResult && (
        <div className="space-y-4 rounded-lg border bg-card p-6">
          {preview.already_imported && (
            <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              Warning: An identical file hash was previously imported. Duplicate rows will be skipped automatically.
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">Total Rows</p>
              <p className="text-xl font-semibold">{preview.total_rows}</p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-emerald-700">Valid Rows</p>
              <p className="text-xl font-semibold text-emerald-700">
                {preview.valid_rows_count}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-rose-700">Invalid Rows</p>
              <p className="text-xl font-semibold text-rose-700">
                {preview.invalid_rows_count}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-amber-700">Duplicate Rows</p>
              <p className="text-xl font-semibold text-amber-700">
                {preview.duplicate_rows_count}
              </p>
            </div>
          </div>

          <div className="overflow-x-auto rounded-md border">
            <table className="w-full text-left text-xs">
              <thead className="border-b bg-muted/50 uppercase text-muted-foreground">
                <tr>
                  <th className="px-3 py-2">Row</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Asset</th>
                  <th className="px-3 py-2">Market</th>
                  <th className="px-3 py-2">Type</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2 text-right">Price</th>
                  <th className="px-3 py-2">Details / Errors</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {preview.rows.map((row) => (
                  <tr key={row.row_number}>
                    <td className="px-3 py-2 font-mono">{row.row_number}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          row.status === "VALID"
                            ? "bg-emerald-100 text-emerald-800"
                            : row.status === "DUPLICATE"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {row.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-medium">
                      {row.asset_symbol} ({row.asset_name})
                    </td>
                    <td className="px-3 py-2">{row.market}</td>
                    <td className="px-3 py-2">{row.transaction_type}</td>
                    <td className="px-3 py-2 font-mono">{row.transaction_date}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.quantity}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.unit_price}</td>
                    <td className="px-3 py-2 text-rose-700">
                      {row.errors.length > 0
                        ? row.errors.join(" ")
                        : row.is_duplicate
                          ? "Duplicate transaction (will be skipped)."
                          : row.asset_will_be_created
                            ? "New asset will be created."
                            : "Ready to import."}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => {
                setPreview(null);
                setSelectedFile(null);
              }}
            >
              Reset
            </Button>
            <Button
              disabled={preview.valid_rows_count === 0}
              onClick={() => setShowConfirmModal(true)}
            >
              Confirm Import ({preview.valid_rows_count} valid rows)
            </Button>
          </div>
        </div>
      )}

      {/* Step 3: Summary */}
      {batchResult && (
        <div className="space-y-4 rounded-lg border bg-card p-6">
          <h2 className="text-lg font-semibold">
            Import Summary — Status: {batchResult.status}
          </h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">Total Rows</p>
              <p className="text-xl font-semibold">{batchResult.total_rows}</p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-emerald-700">Successfully Imported</p>
              <p className="text-xl font-semibold text-emerald-700">
                {batchResult.successful_rows}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-rose-700">Invalid Rows</p>
              <p className="text-xl font-semibold text-rose-700">
                {batchResult.failed_rows}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-amber-700">Duplicate Rows Skipped</p>
              <p className="text-xl font-semibold text-amber-700">
                {batchResult.duplicate_rows}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap justify-between gap-2 pt-2">
            {batchResult.error_report.length > 0 ? (
              <Button variant="outline" onClick={downloadErrorReportCsv}>
                <Download className="mr-2 h-4 w-4" />
                Download Error Report CSV
              </Button>
            ) : (
              <div />
            )}
            <Link href="/transactions">
              <Button>View Transaction History</Button>
            </Link>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={showConfirmModal}
        title="Confirm Transaction Import"
        description={
          preview
            ? `Import ${preview.valid_rows_count} valid transaction(s) from "${preview.filename}"? ${preview.invalid_rows_count} invalid and ${preview.duplicate_rows_count} duplicate row(s) will be skipped.`
            : ""
        }
        confirmLabel="Import Transactions"
        isLoading={confirming}
        onConfirm={handleConfirmImport}
        onCancel={() => setShowConfirmModal(false)}
      />
    </section>
  );
}
