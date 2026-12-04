"use client";

import { useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { formatCurrency } from "@/lib/formatters";
import type { PortfolioAllocationResponse } from "@/types/portfolio";

const COLORS = ["#0f172a", "#10b981", "#3b82f6", "#f59e0b", "#6366f1", "#ec4899"];

interface AllocationDonutProps {
  allocation: PortfolioAllocationResponse | null;
}

export function AllocationDonut({ allocation }: AllocationDonutProps) {
  const [mode, setMode] = useState<"category" | "market">("category");

  const items =
    mode === "category" ? allocation?.by_category ?? [] : allocation?.by_market ?? [];

  const chartData = items.map((item) => ({
    name: item.label.replace("_", " "),
    value: Number(item.market_value_inr),
    percentage: item.percentage,
  }));

  return (
    <div className="flex h-full flex-col rounded-xl border bg-card p-5 shadow-xs">
      <div className="mb-4 flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">Asset Allocation</h3>
          <p className="text-xs text-muted-foreground">
            Based on available INR market valuations
          </p>
        </div>
        <div className="inline-flex rounded-md border bg-muted p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setMode("category")}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              mode === "category"
                ? "bg-card text-foreground shadow-xs"
                : "text-muted-foreground"
            }`}
          >
            Category
          </button>
          <button
            type="button"
            onClick={() => setMode("market")}
            className={`rounded px-2.5 py-1 font-medium transition-colors ${
              mode === "market"
                ? "bg-card text-foreground shadow-xs"
                : "text-muted-foreground"
            }`}
          >
            Market
          </button>
        </div>
      </div>

      {chartData.length === 0 ? (
        <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed bg-muted/20 p-8 text-center text-xs text-muted-foreground">
          No valued holdings available yet for allocation breakdown.
        </div>
      ) : (
        <div className="grid flex-1 items-center gap-4 sm:grid-cols-2">
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={78}
                  paddingAngle={2}
                >
                  {chartData.map((entry, idx) => (
                    <Cell key={entry.name} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  formatter={(val) => formatCurrency(Number(val ?? 0), "INR")}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <ul className="space-y-2 text-xs">
            {chartData.map((entry, idx) => (
              <li key={entry.name} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: COLORS[idx % COLORS.length] }}
                  />
                  <span className="font-medium">{entry.name}</span>
                </span>
                <span className="font-mono text-muted-foreground">
                  {entry.percentage}%
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {allocation && allocation.excluded_unvalued_assets_count > 0 && (
        <p className="mt-3 border-t pt-2 text-[11px] text-amber-700">
          {allocation.excluded_unvalued_assets_count} held asset(s) excluded due to missing market
          prices or FX rates.
        </p>
      )}
    </div>
  );
}
