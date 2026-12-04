"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/ToastProvider";
import { ApiError } from "@/services/apiClient";
import { mutualFundService } from "@/services/mutualFundService";
import type { MFCategory, MFOptionType, MFPlanType, MFStatus } from "@/types/mutualFund";

export default function AddMutualFundPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [schemeName, setSchemeName] = useState("");
  const [schemeCode, setSchemeCode] = useState("");
  const [fundHouse, setFundHouse] = useState("");
  const [isin, setIsin] = useState("");
  const [category, setCategory] = useState<MFCategory>("EQUITY");
  const [planType, setPlanType] = useState<MFPlanType>("DIRECT");
  const [optionType, setOptionType] = useState<MFOptionType>("GROWTH");
  const [status, setStatus] = useState<MFStatus>("ACTIVE");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await mutualFundService.create({
        scheme_name: schemeName.trim(),
        scheme_code: schemeCode.trim().toUpperCase(),
        fund_house: fundHouse.trim(),
        isin: isin.trim() || null,
        category,
        plan_type: planType,
        option_type: optionType,
        status,
      });
      showToast(`Scheme "${created.scheme_name}" created.`);
      router.push(`/mutual-funds/${created.id}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to create scheme.";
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
          href="/mutual-funds"
          className="mb-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Mutual Funds
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">Add Mutual Fund Scheme</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Register an Indian mutual fund scheme (INR) in your portfolio catalog.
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
            Scheme Name
          </label>
          <input
            type="text"
            required
            value={schemeName}
            onChange={(e) => setSchemeName(e.target.value)}
            placeholder="e.g. Parag Parikh Flexi Cap Fund Direct Growth"
            className="w-full rounded-md border bg-background px-3 py-2"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Scheme Code / Identifier
            </label>
            <input
              type="text"
              required
              value={schemeCode}
              onChange={(e) => setSchemeCode(e.target.value)}
              placeholder="e.g. 122639"
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Fund House / AMC
            </label>
            <input
              type="text"
              required
              value={fundHouse}
              onChange={(e) => setFundHouse(e.target.value)}
              placeholder="e.g. PPFAS Mutual Fund"
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              ISIN (Optional)
            </label>
            <input
              type="text"
              value={isin}
              onChange={(e) => setIsin(e.target.value)}
              placeholder="e.g. INF879O01027"
              className="w-full rounded-md border bg-background px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Category
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value as MFCategory)}
              className="w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="EQUITY">Equity</option>
              <option value="DEBT">Debt</option>
              <option value="HYBRID">Hybrid</option>
              <option value="INDEX">Index</option>
              <option value="ELSS">ELSS</option>
              <option value="LIQUID">Liquid</option>
              <option value="OTHER">Other</option>
            </select>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Plan Type
            </label>
            <select
              value={planType}
              onChange={(e) => setPlanType(e.target.value as MFPlanType)}
              className="w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="DIRECT">Direct</option>
              <option value="REGULAR">Regular</option>
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Option Type
            </label>
            <select
              value={optionType}
              onChange={(e) => setOptionType(e.target.value as MFOptionType)}
              className="w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="GROWTH">Growth</option>
              <option value="IDCW">IDCW</option>
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase text-muted-foreground">
              Status
            </label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as MFStatus)}
              className="w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
              <option value="CLOSED">Closed</option>
            </select>
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t pt-4">
          <Link href="/mutual-funds">
            <Button type="button" variant="outline">
              Cancel
            </Button>
          </Link>
          <Button type="submit" disabled={submitting}>
            {submitting ? "Creating..." : "Create Scheme"}
          </Button>
        </div>
      </form>
    </section>
  );
}
