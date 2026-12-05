"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Eye, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/apiClient";
import { sipService } from "@/services/sipService";
import { formatCurrency } from "@/lib/formatters";
import type { SIPPlan } from "@/types/mutualFund";

function statusBadge(status: SIPPlan["status"]): string {
  switch (status) {
    case "ACTIVE":
      return "bg-emerald-100 text-emerald-800";
    case "PAUSED":
      return "bg-amber-100 text-amber-800";
    case "COMPLETED":
      return "bg-blue-100 text-blue-800";
    case "CANCELLED":
      return "bg-rose-100 text-rose-800";
  }
}

export default function SipManagerPage() {
  const [plans, setPlans] = useState<SIPPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    sipService
      .list()
      .then((res) => {
        setPlans(res.results);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load SIP plans.");
      })
      .finally(() => setLoading(false));
  }, []);

  const metrics = useMemo(() => {
    let activeCount = 0;
    let monthlyCommitment = 0;
    let totalInvested = 0;
    let executed = 0;
    let upcoming = 0;
    let skippedOrFailed = 0;

    for (const p of plans) {
      if (p.status === "ACTIVE") {
        activeCount += 1;
        monthlyCommitment += Number(p.monthly_amount) || 0;
      }
      totalInvested += Number(p.total_invested_amount) || 0;
      executed += p.executed_count;
      upcoming += p.scheduled_count;
      skippedOrFailed += p.skipped_count + p.failed_count;
    }

    return {
      activeCount,
      monthlyCommitment,
      totalInvested,
      executed,
      upcoming,
      skippedOrFailed,
    };
  }, [plans]);

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-7xl space-y-6"
    >
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">SIP Manager</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage Systematic Investment Plans, scheduled installments, and executions.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/mutual-funds/statement-import">
            <Button variant="outline">Import AMC Statement</Button>
          </Link>
          <Link href="/sip-manager/add">
            <Button>
              <Plus className="mr-2 h-4 w-4" />
              Create SIP Plan
            </Button>
          </Link>
        </div>
      </header>

      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Active SIPs</p>
          <p className="mt-1 text-lg font-semibold">{metrics.activeCount}</p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Monthly Commitment</p>
          <p className="mt-1 text-lg font-semibold">
            {formatCurrency(metrics.monthlyCommitment, "INR")}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Invested via SIPs</p>
          <p className="mt-1 text-lg font-semibold">
            {formatCurrency(metrics.totalInvested, "INR")}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Executed Installments</p>
          <p className="mt-1 text-lg font-semibold text-emerald-600">{metrics.executed}</p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Upcoming Scheduled</p>
          <p className="mt-1 text-lg font-semibold">{metrics.upcoming}</p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Skipped / Failed</p>
          <p className="mt-1 text-lg font-semibold text-amber-600">{metrics.skippedOrFailed}</p>
        </div>
      </div>

      {/* Table */}
      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error}
        </div>
      ) : loading ? (
        <div className="rounded-lg border bg-card p-10 text-center text-sm text-muted-foreground">
          Loading SIP plans...
        </div>
      ) : plans.length === 0 ? (
        <div className="rounded-lg border border-dashed bg-card p-12 text-center">
          <p className="text-sm text-muted-foreground">No SIP plans configured yet.</p>
          <Link href="/sip-manager/add" className="mt-4 inline-block">
            <Button size="sm">Create First SIP Plan</Button>
          </Link>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-3 py-3">Scheme / Label</th>
                <th className="px-3 py-3 text-right">SIP Amount</th>
                <th className="px-3 py-3 text-center">Day</th>
                <th className="px-3 py-3">Start Date</th>
                <th className="px-3 py-3">Next Installment</th>
                <th className="px-3 py-3 text-right">Total Installments</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-3 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {plans.map((p) => (
                <tr key={p.id} className="hover:bg-muted/30">
                  <td className="px-3 py-3">
                    <Link
                      href={`/sip-manager/${p.id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {p.name || p.scheme_name}
                    </Link>
                    <div className="text-xs text-muted-foreground">
                      {p.scheme_name} ({p.scheme_code})
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {formatCurrency(p.monthly_amount, p.currency)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-center font-mono text-xs">
                    {p.installment_day}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 font-mono text-xs">
                    {p.start_date}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 font-mono text-xs">
                    {p.next_installment_date ?? "—"}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right font-mono text-xs">
                    {p.executed_count} / {p.total_installments}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3">
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${statusBadge(p.status)}`}
                    >
                      {p.status}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right">
                    <Link
                      href={`/sip-manager/${p.id}`}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-primary hover:bg-accent"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Manage
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </motion.section>
  );
}
