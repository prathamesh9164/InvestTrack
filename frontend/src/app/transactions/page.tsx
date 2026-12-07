"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowUpDown,
  Eye,
  Pencil,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { transactionService } from "@/services/transactionService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { Transaction } from "@/types/transaction";

export default function TransactionsHistoryPage() {
  const { showToast } = useToast();

  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrevious, setHasPrevious] = useState(false);

  const [search, setSearch] = useState("");
  const [txType, setTxType] = useState("");
  const [market, setMarket] = useState("");
  const [assetCategory, setAssetCategory] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [ordering, setOrdering] = useState<"-transaction_date" | "transaction_date">(
    "-transaction_date"
  );

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<Transaction | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [showMoreFilters, setShowMoreFilters] = useState(false);

  const secondaryFilterCount =
    (market ? 1 : 0) +
    (assetCategory ? 1 : 0) +
    (startDate ? 1 : 0) +
    (endDate ? 1 : 0);

  const hasAnyFilter = Boolean(search.trim() || txType || secondaryFilterCount > 0);

  const clearAllFilters = () => {
    setSearch("");
    setTxType("");
    setMarket("");
    setAssetCategory("");
    setStartDate("");
    setEndDate("");
    setPage(1);
  };

  const fetchTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await transactionService.list({
        search: search.trim() || undefined,
        transaction_type: txType || undefined,
        market: market || undefined,
        asset_category: assetCategory || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        ordering,
        page,
      });
      setTransactions(res.results);
      setTotalCount(res.count);
      setHasNext(Boolean(res.next));
      setHasPrevious(Boolean(res.previous));
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to load transactions.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [search, txType, market, assetCategory, startDate, endDate, ordering, page]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void fetchTransactions();
    }, 150);
    return () => clearTimeout(timer);
  }, [fetchTransactions]);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await transactionService.remove(deleteTarget.id);
      showToast("Transaction deleted and recorded in audit log.");
      setDeleteTarget(null);
      void fetchTransactions();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to delete transaction.";
      showToast(msg, "error");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-4 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Transactions</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Complete buy &amp; sell ledger across Indian and US investments ({totalCount} records).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/transactions/import">
            <Button variant="outline">
              <Upload className="mr-2 h-4 w-4" />
              Import CSV / Excel
            </Button>
          </Link>
          <Link href="/transactions/add">
            <Button>
              <Plus className="mr-2 h-4 w-4" />
              Add Transaction
            </Button>
          </Link>
        </div>
      </header>

      {/* Filters */}
      <div className="space-y-3 rounded-lg border bg-card p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search asset name or symbol..."
              className="w-full rounded-md border bg-background py-2 pr-3 pl-9 text-sm"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={txType}
              onChange={(e) => {
                setTxType(e.target.value);
                setPage(1);
              }}
              aria-label="Transaction type"
              className="rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="">All Types (BUY/SELL)</option>
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
            </select>

            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-expanded={showMoreFilters}
              onClick={() => setShowMoreFilters((v) => !v)}
            >
              <SlidersHorizontal className="mr-1.5 h-3.5 w-3.5" />
              More Filters
              {secondaryFilterCount > 0 && (
                <span className="ml-1.5 rounded-full bg-primary px-1.5 py-0.5 text-[10px] font-semibold text-primary-foreground">
                  {secondaryFilterCount}
                </span>
              )}
            </Button>

            {hasAnyFilter && (
              <Button type="button" variant="ghost" size="sm" onClick={clearAllFilters}>
                <X className="mr-1 h-3.5 w-3.5" />
                Clear Filters
              </Button>
            )}
          </div>
        </div>

        {showMoreFilters && (
          <div className="grid gap-3 border-t pt-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                Market
              </label>
              <select
                value={market}
                onChange={(e) => {
                  setMarket(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              >
                <option value="">All Markets</option>
                <option value="INDIA">India</option>
                <option value="US">United States</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                Asset Category
              </label>
              <select
                value={assetCategory}
                onChange={(e) => {
                  setAssetCategory(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              >
                <option value="">All Categories</option>
                <option value="STOCK">Stock</option>
                <option value="MUTUAL_FUND">Mutual Fund</option>
                <option value="ETF">ETF</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                Start Date
              </label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value);
                  setPage(1);
                }}
                aria-label="Start date"
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                End Date
              </label>
              <input
                type="date"
                value={endDate}
                onChange={(e) => {
                  setEndDate(e.target.value);
                  setPage(1);
                }}
                aria-label="End date"
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              />
            </div>
          </div>
        )}
      </div>

      {/* Table */}
      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error}
        </div>
      ) : loading ? (
        <div className="rounded-lg border bg-card p-10 text-center text-sm text-muted-foreground">
          Loading transactions...
        </div>
      ) : transactions.length === 0 ? (
        <div className="rounded-lg border border-dashed bg-card p-12 text-center">
          <p className="text-sm text-muted-foreground">
            No transactions match your current filters.
          </p>
          <div className="mt-4 flex justify-center gap-2">
            <Link href="/transactions/add">
              <Button size="sm">Record First Transaction</Button>
            </Link>
            <Link href="/transactions/import">
              <Button size="sm" variant="outline">
                Import CSV / Excel
              </Button>
            </Link>
          </div>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-3 py-3">
                  <button
                    type="button"
                    onClick={() =>
                      setOrdering((prev) =>
                        prev === "-transaction_date"
                          ? "transaction_date"
                          : "-transaction_date"
                      )
                    }
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    Date
                    <ArrowUpDown className="h-3.5 w-3.5" />
                  </button>
                </th>
                <th className="px-3 py-3">Asset Name</th>
                <th className="px-3 py-3">Category</th>
                <th className="px-3 py-3">Market</th>
                <th className="px-3 py-3">Type</th>
                <th className="px-3 py-3 text-right">Quantity</th>
                <th className="px-3 py-3 text-right">Unit Price</th>
                <th className="px-3 py-3 text-right">Gross Value</th>
                <th className="px-3 py-3 text-right">Charges</th>
                <th className="px-3 py-3 text-right">Net Value</th>
                <th className="px-3 py-3">Currency</th>
                <th className="px-3 py-3">Source</th>
                <th className="px-3 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {transactions.map((tx) => (
                <tr key={tx.id} className="hover:bg-muted/30">
                  <td className="whitespace-nowrap px-3 py-3 font-mono text-xs">
                    {tx.transaction_date}
                  </td>
                  <td className="px-3 py-3">
                    <div className="font-medium">{tx.asset_detail.symbol}</div>
                    <div className="max-w-[180px] truncate text-xs text-muted-foreground">
                      {tx.asset_detail.name}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs">
                    {tx.asset_detail.asset_type.replace("_", " ")}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs">
                    {tx.asset_detail.market}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${
                        tx.transaction_type === "BUY"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-rose-100 text-rose-800"
                      }`}
                    >
                      {tx.transaction_type}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatQuantity(tx.quantity)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(tx.unit_price, tx.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(tx.gross_value, tx.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(tx.total_charges, tx.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs font-semibold">
                    {formatCurrency(tx.net_value, tx.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs">{tx.currency}</td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs text-muted-foreground">
                    {tx.source}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Link
                        href={`/transactions/${tx.id}`}
                        className="rounded p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                        title="View Details"
                      >
                        <Eye className="h-4 w-4" />
                      </Link>
                      <Link
                        href={`/transactions/${tx.id}/edit`}
                        className="rounded p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                        title="Edit Transaction"
                      >
                        <Pencil className="h-4 w-4" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(tx)}
                        className="rounded p-1.5 text-muted-foreground hover:bg-rose-50 hover:text-rose-600"
                        title="Delete Transaction"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {(hasPrevious || hasNext) && (
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">Page {page}</span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={!hasPrevious}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!hasNext}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Transaction"
        description={
          deleteTarget
            ? `Soft-delete ${deleteTarget.transaction_type} ${deleteTarget.quantity} ${deleteTarget.asset_detail.symbol} (${deleteTarget.transaction_date})? Original values will be preserved in the audit log, and chronological holdings will be revalidated.`
            : ""
        }
        confirmLabel="Delete Transaction"
        destructive
        isLoading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </motion.section>
  );
}
