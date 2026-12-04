"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Pause, Play, RefreshCw, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { sipService } from "@/services/sipService";
import { formatCurrency, formatQuantity } from "@/lib/formatters";
import type { SIPInstallment, SIPPlan } from "@/types/mutualFund";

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

  // Execute installment modal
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
      await loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Action failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateMore = async () => {
    if (!plan) return;
    setBusy(true);
    try {
      const res = await sipService.generateInstallments(plan.id, 12);
      showToast(`Generated ${res.generated_count} new installment(s).`);
      await loadAll();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Generation failed.", "error");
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
      await loadAll();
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
      await loadAll();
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
    <section className="mx-auto max-w-6xl space-y-6">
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
          {plan.status === "ACTIVE" && (
            <>
              <Button variant="outline" size="sm" onClick={handleGenerateMore} disabled={busy}>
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

      {/* Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Monthly Amount</p>
          <p className="mt-1 text-lg font-semibold">
            {formatCurrency(plan.monthly_amount, plan.currency)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Total Invested via SIP</p>
          <p className="mt-1 text-lg font-semibold">
            {formatCurrency(plan.total_invested_amount, plan.currency)}
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Executed / Scheduled</p>
          <p className="mt-1 text-lg font-semibold">
            {plan.executed_count} executed · {plan.scheduled_count} upcoming
          </p>
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="text-xs text-muted-foreground">Next Installment Date</p>
          <p className="mt-1 font-mono text-lg font-semibold">
            {plan.next_installment_date ?? "—"}
          </p>
        </div>
      </div>

      {/* Installments Table */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold">Installment Schedule &amp; History</h2>
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-3 py-2.5">Due Date</th>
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

      {/* Execute Modal */}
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
    </section>
  );
}
