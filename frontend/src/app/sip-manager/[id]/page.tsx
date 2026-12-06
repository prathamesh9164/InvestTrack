"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, History, Pause, Play, RefreshCw, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { sipService } from "@/services/sipService";
import { formatCurrency, formatPnL, formatQuantity } from "@/lib/formatters";
import type {
  ReconcileConfirmItem,
  ReconciliationPreviewResponse,
  SIPInstallment,
  SIPPlan,
} from "@/types/mutualFund";

interface EditableReconcileRow {
  installment_id: string;
  due_date: string;
  status: SIPInstallment["status"];
  action: "EXECUTE" | "SKIP" | "FAIL" | "IGNORE";
  execution_date: string;
  actual_amount: string;
  nav: string;
  nav_observation_date: string | null;
  nav_source: string | null;
  nav_status: string;
  notes: string;
}

export default function SipDetailPage() {
  const params = useParams<{ id: string }>();
  const sipId = params?.id;
  const { showToast } = useToast();

  const [plan, setPlan] = useState<SIPPlan | null>(null);
  const [installments, setInstallments] = useState<SIPInstallment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // Plan action confirmation
  const [planAction, setPlanAction] = useState<"pause" | "resume" | "cancel" | null>(null);
  const [busy, setBusy] = useState(false);

  // Single execute modal
  const [execTarget, setExecTarget] = useState<SIPInstallment | null>(null);
  const [execDate, setExecDate] = useState("");
  const [execAmount, setExecAmount] = useState("");
  const [execNav, setExecNav] = useState("");
  const [execUnitsOverride, setExecUnitsOverride] = useState("");
  const [execNotes, setExecNotes] = useState("");

  // Skip / Fail modal
  const [statusTarget, setStatusTarget] = useState<{
    installment: SIPInstallment;
    action: "skip" | "fail";
  } | null>(null);
  const [statusNote, setStatusNote] = useState("");

  // Historical Reconciliation state
  const [reconcilePreview, setReconcilePreview] =
    useState<ReconciliationPreviewResponse | null>(null);
  const [reconcileRows, setReconcileRows] = useState<EditableReconcileRow[]>([]);
  const [loadingReconcile, setLoadingReconcile] = useState(false);
  const [showReconcileConfirm, setShowReconcileConfirm] = useState(false);

  // Extend Schedule modal state
  const [showExtendModal, setShowExtendModal] = useState(false);
  const [extendMonths, setExtendMonths] = useState("12");
  const [extendEndDate, setExtendEndDate] = useState("");
  const [extendError, setExtendError] = useState<string | null>(null);

  const loadAll = useCallback(() => {
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (!sipId) return;
    let active = true;
    Promise.all([sipService.getById(sipId), sipService.getInstallments(sipId)])
      .then(([p, inst]) => {
        if (!active) return;
        setPlan(p);
        setInstallments(inst.results);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load SIP plan.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sipId, refreshTick]);

  const handlePlanAction = async () => {
    if (!plan || !planAction) return;
    setBusy(true);
    try {
      if (planAction === "pause") await sipService.pause(plan.id);
      if (planAction === "resume") await sipService.resume(plan.id);
      if (planAction === "cancel") await sipService.cancel(plan.id);
      showToast(`SIP plan ${planAction}d.`);
      setPlanAction(null);
      loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Action failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const openExtendModal = () => {
    if (!plan) return;
    setExtendMonths("12");
    setExtendEndDate(plan.end_date ?? "");
    setExtendError(null);
    setShowExtendModal(true);
  };

  const handleExtendSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!plan) return;
    const monthsNum = Number(extendMonths);
    if (!Number.isInteger(monthsNum) || monthsNum < 1 || monthsNum > 60) {
      setExtendError("Additional months must be a whole number between 1 and 60.");
      return;
    }
    setBusy(true);
    setExtendError(null);
    try {
      const res = await sipService.generateInstallments(plan.id, {
        additional_months: monthsNum,
        new_end_date: extendEndDate.trim() ? extendEndDate.trim() : null,
      });
      if (res.generated_count === 0) {
        const reasonMsg =
          res.restriction_reason === "total_planned_installments"
            ? `No new installments generated: SIP reached total planned installments limit (${plan.total_planned_installments}).`
            : res.restriction_reason === "end_date"
              ? `No new installments generated: SIP end date (${res.end_date ?? plan.end_date}) restricts further extension.`
              : "No new installments were generated for the selected period.";
        showToast(reasonMsg, "error");
      } else {
        showToast(
          `Extended schedule by ${res.generated_count} installment(s) through ${res.last_installment_date ?? "updated horizon"}.`
        );
      }
      setShowExtendModal(false);
      loadAll();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Schedule extension failed.";
      setExtendError(msg);
      showToast(msg, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadReconciliation = async () => {
    if (!plan) return;
    setLoadingReconcile(true);
    try {
      const preview = await sipService.previewReconciliation(plan.id, true);
      setReconcilePreview(preview);
      setReconcileRows(
        preview.rows
          .filter((r) => r.status === "SCHEDULED")
          .map((r) => ({
            installment_id: r.installment_id,
            due_date: r.due_date,
            status: r.status,
            action: r.nav_status === "HOLIDAY_SHIFTED" ? "SKIP" : "IGNORE",
            execution_date: r.execution_date,
            actual_amount: r.actual_amount,
            nav: r.nav ?? "",
            nav_observation_date: r.nav_observation_date,
            nav_source: r.nav_source,
            nav_status: r.nav_status,
            notes: r.notes,
          }))
      );
      if (preview.nav_warning) {
        showToast(preview.nav_warning, "error");
      } else {
        showToast(
          `Loaded ${preview.pending_reconciliation_count} pending historical installment(s).`
        );
      }
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.message : "Failed to load historical reconciliation.",
        "error"
      );
    } finally {
      setLoadingReconcile(false);
    }
  };

  const updateReconcileRow = (id: string, patch: Partial<EditableReconcileRow>) => {
    setReconcileRows((prev) =>
      prev.map((row) => (row.installment_id === id ? { ...row, ...patch } : row))
    );
  };

  const pendingConfirmItems: ReconcileConfirmItem[] = reconcileRows
    .filter((r) => r.action !== "IGNORE")
    .map((r) => ({
      installment_id: r.installment_id,
      action: r.action as "EXECUTE" | "SKIP" | "FAIL",
      execution_date: r.execution_date,
      actual_amount: r.actual_amount,
      nav: r.nav || undefined,
      notes: r.notes,
    }));

  const handleConfirmReconciliation = async () => {
    if (!plan || pendingConfirmItems.length === 0) return;
    for (const item of pendingConfirmItems) {
      if (item.action === "EXECUTE") {
        if (!item.execution_date || !(Number(item.actual_amount) > 0) || !(Number(item.nav) > 0)) {
          showToast(
            "Every row marked Confirm Executed requires a valid date, amount > 0, and NAV > 0.",
            "error"
          );
          return;
        }
      }
    }
    setBusy(true);
    try {
      const res = await sipService.confirmReconciliation(plan.id, pendingConfirmItems);
      showToast(
        `Reconciled: ${res.executed_count} executed, ${res.skipped_count} skipped, ${res.failed_count} failed.`
      );
      setShowReconcileConfirm(false);
      setReconcilePreview(null);
      setReconcileRows([]);
      loadAll();
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.message : "Reconciliation confirmation failed.",
        "error"
      );
    } finally {
      setBusy(false);
    }
  };

  const openExecuteModal = (inst: SIPInstallment) => {
    setExecTarget(inst);
    setExecDate(inst.due_date);
    setExecAmount(inst.expected_amount);
    setExecNav("");
    setExecUnitsOverride("");
    setExecNotes("");
  };

  const handleExecuteSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!execTarget) return;
    setBusy(true);
    try {
      await sipService.executeInstallment(execTarget.id, {
        execution_date: execDate,
        actual_amount: execAmount,
        nav: execNav,
        units_allotted: execUnitsOverride.trim() || null,
        notes: execNotes,
      });
      showToast("SIP installment executed and BUY transaction recorded.");
      setExecTarget(null);
      loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Execution failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleSkipOrFail = async () => {
    if (!statusTarget) return;
    setBusy(true);
    try {
      if (statusTarget.action === "skip") {
        await sipService.skipInstallment(statusTarget.installment.id, statusNote);
        showToast("Installment marked as SKIPPED.");
      } else {
        await sipService.failInstallment(statusTarget.installment.id, statusNote);
        showToast("Installment marked as FAILED.");
      }
      setStatusTarget(null);
      setStatusNote("");
      loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Action failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading SIP plan...</div>;
  }

  if (error || !plan) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error ?? "SIP plan not found."}
        </div>
        <Link href="/sip-manager" className="text-sm text-primary hover:underline">
          Back to SIP Manager
        </Link>
      </div>
    );
  }

  const computedExecUnits =
    Number(execAmount) > 0 && Number(execNav) > 0
      ? (Number(execAmount) / Number(execNav)).toFixed(6)
      : "—";

  return (
    <section className="mx-auto max-w-7xl space-y-6">
      <header className="flex flex-col gap-3 border-b pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            href="/sip-manager"
            className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to SIP Manager
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight">
            {plan.name || plan.scheme_name}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {plan.scheme_name} ({plan.scheme_code}) · Day {plan.installment_day} · Status:{" "}
            <strong>{plan.status}</strong>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleLoadReconciliation}
            disabled={loadingReconcile || busy}
          >
            <History className="mr-1.5 h-3.5 w-3.5" />
            {loadingReconcile
              ? "Fetching Historical NAVs..."
              : `Reconcile Historical (${plan.historical_pending_count})`}
          </Button>
          {plan.status === "ACTIVE" && (
            <>
              <Button variant="outline" size="sm" onClick={openExtendModal} disabled={busy}>
                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                Extend Schedule
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPlanAction("pause")}
                disabled={busy}
              >
                <Pause className="mr-1.5 h-3.5 w-3.5" />
                Pause
              </Button>
            </>
          )}
          {plan.status === "PAUSED" && (
            <Button size="sm" onClick={() => setPlanAction("resume")} disabled={busy}>
              <Play className="mr-1.5 h-3.5 w-3.5" />
              Resume
            </Button>
          )}
          {(plan.status === "ACTIVE" || plan.status === "PAUSED") && (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setPlanAction("cancel")}
              disabled={busy}
            >
              <XCircle className="mr-1.5 h-3.5 w-3.5" />
              Cancel SIP
            </Button>
          )}
        </div>
      </header>

      {/* SIP Dashboard Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Total SIP Invested</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {formatCurrency(plan.total_invested_amount, plan.currency)}
          </p>
        </div>
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Accumulated Units</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {formatQuantity(plan.total_accumulated_units)}
          </p>
        </div>
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Current NAV</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {plan.current_nav ? formatCurrency(plan.current_nav, plan.currency) : "Missing"}
          </p>
          {plan.current_nav_date && (
            <p className="text-[10px] text-muted-foreground">{plan.current_nav_date}</p>
          )}
        </div>
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Current Value</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {plan.current_market_value !== null
              ? formatCurrency(plan.current_market_value, plan.currency)
              : "Unavailable"}
          </p>
        </div>
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Unrealized P&amp;L</p>
          <p
            className={`mt-1 font-mono text-lg font-semibold ${
              plan.unrealized_pnl === null
                ? "text-muted-foreground"
                : Number(plan.unrealized_pnl) >= 0
                  ? "text-emerald-600"
                  : "text-rose-600"
            }`}
          >
            {formatPnL(plan.unrealized_pnl, plan.currency)}
          </p>
        </div>
        <div className="rounded-xl border bg-card p-4 shadow-xs">
          <p className="text-xs text-muted-foreground">Executed / Upcoming</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {plan.executed_count} / {plan.scheduled_count}
          </p>
          <p className="text-[10px] text-muted-foreground">
            Next: {plan.next_installment_date ?? "—"}
          </p>
        </div>
      </div>

      {/* Historical Reconciliation Panel */}
      {reconcilePreview && (
        <div className="space-y-4 rounded-xl border bg-card p-5 shadow-xs">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-base font-semibold">
                Historical Installment Reconciliation
              </h2>
              <p className="text-xs text-muted-foreground">
                Matched against MFapi.in &amp; stored NAV history ({reconcilePreview.nav_records_fetched}{" "}
                new NAV record(s) cached). Only confirmed EXECUTE rows create BUY transactions.
              </p>
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setReconcilePreview(null);
                  setReconcileRows([]);
                }}
              >
                Close
              </Button>
              <Button
                size="sm"
                disabled={pendingConfirmItems.length === 0 || busy}
                onClick={() => setShowReconcileConfirm(true)}
              >
                Confirm ({pendingConfirmItems.length})
              </Button>
            </div>
          </div>

          {reconcileRows.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              All historical installments up to today are already reconciled.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-left text-xs">
                <thead className="border-b bg-muted/50 uppercase text-muted-foreground">
                  <tr>
                    <th className="px-2.5 py-2">Due Date</th>
                    <th className="px-2.5 py-2">Action</th>
                    <th className="px-2.5 py-2">Payment Date</th>
                    <th className="px-2.5 py-2">Amount (INR)</th>
                    <th className="px-2.5 py-2">NAV (Editable)</th>
                    <th className="px-2.5 py-2">NAV Match</th>
                    <th className="px-2.5 py-2 text-right">Est. Units</th>
                    <th className="px-2.5 py-2">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {reconcileRows.map((row) => {
                    const estUnits =
                      Number(row.actual_amount) > 0 && Number(row.nav) > 0
                        ? (Number(row.actual_amount) / Number(row.nav)).toFixed(6)
                        : "—";
                    return (
                      <tr key={row.installment_id}>
                        <td className="px-2.5 py-2 font-mono">{row.due_date}</td>
                        <td className="px-2.5 py-2">
                          <select
                            value={row.action}
                            onChange={(e) =>
                              updateReconcileRow(row.installment_id, {
                                action: e.target.value as EditableReconcileRow["action"],
                              })
                            }
                            className="rounded border bg-background px-2 py-1 text-xs"
                          >
                            <option value="EXECUTE">Confirm Executed</option>
                            <option value="SKIP">Mark Skipped</option>
                            <option value="FAIL">Mark Failed</option>
                            <option value="IGNORE">Leave Pending</option>
                          </select>
                        </td>
                        <td className="px-2.5 py-2">
                          <input
                            type="date"
                            value={row.execution_date}
                            onChange={(e) =>
                              updateReconcileRow(row.installment_id, {
                                execution_date: e.target.value,
                              })
                            }
                            className="rounded border bg-background px-2 py-1 text-xs"
                          />
                        </td>
                        <td className="px-2.5 py-2">
                          <input
                            type="number"
                            step="any"
                            value={row.actual_amount}
                            onChange={(e) =>
                              updateReconcileRow(row.installment_id, {
                                actual_amount: e.target.value,
                              })
                            }
                            className="w-24 rounded border bg-background px-2 py-1 text-xs font-mono"
                          />
                        </td>
                        <td className="px-2.5 py-2">
                          <input
                            type="number"
                            step="any"
                            value={row.nav}
                            placeholder="Enter NAV"
                            onChange={(e) =>
                              updateReconcileRow(row.installment_id, { nav: e.target.value })
                            }
                            className="w-24 rounded border bg-background px-2 py-1 text-xs font-mono"
                          />
                        </td>
                        <td className="px-2.5 py-2">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              row.nav_status === "EXACT"
                                ? "bg-emerald-100 text-emerald-800"
                                : row.nav_status === "HOLIDAY_SHIFTED"
                                  ? "bg-blue-100 text-blue-800"
                                  : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {row.nav_status}
                          </span>
                          {row.nav_observation_date && (
                            <div className="text-[10px] text-muted-foreground">
                              {row.nav_observation_date} ({row.nav_source})
                            </div>
                          )}
                        </td>
                        <td className="px-2.5 py-2 text-right font-mono">{estUnits}</td>
                        <td className="px-2.5 py-2">
                          <input
                            type="text"
                            value={row.notes}
                            placeholder="Optional"
                            onChange={(e) =>
                              updateReconcileRow(row.installment_id, { notes: e.target.value })
                            }
                            className="w-28 rounded border bg-background px-2 py-1 text-xs"
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Installments Schedule & History Table */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold">Installment Schedule &amp; History</h2>
        <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-3 py-2.5">Due Date</th>
                <th className="px-3 py-2.5">Period</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">Expected</th>
                <th className="px-3 py-2.5 text-right">Actual</th>
                <th className="px-3 py-2.5 text-right">NAV</th>
                <th className="px-3 py-2.5 text-right">Units</th>
                <th className="px-3 py-2.5">Notes / Tx</th>
                <th className="px-3 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {installments.map((inst) => (
                <tr key={inst.id} className="hover:bg-muted/30">
                  <td className="px-3 py-2.5 font-mono text-xs">{inst.due_date}</td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">
                    {inst.is_historical ? "Historical" : "Upcoming"}
                  </td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                        inst.status === "EXECUTED"
                          ? "bg-emerald-100 text-emerald-800"
                          : inst.status === "SCHEDULED"
                            ? "bg-blue-100 text-blue-800"
                            : inst.status === "SKIPPED"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-rose-100 text-rose-800"
                      }`}
                    >
                      {inst.status}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {formatCurrency(inst.expected_amount, plan.currency)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {inst.actual_amount ? formatCurrency(inst.actual_amount, plan.currency) : "—"}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {inst.nav ? formatCurrency(inst.nav, plan.currency) : "—"}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-xs">
                    {inst.units_allotted ? formatQuantity(inst.units_allotted) : "—"}
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">
                    {inst.transaction ? (
                      <Link
                        href={`/transactions/${inst.transaction}`}
                        className="text-primary hover:underline"
                      >
                        View Tx
                      </Link>
                    ) : (
                      inst.notes || "—"
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    {inst.status === "SCHEDULED" ? (
                      <div className="inline-flex gap-1.5">
                        <Button size="sm" onClick={() => openExecuteModal(inst)}>
                          Execute
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setStatusTarget({ installment: inst, action: "skip" });
                            setStatusNote("");
                          }}
                        >
                          Skip
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() => {
                            setStatusTarget({ installment: inst, action: "fail" });
                            setStatusNote("");
                          }}
                        >
                          Fail
                        </Button>
                      </div>
                    ) : (
                      <span className="text-xs text-muted-foreground">
                        {inst.execution_date ?? "Closed"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Single Execute Modal */}
      {execTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleExecuteSubmit}
            className="w-full max-w-md space-y-4 rounded-lg border bg-card p-6 text-sm shadow-xl"
          >
            <h2 className="text-lg font-semibold">
              Execute Installment ({execTarget.due_date})
            </h2>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">
                  Actual Investment Date
                </label>
                <input
                  type="date"
                  required
                  value={execDate}
                  onChange={(e) => setExecDate(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs text-muted-foreground">
                    Actual Amount (INR)
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0.01"
                    required
                    value={execAmount}
                    onChange={(e) => setExecAmount(e.target.value)}
                    className="w-full rounded-md border bg-background px-3 py-2"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-muted-foreground">NAV</label>
                  <input
                    type="number"
                    step="any"
                    min="0.000001"
                    required
                    value={execNav}
                    onChange={(e) => setExecNav(e.target.value)}
                    className="w-full rounded-md border bg-background px-3 py-2"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">
                  Units Override (Auto: {computedExecUnits})
                </label>
                <input
                  type="number"
                  step="any"
                  value={execUnitsOverride}
                  onChange={(e) => setExecUnitsOverride(e.target.value)}
                  placeholder="Optional"
                  className="w-full rounded-md border bg-background px-3 py-2"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">Notes</label>
                <input
                  type="text"
                  value={execNotes}
                  onChange={(e) => setExecNotes(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setExecTarget(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={busy}>
                {busy ? "Recording..." : "Execute & Record BUY"}
              </Button>
            </div>
          </form>
        </div>
      )}

      {/* Skip / Fail Modal */}
      {statusTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-lg border bg-card p-6 text-sm shadow-xl">
            <h2 className="text-lg font-semibold">
              Mark Installment as {statusTarget.action.toUpperCase()}
            </h2>
            <p className="text-xs text-muted-foreground">
              Due date: {statusTarget.installment.due_date}. This will not create any ledger transaction.
            </p>
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">
                Reason / Notes {statusTarget.action === "fail" ? "(Recommended)" : "(Optional)"}
              </label>
              <input
                type="text"
                value={statusNote}
                onChange={(e) => setStatusNote(e.target.value)}
                placeholder="e.g. Insufficient bank balance"
                className="w-full rounded-md border bg-background px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setStatusTarget(null)}>
                Cancel
              </Button>
              <Button
                variant={statusTarget.action === "fail" ? "destructive" : "default"}
                onClick={handleSkipOrFail}
                disabled={busy}
              >
                Confirm {statusTarget.action.toUpperCase()}
              </Button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(planAction)}
        title={`${planAction ? planAction.toUpperCase() : ""} SIP Plan`}
        description={
          planAction === "cancel"
            ? "Cancel this SIP plan? Future scheduled installments will not be generated, while past transactions remain preserved."
            : planAction === "pause"
              ? "Pause this SIP plan? No new installments will be generated while paused."
              : "Resume this SIP plan and generate upcoming scheduled installments?"
        }
        confirmLabel="Confirm"
        destructive={planAction === "cancel"}
        isLoading={busy}
        onConfirm={handlePlanAction}
        onCancel={() => setPlanAction(null)}
      />

      <ConfirmDialog
        open={showReconcileConfirm}
        title="Confirm Historical SIP Reconciliation"
        description={`Apply reconciliation to ${pendingConfirmItems.length} historical installment(s)? Only rows marked "Confirm Executed" will create BUY transactions in the ledger.`}
        confirmLabel="Confirm Reconciliation"
        isLoading={busy}
        onConfirm={handleConfirmReconciliation}
        onCancel={() => setShowReconcileConfirm(false)}
      />

      {/* Extend Schedule Dialog */}
      {showExtendModal && (() => {
        const lastInstallmentDate =
          installments.length > 0
            ? installments[installments.length - 1].due_date
            : null;
        const parsedMonths = Number(extendMonths);
        const validMonths =
          Number.isInteger(parsedMonths) && parsedMonths >= 1 && parsedMonths <= 60
            ? parsedMonths
            : 0;

        const todayIso = new Intl.DateTimeFormat("en-CA", {
          timeZone: "Asia/Kolkata",
        }).format(new Date());
        let baseAnchor = plan.start_date > todayIso ? plan.start_date : todayIso;
        if (lastInstallmentDate && lastInstallmentDate > baseAnchor) {
          baseAnchor = lastInstallmentDate;
        }

        const addMonthsIso = (isoDate: string, monthsToAdd: number): string => {
          const [y, m, d] = isoDate.split("-").map(Number);
          const total = y * 12 + (m - 1) + monthsToAdd;
          const ny = Math.floor(total / 12);
          const nm = (total % 12) + 1;
          const lastDay = new Date(ny, nm, 0).getDate();
          const nd = Math.min(d || plan.installment_day, lastDay);
          return `${ny}-${String(nm).padStart(2, "0")}-${String(nd).padStart(2, "0")}`;
        };

        const rawProjected = validMonths > 0 ? addMonthsIso(baseAnchor, validMonths) : baseAnchor;
        const effectiveEnd = extendEndDate.trim() || plan.end_date || null;
        const projectedEnd =
          effectiveEnd && effectiveEnd < rawProjected ? effectiveEnd : rawProjected;

        let expectedAdditional = 0;
        if (validMonths > 0) {
          const existingDates = new Set(installments.map((inst) => inst.due_date));
          const loopStart = lastInstallmentDate ?? plan.start_date;
          const [ly, lm] = loopStart.split("-").map(Number);
          let cy = ly;
          let cm = lm;
          while (true) {
            const lastDay = new Date(cy, cm, 0).getDate();
            const due = `${cy}-${String(cm).padStart(2, "0")}-${String(Math.min(plan.installment_day, lastDay)).padStart(2, "0")}`;
            if (due > projectedEnd) break;
            if (due >= plan.start_date && !existingDates.has(due)) {
              expectedAdditional += 1;
            }
            if (cm === 12) {
              cy += 1;
              cm = 1;
            } else {
              cm += 1;
            }
          }
          if (plan.total_planned_installments !== null) {
            const remainingCap = Math.max(
              0,
              plan.total_planned_installments - plan.total_installments
            );
            expectedAdditional = Math.min(expectedAdditional, remainingCap);
          }
        }

        return (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
            role="dialog"
            aria-modal="true"
          >
            <form
              onSubmit={handleExtendSubmit}
              className="w-full max-w-md space-y-4 rounded-lg border bg-card p-6 text-sm shadow-xl"
            >
              <h2 className="text-lg font-semibold">Extend SIP Schedule</h2>

              <div className="rounded-md border bg-muted/40 p-3 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Current Last Installment:</span>
                  <span className="font-mono font-medium">{lastInstallmentDate ?? "None"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Current SIP End Date:</span>
                  <span className="font-mono font-medium">{plan.end_date ?? "Open-ended"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Total Planned Installments:</span>
                  <span className="font-mono font-medium">
                    {plan.total_planned_installments !== null
                      ? `${plan.total_installments} / ${plan.total_planned_installments}`
                      : `${plan.total_installments} (Unlimited)`}
                  </span>
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs text-muted-foreground">
                    Additional Months (1–60)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={60}
                    required
                    value={extendMonths}
                    onChange={(e) => setExtendMonths(e.target.value)}
                    disabled={busy}
                    className="w-full rounded-md border bg-background px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-muted-foreground">
                    Update SIP End Date (Optional)
                  </label>
                  <input
                    type="date"
                    value={extendEndDate}
                    min={plan.end_date ?? plan.start_date}
                    onChange={(e) => setExtendEndDate(e.target.value)}
                    disabled={busy}
                    className="w-full rounded-md border bg-background px-3 py-2 font-mono"
                  />
                </div>
              </div>

              <div className="rounded-md border border-blue-200 bg-blue-50/60 p-3 text-xs space-y-1">
                <p className="font-semibold text-blue-950">Extension Preview</p>
                <div className="flex justify-between">
                  <span className="text-blue-900">Current Last Date:</span>
                  <span className="font-mono">{lastInstallmentDate ?? "None"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-blue-900">Requested Extension:</span>
                  <span className="font-mono">{validMonths} month(s)</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-blue-900">Projected Horizon / End Date:</span>
                  <span className="font-mono">{projectedEnd}</span>
                </div>
                <div className="flex justify-between font-semibold text-blue-950">
                  <span>Expected New Installments:</span>
                  <span className="font-mono">{expectedAdditional}</span>
                </div>
              </div>

              {extendError && (
                <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {extendError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setShowExtendModal(false)}
                  disabled={busy}
                >
                  Cancel
                </Button>
                <Button type="submit" disabled={busy || validMonths < 1}>
                  {busy ? "Extending..." : "Confirm Extension"}
                </Button>
              </div>
            </form>
          </div>
        );
      })()}
    </section>
  );
}
