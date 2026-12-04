"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Pencil, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { transactionService } from "@/services/transactionService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { Transaction } from "@/types/transaction";

export default function TransactionDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { showToast } = useToast();

  const [tx, setTx] = useState<Transaction | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (!params?.id) return;
    transactionService
      .getById(params.id)
      .then((res) => {
        setTx(res);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Transaction not found.");
      })
      .finally(() => setLoading(false));
  }, [params?.id]);

  const handleDelete = async () => {
    if (!tx) return;
    setDeleting(true);
    try {
      await transactionService.remove(tx.id);
      showToast("Transaction deleted and audit log recorded.");
      router.push("/transactions");
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to delete transaction.";
      showToast(msg, "error");
    } finally {
      setDeleting(false);
      setShowDeleteConfirm(false);
    }
  };

  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading transaction...</div>;
  }

  if (error || !tx) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error ?? "Transaction not found."}
        </div>
        <Link href="/transactions">
          <Button variant="outline">Back to Transactions</Button>
        </Link>
      </div>
    );
  }

  return (
    <section className="mx-auto max-w-4xl space-y-6">
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/transactions"
            className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Transactions
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">
              {tx.asset_detail.symbol} — {tx.asset_detail.name}
            </h1>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                tx.transaction_type === "BUY"
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-rose-100 text-rose-800"
              }`}
            >
              {tx.transaction_type}
            </span>
          </div>
        </div>

        <div className="flex gap-2">
          <Link href={`/transactions/${tx.id}/edit`}>
            <Button variant="outline" size="sm">
              <Pencil className="mr-1.5 h-4 w-4" />
              Edit
            </Button>
          </Link>
          <Button
            variant="destructive"
            size="sm"
            onClick={() => setShowDeleteConfirm(true)}
          >
            <Trash2 className="mr-1.5 h-4 w-4" />
            Delete
          </Button>
        </div>
      </header>

      <div className="grid gap-4 rounded-lg border bg-card p-6 sm:grid-cols-2 md:grid-cols-3 text-sm">
        <div>
          <p className="text-xs text-muted-foreground">Transaction Date</p>
          <p className="mt-1 font-mono font-medium">{tx.transaction_date}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Category / Market</p>
          <p className="mt-1 font-medium">
            {tx.asset_detail.asset_type} · {tx.asset_detail.market} ({tx.asset_detail.exchange})
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Source</p>
          <p className="mt-1 font-medium">{tx.source}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Quantity</p>
          <p className="mt-1 font-mono font-medium">{formatQuantity(tx.quantity)}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Unit Price</p>
          <p className="mt-1 font-mono font-medium">
            {formatCurrency(tx.unit_price, tx.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Gross Value</p>
          <p className="mt-1 font-mono font-medium">
            {formatCurrency(tx.gross_value, tx.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Charges (Brokerage / Taxes / Other)</p>
          <p className="mt-1 font-mono font-medium">
            {formatCurrency(tx.total_charges, tx.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">
            {tx.transaction_type === "BUY" ? "Total Purchase Cost" : "Net Sale Proceeds"}
          </p>
          <p className="mt-1 font-mono text-base font-semibold">
            {formatCurrency(tx.net_value, tx.currency)}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">FX Rate to INR</p>
          <p className="mt-1 font-mono font-medium">{tx.exchange_rate_to_inr}</p>
        </div>
        {tx.notes && (
          <div className="sm:col-span-2 md:col-span-3 border-t pt-3">
            <p className="text-xs text-muted-foreground">Notes</p>
            <p className="mt-1">{tx.notes}</p>
          </div>
        )}
      </div>

      {/* Audit History */}
      <div className="space-y-3 rounded-lg border bg-card p-6">
        <h2 className="text-base font-semibold">Audit History</h2>
        {!tx.audits || tx.audits.length === 0 ? (
          <p className="text-sm text-muted-foreground">No audit entries recorded.</p>
        ) : (
          <div className="space-y-3">
            {tx.audits.map((audit) => (
              <div key={audit.id} className="rounded-md border bg-muted/30 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{audit.action}</span>
                  <span className="font-mono text-muted-foreground">
                    {new Date(audit.changed_at).toLocaleString()}
                  </span>
                </div>
                {audit.old_values && (
                  <pre className="mt-2 overflow-x-auto rounded bg-background p-2 text-[11px] text-muted-foreground">
                    Old: {JSON.stringify(audit.old_values, null, 2)}
                  </pre>
                )}
                {audit.new_values && (
                  <pre className="mt-2 overflow-x-auto rounded bg-background p-2 text-[11px]">
                    New: {JSON.stringify(audit.new_values, null, 2)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={showDeleteConfirm}
        title="Delete Transaction"
        description="Are you sure you want to soft-delete this transaction? The original values remain in the audit log."
        confirmLabel="Delete"
        destructive
        isLoading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setShowDeleteConfirm(false)}
      />
    </section>
  );
}
