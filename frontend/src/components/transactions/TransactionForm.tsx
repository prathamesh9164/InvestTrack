"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Plus, Search, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { assetService } from "@/services/assetService";
import { transactionService } from "@/services/transactionService";
import { ApiError } from "@/services/apiClient";
import { formatCurrency } from "@/lib/formatters";
import type {
  Asset,
  AssetType,
  Currency,
  Market,
  Transaction,
  TransactionType,
} from "@/types/transaction";

interface TransactionFormProps {
  mode: "create" | "edit";
  initialTransaction?: Transaction;
}

export function TransactionForm({ mode, initialTransaction }: TransactionFormProps) {
  const router = useRouter();
  const { showToast } = useToast();

  const [assetCategory, setAssetCategory] = useState<AssetType>(
    initialTransaction?.asset_detail.asset_type ?? "STOCK"
  );
  const [market, setMarket] = useState<Market>(
    initialTransaction?.asset_detail.market ?? "INDIA"
  );
  const [selectedAsset, setSelectedAsset] = useState<Asset | null>(
    initialTransaction?.asset_detail ?? null
  );
  const [assetQuery, setAssetQuery] = useState(
    initialTransaction
      ? `${initialTransaction.asset_detail.symbol} — ${initialTransaction.asset_detail.name}`
      : ""
  );
  const [assetResults, setAssetResults] = useState<Asset[]>([]);
  const [searchingAssets, setSearchingAssets] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);

  // Quick-add asset modal state
  const [showNewAssetModal, setShowNewAssetModal] = useState(false);
  const [newAssetName, setNewAssetName] = useState("");
  const [newAssetSymbol, setNewAssetSymbol] = useState("");
  const [newAssetExchange, setNewAssetExchange] = useState("NSE");
  const [newAssetIsin, setNewAssetIsin] = useState("");
  const [creatingAsset, setCreatingAsset] = useState(false);

  // Transaction fields
  const [transactionType, setTransactionType] = useState<TransactionType>(
    initialTransaction?.transaction_type ?? "BUY"
  );
  const [transactionDate, setTransactionDate] = useState(
    initialTransaction?.transaction_date ?? new Date().toISOString().slice(0, 10)
  );
  const [quantity, setQuantity] = useState(initialTransaction?.quantity ?? "");
  const [unitPrice, setUnitPrice] = useState(initialTransaction?.unit_price ?? "");
  const [currency, setCurrency] = useState<Currency>(
    initialTransaction?.currency ?? "INR"
  );
  const [brokerage, setBrokerage] = useState(initialTransaction?.brokerage ?? "0");
  const [taxes, setTaxes] = useState(initialTransaction?.taxes ?? "0");
  const [otherCharges, setOtherCharges] = useState(
    initialTransaction?.other_charges ?? "0"
  );
  const [exchangeRate, setExchangeRate] = useState(
    initialTransaction?.exchange_rate_to_inr ?? "1.000000"
  );
  const [notes, setNotes] = useState(initialTransaction?.notes ?? "");

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Search existing assets
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      setSearchingAssets(true);
      assetService
        .search({
          q: assetQuery,
          asset_type: assetCategory,
          market,
        })
        .then((res) => {
          if (active) setAssetResults(res.results);
        })
        .catch(() => {
          if (active) setAssetResults([]);
        })
        .finally(() => {
          if (active) setSearchingAssets(false);
        });
    }, 200);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [assetQuery, assetCategory, market]);

  const handleMarketChange = (nextMarket: Market) => {
    setMarket(nextMarket);
    setSelectedAsset(null);
    setAssetQuery("");
    setCurrency(nextMarket === "US" ? "USD" : "INR");
    setExchangeRate(nextMarket === "US" ? "85.000000" : "1.000000");
    setNewAssetExchange(
      assetCategory === "MUTUAL_FUND" ? "AMFI" : nextMarket === "US" ? "NASDAQ" : "NSE"
    );
  };

  const handleCategoryChange = (nextCategory: AssetType) => {
    setAssetCategory(nextCategory);
    setSelectedAsset(null);
    setAssetQuery("");
    setNewAssetExchange(
      nextCategory === "MUTUAL_FUND" ? "AMFI" : market === "US" ? "NASDAQ" : "NSE"
    );
  };

  const handleSelectAsset = (asset: Asset) => {
    setSelectedAsset(asset);
    setAssetCategory(asset.asset_type);
    setMarket(asset.market);
    setCurrency(asset.currency);
    if (asset.currency === "INR") {
      setExchangeRate("1.000000");
    }
    setAssetQuery(`${asset.symbol} — ${asset.name}`);
    setShowDropdown(false);
  };

  const handleCreateAsset = async () => {
    if (!newAssetName.trim() || !newAssetSymbol.trim()) {
      showToast("Asset name and symbol are required.", "error");
      return;
    }
    setCreatingAsset(true);
    try {
      const created = await assetService.create({
        name: newAssetName.trim(),
        symbol: newAssetSymbol.trim().toUpperCase(),
        asset_type: assetCategory,
        market,
        exchange: newAssetExchange.trim().toUpperCase(),
        currency: market === "US" ? "USD" : "INR",
        isin: newAssetIsin.trim() || null,
      });
      handleSelectAsset(created);
      setShowNewAssetModal(false);
      setNewAssetName("");
      setNewAssetSymbol("");
      setNewAssetIsin("");
      showToast(`Asset ${created.symbol} created.`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to create asset.";
      showToast(msg, "error");
    } finally {
      setCreatingAsset(false);
    }
  };

  // Live summary calculations
  const summary = useMemo(() => {
    const qty = Number(quantity) || 0;
    const price = Number(unitPrice) || 0;
    const brok = Number(brokerage) || 0;
    const tax = Number(taxes) || 0;
    const other = Number(otherCharges) || 0;
    const fx = Number(exchangeRate) || 1;

    const gross = qty * price;
    const charges = brok + tax + other;
    const net = transactionType === "BUY" ? gross + charges : gross - charges;
    const netInr = currency === "USD" ? net * fx : net;

    return { gross, charges, net, netInr };
  }, [quantity, unitPrice, brokerage, taxes, otherCharges, exchangeRate, transactionType, currency]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!selectedAsset) {
      setFormError("Please select an existing asset or create a new one.");
      return;
    }
    if (Number(quantity) <= 0) {
      setFormError("Quantity must be greater than zero.");
      return;
    }
    if (Number(unitPrice) <= 0) {
      setFormError("Unit price must be greater than zero.");
      return;
    }
    if (Number(brokerage) < 0 || Number(taxes) < 0 || Number(otherCharges) < 0) {
      setFormError("Charges cannot be negative.");
      return;
    }
    if (Number(exchangeRate) <= 0) {
      setFormError("Exchange rate to INR must be positive.");
      return;
    }

    setSubmitting(true);
    const payload = {
      asset: selectedAsset.id,
      transaction_type: transactionType,
      transaction_date: transactionDate,
      quantity: quantity.trim(),
      unit_price: unitPrice.trim(),
      brokerage: (brokerage || "0").trim(),
      taxes: (taxes || "0").trim(),
      other_charges: (otherCharges || "0").trim(),
      currency,
      exchange_rate_to_inr: (exchangeRate || "1").trim(),
      notes: notes.trim(),
    };

    try {
      if (mode === "edit" && initialTransaction) {
        await transactionService.update(initialTransaction.id, payload);
        showToast("Transaction updated and audit log recorded.");
        router.push(`/transactions/${initialTransaction.id}`);
      } else {
        const created = await transactionService.create(payload);
        showToast("Transaction recorded successfully.");
        router.push(`/transactions/${created.id}`);
      }
      router.refresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to save transaction.";
      setFormError(msg);
      showToast(msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <form
        onSubmit={handleSubmit}
        className="space-y-6 rounded-lg border bg-card p-6 lg:col-span-2"
      >
        {formError && (
          <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {formError}
          </div>
        )}

        {/* Asset Selection */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Asset Category
            </label>
            <select
              value={assetCategory}
              onChange={(e) => handleCategoryChange(e.target.value as AssetType)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="STOCK">Stock</option>
              <option value="MUTUAL_FUND">Mutual Fund</option>
              <option value="ETF">ETF</option>
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Market
            </label>
            <select
              value={market}
              onChange={(e) => handleMarketChange(e.target.value as Market)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="INDIA">India (NSE / BSE / AMFI)</option>
              <option value="US">United States (NASDAQ / NYSE)</option>
            </select>
          </div>
        </div>

        <div className="relative">
          <div className="mb-1.5 flex items-center justify-between">
            <label className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Asset Name / Symbol
            </label>
            <button
              type="button"
              onClick={() => setShowNewAssetModal(true)}
              className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              <Plus className="h-3.5 w-3.5" />
              Add New Asset
            </button>
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              value={assetQuery}
              onFocus={() => setShowDropdown(true)}
              onChange={(e) => {
                setAssetQuery(e.target.value);
                setSelectedAsset(null);
                setShowDropdown(true);
              }}
              placeholder="Search by symbol, name, or ISIN..."
              className="w-full rounded-md border bg-background py-2 pr-9 pl-9 text-sm"
            />
            {searchingAssets && (
              <Loader2 className="absolute top-2.5 right-3 h-4 w-4 animate-spin text-muted-foreground" />
            )}
          </div>

          {showDropdown && (
            <div className="absolute z-20 mt-1 max-h-56 w-full overflow-y-auto rounded-md border bg-popover shadow-md">
              {assetResults.length === 0 ? (
                <div className="p-3 text-xs text-muted-foreground">
                  No matching assets found. Click &ldquo;Add New Asset&rdquo; to create one.
                </div>
              ) : (
                assetResults.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleSelectAsset(item)}
                    className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-accent"
                  >
                    <div>
                      <span className="font-medium">{item.symbol}</span>
                      <span className="ml-2 text-muted-foreground">{item.name}</span>
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {item.exchange || item.market} · {item.currency}
                    </span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>

        {/* Transaction Type & Date */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Transaction Type
            </label>
            <div className="grid grid-cols-2 gap-2">
              {(["BUY", "SELL"] as const).map((type) => (
                <button
                  key={type}
                  type="button"
                  onClick={() => setTransactionType(type)}
                  className={`rounded-md border py-2 text-sm font-semibold transition-colors ${
                    transactionType === type
                      ? type === "BUY"
                        ? "border-emerald-600 bg-emerald-600 text-white"
                        : "border-rose-600 bg-rose-600 text-white"
                      : "bg-background text-muted-foreground hover:bg-accent"
                  }`}
                >
                  {type}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Transaction Date
            </label>
            <input
              type="date"
              required
              value={transactionDate}
              onChange={(e) => setTransactionDate(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
        </div>

        {/* Quantity, Price, Currency */}
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Quantity
            </label>
            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder="e.g. 10 or 2.5"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Unit Price
            </label>
            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={unitPrice}
              onChange={(e) => setUnitPrice(e.target.value)}
              placeholder="0.00"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Currency
            </label>
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value as Currency)}
              disabled={Boolean(selectedAsset)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm disabled:opacity-70"
            >
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
            </select>
          </div>
        </div>

        {/* Charges & FX */}
        <div className="grid gap-4 sm:grid-cols-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Brokerage
            </label>
            <input
              type="number"
              step="any"
              min="0"
              value={brokerage}
              onChange={(e) => setBrokerage(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Taxes
            </label>
            <input
              type="number"
              step="any"
              min="0"
              value={taxes}
              onChange={(e) => setTaxes(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Other Charges
            </label>
            <input
              type="number"
              step="any"
              min="0"
              value={otherCharges}
              onChange={(e) => setOtherCharges(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              FX Rate to INR
            </label>
            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={exchangeRate}
              onChange={(e) => setExchangeRate(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
        </div>

        {/* Notes */}
        <div>
          <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Notes (Optional)
          </label>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Broker reference, thesis, or remarks..."
            className="w-full rounded-md border bg-background px-3 py-2 text-sm"
          />
        </div>

        <div className="flex justify-end gap-3 border-t pt-4">
          <Button type="button" variant="outline" onClick={() => router.back()}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting
              ? "Saving..."
              : mode === "edit"
                ? "Save Changes"
                : `Record ${transactionType}`}
          </Button>
        </div>
      </form>

      {/* Live Transaction Summary */}
      <aside className="h-fit space-y-4 rounded-lg border bg-card p-6">
        <h2 className="text-base font-semibold">Transaction Summary</h2>
        <div className="space-y-2.5 text-sm">
          <div className="flex justify-between">
            <span className="text-muted-foreground">Asset</span>
            <span className="font-medium">
              {selectedAsset ? `${selectedAsset.symbol} (${selectedAsset.market})` : "Not selected"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Type</span>
            <span
              className={`font-semibold ${
                transactionType === "BUY" ? "text-emerald-600" : "text-rose-600"
              }`}
            >
              {transactionType}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Gross Value</span>
            <span>{formatCurrency(summary.gross, currency)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Total Charges</span>
            <span>{formatCurrency(summary.charges, currency)}</span>
          </div>
          <div className="border-t pt-2.5 flex justify-between text-base font-semibold">
            <span>
              {transactionType === "BUY" ? "Total Purchase Cost" : "Net Sale Proceeds"}
            </span>
            <span>{formatCurrency(summary.net, currency)}</span>
          </div>
          {currency === "USD" && (
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>INR Equivalent (@ {exchangeRate})</span>
              <span>{formatCurrency(summary.netInr, "INR")}</span>
            </div>
          )}
        </div>
      </aside>

      {/* Inline Add New Asset Modal */}
      {showNewAssetModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-lg border bg-card p-6 shadow-xl">
            <h3 className="text-lg font-semibold">Add New Asset</h3>
            <div className="space-y-3 text-sm">
              <div>
                <label className="mb-1 block text-xs font-medium text-muted-foreground">
                  Asset Name
                </label>
                <input
                  type="text"
                  value={newAssetName}
                  onChange={(e) => setNewAssetName(e.target.value)}
                  placeholder="e.g. Reliance Industries Ltd"
                  className="w-full rounded-md border bg-background px-3 py-2"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted-foreground">
                    Symbol
                  </label>
                  <input
                    type="text"
                    value={newAssetSymbol}
                    onChange={(e) => setNewAssetSymbol(e.target.value)}
                    placeholder="e.g. RELIANCE"
                    className="w-full rounded-md border bg-background px-3 py-2"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted-foreground">
                    Exchange
                  </label>
                  <input
                    type="text"
                    value={newAssetExchange}
                    onChange={(e) => setNewAssetExchange(e.target.value)}
                    placeholder="NSE / NASDAQ / AMFI"
                    className="w-full rounded-md border bg-background px-3 py-2"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-muted-foreground">
                  ISIN (Optional)
                </label>
                <input
                  type="text"
                  value={newAssetIsin}
                  onChange={(e) => setNewAssetIsin(e.target.value)}
                  placeholder="e.g. INE002A01018"
                  className="w-full rounded-md border bg-background px-3 py-2"
                />
              </div>
              <p className="text-xs text-muted-foreground">
                Category: <strong>{assetCategory}</strong> · Market:{" "}
                <strong>{market}</strong> · Currency:{" "}
                <strong>{market === "US" ? "USD" : "INR"}</strong>
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setShowNewAssetModal(false)}
                disabled={creatingAsset}
              >
                Cancel
              </Button>
              <Button type="button" onClick={handleCreateAsset} disabled={creatingAsset}>
                {creatingAsset ? "Creating..." : "Create Asset"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
