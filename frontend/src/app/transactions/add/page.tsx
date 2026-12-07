import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { TransactionForm } from "@/components/transactions/TransactionForm";

export default function AddTransactionPage() {
  return (
    <section className="mx-auto max-w-5xl space-y-6">
      <header className="border-b pb-4">
        <Link
          href="/transactions"
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Transactions
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">Add Transaction</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Record a manual buy or sell transaction for Indian or US assets.
        </p>
      </header>

      <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">Loading form...</div>}>
        <TransactionForm mode="create" />
      </Suspense>
    </section>
  );
}
