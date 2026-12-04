"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { mutualFundService } from "@/services/mutualFundService";
import { sipService } from "@/services/sipService";
import type { MutualFundScheme } from "@/types/mutualFund";

export default function AddSipPlanPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [schemes, setSchemes] = useState<MutualFundScheme[]>([]);
  const [schemeId, setSchemeId] = useState("");
  const [name, setName] = useState("");
  const [monthlyAmount, setMonthlyAmount] = useState("");
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState("");
  const [installmentDay, setInstallmentDay] = useState("5");
  const [totalPlanned, setTotalPlanned] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    mutualFundService
      .list()
      .then((res) => {
        setSchemes(res.results);
        if (res.results.length > 0) setSchemeId(res.results[0].id);
      })
      .catch(() => setSchemes([]));
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!schemeId) {
      setError("Please select a mutual fund scheme first.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await sipService.create({
        scheme_id: schemeId,
        name: name.trim(),
        monthly_amount: monthlyAmount,
        start_date: startDate,
        end_date: endDate.trim() || null,
        installment_day: Number(installmentDay),
        total_planned_installments: totalPlanned ? Number(totalPlanned) : null,
      });
      showToast("SIP Plan created and upcoming installments scheduled.");
      router.push(`/sip-manager/${created.id}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to create SIP plan.";
      setError(msg);
      showToast(msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <header className="border-b pb-4">
        <Link
          href="/sip-manager"
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to SIP Manager
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">Create SIP Plan</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure a monthly Systematic Investment Plan. Scheduled installments do not affect holdings until executed.
        </p>
      </header>

      <form onSubmit={handleSubmit} className="space-y-4 rounded-lg border bg-card p-6 text-sm">
        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-red-800">
            {error}
          </div>
        )}

        <div>
          <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
            Mutual Fund Scheme
          </label>
          <select
            required
            value={schemeId}
            onChange={(e) => setSchemeId(e.target.value)}
            className="w-full rounded-md border bg-background px-3 py-2"
          >
            {schemes.length === 0 ? (
              <option value="">No mutual fund schemes found — add one first</option>
            ) : (
              schemes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.scheme_name} ({s.scheme_code})
                </option>
              ))
            )}
          </select>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              SIP Label (Optional)
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Retirement Core SIP"
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Monthly Amount (INR)
            </label>
            <input
              type="number"
              step="any"
              min="1"
              required
              value={monthlyAmount}
              onChange={(e) => setMonthlyAmount(e.target.value)}
              placeholder="e.g. 5000"
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Start Date
            </label>
            <input
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Installment Day (1–31)
            </label>
            <input
              type="number"
              min="1"
              max="31"
              required
              value={installmentDay}
              onChange={(e) => setInstallmentDay(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              End Date (Optional)
            </label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
            Total Planned Installments (Optional)
          </label>
          <input
            type="number"
            min="1"
            value={totalPlanned}
            onChange={(e) => setTotalPlanned(e.target.value)}
            placeholder="Leave blank for ongoing"
            className="w-full rounded-md border bg-background px-3 py-2 sm:w-64"
          />
        </div>

        <div className="flex justify-end gap-2 border-t pt-4">
          <Link href="/sip-manager">
            <Button type="button" variant="outline">
              Cancel
            </Button>
          </Link>
          <Button type="submit" disabled={submitting || schemes.length === 0}>
            {submitting ? "Creating..." : "Create SIP Plan"}
          </Button>
        </div>
      </form>
    </section>
  );
}
