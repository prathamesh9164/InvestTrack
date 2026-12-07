"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Lock, Menu, Plus, RefreshCw, Search } from "lucide-react";
import { useAuth } from "@/components/auth/AuthGate";
import { Button } from "@/components/ui/button";
import { usePreferences } from "@/contexts/PreferencesContext";
import { assetService } from "@/services/assetService";
import { transactionService } from "@/services/transactionService";
import type { Asset, Transaction } from "@/types/transaction";

const ROUTE_LABELS: Record<string, string> = {
  "": "Dashboard",
  dashboard: "Dashboard",
  portfolio: "Portfolio",
  transactions: "Transactions",
  "mutual-funds": "Mutual Funds",
  "sip-manager": "SIP Manager",
  analytics: "Analytics",
  reports: "Reports",
  settings: "Settings",
  add: "Add",
  edit: "Edit",
  import: "Import",
};

interface HeaderProps {
  onOpenMobileMenu: () => void;
}

export function Header({ onOpenMobileMenu }: HeaderProps) {
  const pathname = usePathname();
  const { prefs, triggerRefresh } = usePreferences();
  const { authRequired, locking, lockSession } = useAuth();

  const [query, setQuery] = useState("");
  const [openSearch, setOpenSearch] = useState(false);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [spinning, setSpinning] = useState(false);
  const searchBoxRef = useRef<HTMLDivElement>(null);

  const segments = pathname.split("/").filter(Boolean);
  const pageTitle =
    segments.length === 0
      ? "Dashboard"
      : ROUTE_LABELS[segments[0]] ?? segments[0];

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target as Node)) {
        setOpenSearch(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) return;
    let active = true;
    const timer = setTimeout(() => {
      Promise.all([
        assetService.search({ q: trimmed }),
        transactionService.list({ search: trimmed, page: 1 }),
      ])
        .then(([assetRes, txRes]) => {
          if (!active) return;
          setAssets(assetRes.results.slice(0, 5));
          setTransactions(txRes.results.slice(0, 5));
        })
        .catch(() => {
          if (!active) return;
          setAssets([]);
          setTransactions([]);
        });
    }, 220);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);

  const handleRefresh = () => {
    setSpinning(true);
    triggerRefresh();
    setTimeout(() => setSpinning(false), 500);
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b bg-card/95 px-4 backdrop-blur md:px-8">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground md:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div>
          <h2 className="text-base font-semibold tracking-tight">{pageTitle}</h2>
          {segments.length > 1 && (
            <p className="text-[11px] text-muted-foreground">
              {segments
                .map((seg) => ROUTE_LABELS[seg] ?? `${seg.slice(0, 8)}…`)
                .join(" / ")}
            </p>
          )}
        </div>
      </div>

      {/* Global Search */}
      <div ref={searchBoxRef} className="relative hidden w-full max-w-sm lg:block">
        <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-muted-foreground" />
        <input
          type="text"
          value={query}
          onFocus={() => setOpenSearch(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpenSearch(true);
          }}
          placeholder="Search assets or transactions..."
          className="w-full rounded-md border bg-background py-1.5 pr-3 pl-9 text-sm"
        />
        {openSearch && query.trim().length >= 2 && (
          <div className="absolute right-0 left-0 mt-1 max-h-80 overflow-y-auto rounded-md border bg-popover p-2 text-xs shadow-lg">
            <p className="px-2 py-1 font-semibold uppercase text-muted-foreground">
              Assets
            </p>
            {assets.length === 0 ? (
              <p className="px-2 py-1 text-muted-foreground">No matching assets</p>
            ) : (
              assets.map((a) => (
                <Link
                  key={a.id}
                  href={`/portfolio/${a.id}`}
                  onClick={() => setOpenSearch(false)}
                  className="flex items-center justify-between rounded px-2 py-1.5 hover:bg-accent"
                >
                  <span className="font-medium">
                    {a.symbol} · {a.name}
                  </span>
                  <span className="text-muted-foreground">{a.market}</span>
                </Link>
              ))
            )}
            <p className="mt-2 border-t px-2 pt-2 pb-1 font-semibold uppercase text-muted-foreground">
              Transactions
            </p>
            {transactions.length === 0 ? (
              <p className="px-2 py-1 text-muted-foreground">No matching transactions</p>
            ) : (
              transactions.map((t) => (
                <Link
                  key={t.id}
                  href={`/transactions/${t.id}`}
                  onClick={() => setOpenSearch(false)}
                  className="flex items-center justify-between rounded px-2 py-1.5 hover:bg-accent"
                >
                  <span>
                    {t.transaction_type} {t.asset_detail.symbol} ({t.transaction_date})
                  </span>
                  <span className="font-mono">{t.quantity}</span>
                </Link>
              ))
            )}
          </div>
        )}
      </div>

      {/* Actions */}
      <div className="flex items-center gap-2">
        <span className="hidden rounded-md border bg-muted/50 px-2.5 py-1 text-xs font-medium text-muted-foreground sm:inline-block">
          {prefs.displayCurrency}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={handleRefresh}
          title="Refresh data"
          aria-label="Refresh data"
        >
          <RefreshCw className={`h-4 w-4 ${spinning ? "animate-spin" : ""}`} />
        </Button>
        {authRequired && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => void lockSession()}
            disabled={locking}
            title="Lock / Logout"
            aria-label="Lock / Logout"
          >
            <Lock className="mr-1.5 h-3.5 w-3.5" />
            <span className="hidden sm:inline">{locking ? "Locking..." : "Lock"}</span>
          </Button>
        )}
        <Link href="/transactions/add">
          <Button size="sm">
            <Plus className="mr-1.5 h-4 w-4" />
            <span className="hidden sm:inline">Add Investment</span>
            <span className="sm:hidden">Add</span>
          </Button>
        </Link>
      </div>
    </header>
  );
}
