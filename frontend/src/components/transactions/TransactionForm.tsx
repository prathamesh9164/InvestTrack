"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Loader2,
  Plus,
  Search,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { assetService } from "@/services/assetService";
import { marketDataService, type ExchangeRateEntry } from "@/services/marketDataService";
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

function getIstTodayIso(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
  }).format(new Date());
}

function hasNonZeroCharge(tx?: Transaction): boolean {
  if (!tx) return false;
  return (
    Number(tx.brokerage) > 0 ||
    Number(tx.taxes) > 0 ||
    Number(tx.other_charges) > 0
  );
}

export function TransactionForm({ mode, initialTransaction }: TransactionFormProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const todayIst = useMemo(() => getIstTodayIso(), []);
  const requestedAssetId = mode === "create" ? searchParams.get("asset_id")?.trim() ?? "" : "";
  const rawTxType = mode === "create" ? searchParams.get("transaction_type")?.trim().toUpperCase() : "";
  const requestedTxType: TransactionType = rawTxType === "SELL" ? "SELL" : "BUY";

  // Asset selection & optional picker filters
  const [selectedAsset, setSelectedAsset] = useState<Asset | null>(
    initialTransaction?.asset_detail ?? null
  );
  const [assetQuery, setAssetQuery] = useState("");
  const [pickerCategory, setPickerCategory] = useState<AssetType | "">("");
  const [pickerMarket, setPickerMarket] = useState<Market | "">("");
  const [assetResults, setAssetResults] = useState<Asset[]>([]);
  const [searchingAssets, setSearchingAssets] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const [prefillWarning, setPrefillWarning] = useState<string | null>(null);

  // Quick-add asset modal state
  const [showNewAssetModal, setShowNewAssetModal] = useState(false);
  const [newAssetCategory, setNewAssetCategory] = useState<AssetType>("STOCK");
  const [newAssetMarket, setNewAssetMarket] = useState<Market>("INDIA");
  const [newAssetName, setNewAssetName] = useState("");
  const [newAssetSymbol, setNewAssetSymbol] = useState("");
  const [newAssetExchange, setNewAssetExchange] = useState("NSE");
  const [newAssetIsin, setNewAssetIsin] = useState("");
  const [creatingAsset, setCreatingAsset] = useState(false);

  // Core transaction fields
  const [transactionType, setTransactionType] = useState<TransactionType>(
    initialTransaction?.transaction_type ?? (mode === "create" ? requestedTxType : "BUY")
  );
  const [transactionDate, setTransactionDate] = useState(
    initialTransaction?.transaction_date ?? todayIst
  );
  const [quantity, setQuantity] = useState(initialTransaction?.quantity ?? "");
  const [unitPrice, setUnitPrice] = useState(initialTransaction?.unit_price ?? "");

  // Conditional FX state (USD assets only)
  const [exchangeRate, setExchangeRate] = useState(
    initialTransaction?.exchange_rate_to_inr ?? "1.000000"
  );
  const [fxSourceMode, setFxSourceMode] = useState<"auto" | "manual" | "unavailable" | "preserved">(
    mode === "edit" && initialTransaction?.currency === "USD" ? "preserved" : "auto"
  );
  const [latestFxEntry, setLatestFxEntry] = useState<ExchangeRateEntry | null>(null);
  const [loadingFx, setLoadingFx] = useState(false);

  // Collapsible Charges & Optional Notes
  const [showCharges, setShowCharges] = useState<boolean>(hasNonZeroCharge(initialTransaction));
  const [brokerage, setBrokerage] = useState(initialTransaction?.brokerage ?? "0");
  const [taxes, setTaxes] = useState(initialTransaction?.taxes ?? "0");
  const [otherCharges, setOtherCharges] = useState(
    initialTransaction?.other_charges ?? "0"
  );
  const [showNotes, setShowNotes] = useState<boolean>(Boolean(initialTransaction?.notes));
  const [notes, setNotes] = useState(initialTransaction?.notes ?? "");

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const currency: Currency = selectedAsset?.currency ?? initialTransaction?.currency ?? "INR";
  const isMutualFund = selectedAsset?.asset_type === "MUTUAL_FUND";
  const isUsdAsset = currency === "USD";

  const handleSelectAsset = useCallback(
    (asset: Asset) => {
      setSelectedAsset(asset);
      setPrefillWarning(null);
      setAssetQuery("");
      setShowDropdown(false);
      if (asset.currency === "INR") {
        setExchangeRate("1.000000");
        setFxSourceMode("auto");
        setLatestFxEntry(null);
        setLoadingFx(false);
      } else if (!(mode === "edit" && initialTransaction?.asset === asset.id)) {
        setExchangeRate("");
        setLatestFxEntry(null);
        setLoadingFx(true);
      }
    },
    [mode, initialTransaction]
  );

  // Prefill from ?asset_id=<id>
  useEffect(() => {
    if (!requestedAssetId || mode !== "create") return;
    let active = true;
    assetService
      .list()
      .then((res) => {
        if (!active) return;
        const found = res.results.find((a) => a.id === requestedAssetId);
        if (found) {
          handleSelectAsset(found);
        } else {
          setPrefillWarning("Requested asset was not found. Please search and select an asset.");
        }
      })
      .catch(() => {
        if (active) {
          setPrefillWarning("Could not load preselected asset. Please search below.");
        }
      });
    return () => {
      active = false;
    };
  }, [requestedAssetId, mode, handleSelectAsset]);

  // Unified asset search
  useEffect(() => {
    if (selectedAsset) return;
    let active = true;
    const timer = setTimeout(() => {
      setSearchingAssets(true);
      assetService
        .search({
          q: assetQuery,
          asset_type: pickerCategory || undefined,
          market: pickerMarket || undefined,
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
    }, 180);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [assetQuery, pickerCategory, pickerMarket, selectedAsset]);

  // Conditional USD/INR FX fetch when a USD asset is selected in create mode
  useEffect(() => {
    if (!selectedAsset || selectedAsset.currency !== "USD") return;
    if (mode === "edit" && initialTransaction?.asset === selectedAsset.id) {
      return;
    }

    let active = true;
    marketDataService
      .getLatestUsdInrRate()
      .then((entry) => {
        if (!active) return;
        if (entry && Number(entry.exchange_rate) > 0) {
          setLatestFxEntry(entry);
          setExchangeRate(entry.exchange_rate);
          setFxSourceMode("auto");
        } else {
          setLatestFxEntry(null);
          setExchangeRate("");
          setFxSourceMode("unavailable");
        }
      })
      .catch(() => {
        if (!active) return;
        setLatestFxEntry(null);
        setExchangeRate("");
        setFxSourceMode("unavailable");
      })
      .finally(() => {
        if (active) setLoadingFx(false);
      });

    return () => {
      active = false;
    };
  }, [selectedAsset, mode, initialTransaction]);

  const handleClearAsset = () => {
    setSelectedAsset(null);
    setAssetQuery("");
    setShowDropdown(true);
  };

  const handleNewAssetCategoryChange = (cat: AssetType) => {
    setNewAssetCategory(cat);
    if (cat === "MUTUAL_FUND") {
      setNewAssetMarket("INDIA");
      setNewAssetExchange("AMFI");
    } else {
      setNewAssetExchange(newAssetMarket === "US" ? "NASDAQ" : "NSE");
    }
  };

  const handleNewAssetMarketChange = (mkt: Market) => {
    setNewAssetMarket(mkt);
    setNewAssetExchange(
      newAssetCategory === "MUTUAL_FUND" ? "AMFI" : mkt === "US" ? "NASDAQ" : "NSE"
    );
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
        asset_type: newAssetCategory,
        market: newAssetMarket,
        exchange: newAssetExchange.trim().toUpperCase(),
        currency: newAssetMarket === "US" ? "USD" : "INR",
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
    const fx = isUsdAsset ? Number(exchangeRate) || 0 : 1;

    const gross = qty * price;
    const charges = brok + tax + other;
    const net = transactionType === "BUY" ? gross + charges : gross - charges;
    const netInr = isUsdAsset ? (fx > 0 ? net * fx : null) : net;

    return { gross, charges, net, netInr };
  }, [
    quantity,
    unitPrice,
    brokerage,
    taxes,
    otherCharges,
    exchangeRate,
    transactionType,
    isUsdAsset,
  ]);

  const showHistoricalFxWarning =
    isUsdAsset &&
    fxSourceMode === "auto" &&
    latestFxEntry !== null &&
    Boolean(transactionDate) &&
    transactionDate < latestFxEntry.rate_date;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!selectedAsset) {
      setFormError("Please select an existing asset or create a new one.");
      return;
    }
    if (Number(quantity) <= 0) {
      setFormError(`${isMutualFund ? "Units" : "Quantity"} must be greater than zero.`);
      return;
    }
    if (Number(unitPrice) <= 0) {
      setFormError(`${isMutualFund ? "NAV" : "Unit price"} must be greater than zero.`);
      return;
    }
    if (Number(brokerage) < 0 || Number(taxes) < 0 || Number(otherCharges) < 0) {
      setFormError("Charges cannot be negative.");
      return;
    }

    const effectiveFx = isUsdAsset ? exchangeRate.trim() : "1.000000";
    if (!effectiveFx || !(Number(effectiveFx) > 0)) {
      setFormError("A valid positive USD/INR exchange rate is required for USD assets.");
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
      currency: selectedAsset.currency,
      exchange_rate_to_inr: effectiveFx,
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
        className="space-y-5 rounded-lg border bg-card p-6 lg:col-span-2"
      >
        {formError && (
          <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {formError}
          </div>
        )}

        {prefillWarning && (
          <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
            {prefillWarning}
          </div>
        )}

        {/* 1. Unified Asset Picker */}
        <div className="relative">
          <div className="mb-1.5 flex items-center justify-between">
            <label className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Asset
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

          {selectedAsset ? (
            <div className="flex items-center justify-between rounded-md border bg-muted/40 px-3 py-2.5">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold">{selectedAsset.symbol}</span>
                <span className="text-muted-foreground">{selectedAsset.name}</span>
                <span className="rounded bg-background px-2 py-0.5 text-xs font-medium border">
                  {selectedAsset.exchange || selectedAsset.market} · {selectedAsset.currency}
                </span>
              </div>
              {mode === "create" && (
                <button
                  type="button"
                  onClick={handleClearAsset}
                  className="ml-2 inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-muted-foreground hover:bg-background hover:text-foreground"
                >
                  <X className="h-3.5 w-3.5" />
                  Change
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="relative">
                <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
                <input
                  type="text"
                  value={assetQuery}
                  onFocus={() => setShowDropdown(true)}
                  onChange={(e) => {
                    setAssetQuery(e.target.value);
                    setShowDropdown(true);
                  }}
                  placeholder="Search across symbol, name, or ISIN..."
                  className="w-full rounded-md border bg-background py-2 pr-9 pl-9 text-sm"
                />
                {searchingAssets && (
                  <Loader2 className="absolute top-2.5 right-3 h-4 w-4 animate-spin text-muted-foreground" />
                )}
              </div>

              {showDropdown && (
                <div className="absolute z-20 mt-1 w-full rounded-md border bg-popover shadow-md">
                  {/* Compact filter pills inside picker */}
                  <div className="flex flex-wrap items-center gap-1.5 border-b bg-muted/30 px-2.5 py-2 text-[11px]">
                    {(["", "STOCK", "MUTUAL_FUND", "ETF"] as const).map((cat) => (
                      <button
                        key={cat || "ALL_CAT"}
                        type="button"
                        onClick={() => setPickerCategory(cat)}
                        className={`rounded px-2 py-0.5 font-medium ${
                          pickerCategory === cat
                            ? "bg-primary text-primary-foreground"
                            : "bg-background text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {cat === ""
                          ? "All Types"
                          : cat === "MUTUAL_FUND"
                            ? "Mutual Fund"
                            : cat}
                      </button>
                    ))}
                    <span className="mx-1 text-border">|</span>
                    {(["", "INDIA", "US"] as const).map((mkt) => (
                      <button
                        key={mkt || "ALL_MKT"}
                        type="button"
                        onClick={() => setPickerMarket(mkt)}
                        className={`rounded px-2 py-0.5 font-medium ${
                          pickerMarket === mkt
                            ? "bg-primary text-primary-foreground"
                            : "bg-background text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {mkt === "" ? "All Markets" : mkt}
                      </button>
                    ))}
                  </div>

                  <div className="max-h-56 overflow-y-auto">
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
                </div>
              )}
            </>
          )}
        </div>

        {/* 2. Core Transaction Fields */}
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

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {isMutualFund ? "Units" : "Quantity"}
            </label>
            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder={isMutualFund ? "e.g. 47.619048" : "e.g. 10 or 2.5"}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {isMutualFund ? "NAV (INR)" : `Unit Price (${currency})`}
            </label>
            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={unitPrice}
              onChange={(e) => setUnitPrice(e.target.value)}
              placeholder="0.00"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
            />
          </div>
        </div>

        {/* 3. Conditional FX Field (USD Assets Only) */}
        {isUsdAsset && (
          <div className="space-y-2 rounded-md border bg-muted/30 p-3.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                FX Rate to INR
              </label>
              <span className="rounded px-1.5 py-0.5 text-[11px] font-medium bg-background border">
                {loadingFx
                  ? "Fetching latest..."
                  : fxSourceMode === "auto" && latestFxEntry
                    ? `Automatic (${latestFxEntry.rate_date})`
                    : fxSourceMode === "preserved"
                      ? "Preserved"
                      : fxSourceMode === "manual"
                        ? "Manual override"
                        : "Unavailable"}
              </span>
            </div>

            <input
              type="number"
              step="any"
              min="0.000001"
              required
              value={exchangeRate}
              onChange={(e) => {
                setExchangeRate(e.target.value);
                setFxSourceMode("manual");
              }}
              placeholder="Enter USD/INR rate (e.g. 84.50)"
              className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
            />

            {fxSourceMode === "unavailable" && (
              <p className="flex items-center gap-1.5 text-xs text-rose-700">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                No stored USD/INR rate found. Enter the exchange rate manually to continue.
              </p>
            )}

            {showHistoricalFxWarning && (
              <p className="flex items-center gap-1.5 text-xs text-amber-700">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                Using latest stored rate ({latestFxEntry.rate_date}) for an older trade date (
                {transactionDate}). Override if you have the historical execution rate.
              </p>
            )}
          </div>
        )}

        {/* 4. Collapsible Charges */}
        <div className="rounded-md border">
          <button
            type="button"
            onClick={() => setShowCharges((v) => !v)}
            className="flex w-full items-center justify-between px-3.5 py-2.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <span>
              Charges &amp; Taxes{" "}
              {summary.charges > 0
                ? `(${formatCurrency(summary.charges, currency)})`
                : "(Optional · ₹0.00)"}
            </span>
            {showCharges ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>

          {showCharges && (
            <div className="grid gap-4 border-t p-3.5 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-muted-foreground">
                  Brokerage
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={brokerage}
                  onChange={(e) => setBrokerage(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-muted-foreground">
                  Taxes
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={taxes}
                  onChange={(e) => setTaxes(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-muted-foreground">
                  Other Charges
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={otherCharges}
                  onChange={(e) => setOtherCharges(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm font-mono"
                />
              </div>
            </div>
          )}
        </div>

        {/* 5. Compact Optional Notes & Reference */}
        <div className="rounded-md border">
          <button
            type="button"
            onClick={() => setShowNotes((v) => !v)}
            className="flex w-full items-center justify-between px-3.5 py-2.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <span>Notes &amp; Reference (Optional)</span>
            {showNotes ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>

          {showNotes && (
            <div className="space-y-2 border-t p-3.5">
              {initialTransaction?.import_batch && (
                <p className="text-[11px] text-muted-foreground">
                  Source: <strong>{initialTransaction.source}</strong> · Import Batch:{" "}
                  <span className="font-mono">{initialTransaction.import_batch}</span>
                </p>
              )}
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Broker reference, folio number, thesis, or remarks..."
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              />
            </div>
          )}
        </div>

        <div className="flex justify-end gap-3 border-t pt-4">
          <Button type="button" variant="outline" onClick={() => router.back()}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting || (isUsdAsset && loadingFx)}>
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
          <div className="flex justify-between border-t pt-2.5 text-base font-semibold">
            <span>
              {transactionType === "BUY" ? "Total Purchase Cost" : "Net Sale Proceeds"}
            </span>
            <span>{formatCurrency(summary.net, currency)}</span>
          </div>
          {isUsdAsset && (
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>INR Equivalent (@ {exchangeRate || "—"})</span>
              <span>
                {summary.netInr !== null ? formatCurrency(summary.netInr, "INR") : "Unavailable"}
              </span>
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
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted-foreground">
                    Category
                  </label>
                  <select
                    value={newAssetCategory}
                    onChange={(e) => handleNewAssetCategoryChange(e.target.value as AssetType)}
                    className="w-full rounded-md border bg-background px-3 py-2"
                  >
                    <option value="STOCK">Stock</option>
                    <option value="MUTUAL_FUND">Mutual Fund</option>
                    <option value="ETF">ETF</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted-foreground">
                    Market
                  </label>
                  <select
                    value={newAssetMarket}
                    onChange={(e) => handleNewAssetMarketChange(e.target.value as Market)}
                    className="w-full rounded-md border bg-background px-3 py-2"
                  >
                    <option value="INDIA">India (INR)</option>
                    <option value="US">US (USD)</option>
                  </select>
                </div>
              </div>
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
