"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { TransactionForm } from "@/components/transactions/TransactionForm";
import { ApiError } from "@/services/apiClient";
import { transactionService } from "@/services/transactionService";
import type { Transaction } from "@/types/transaction";

export default function EditTransactionPage() {
  const params = useParams<{ id: string }>();
  const [tx, setTx] = useState<Transaction | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    transactionService
      .getById(params.id)
      .then((res) => {
        setTx(res);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load transaction.");
      })
      .finally(() => setLoading(false));
  }, [params?.id]);

  return (
    <section className="mx-auto max-w-5xl space-y-6">
      <header className="border-b pb-4">
        <Link
          href={tx ? `/transactions/${tx.id}` : "/transactions"}
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">Edit Transaction</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Changes are revalidated chronologically and preserved in the audit log.
        </p>
      </header>

      {loading ? (
        <div className="p-8 text-sm text-muted-foreground">Loading transaction...</div>
      ) : error || !tx ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error ?? "Transaction not found."}
        </div>
      ) : (
        <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading form...</div>}>
          <TransactionForm mode="edit" initialTransaction={tx} />
        </Suspense>
      )}
    </section>
  );
}
