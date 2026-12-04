"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { LineChart } from "lucide-react";

export interface HistoricalSnapshotPoint {
  date: string;
  market_value_inr: number;
  invested_capital_inr: number;
}

interface PerformanceChartProps {
  data?: HistoricalSnapshotPoint[];
}

export function PerformanceChart({ data = [] }: PerformanceChartProps) {
  return (
    <div className="flex h-full flex-col rounded-xl border bg-card p-5 shadow-xs">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">Portfolio Performance</h3>
          <p className="text-xs text-muted-foreground">
            Historical market value vs invested capital (INR)
          </p>
        </div>
      </div>

      {data.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-lg border border-dashed bg-muted/20 p-8 text-center">
          <LineChart className="mb-2 h-8 w-8 text-muted-foreground/60" />
          <p className="text-sm font-medium text-foreground">
            Historical performance unavailable
          </p>
          <p className="mt-1 max-w-sm text-xs text-muted-foreground">
            Daily portfolio snapshots are not enabled in this phase. Historical performance
            charts will populate automatically once daily snapshot tracking is implemented.
          </p>
        </div>
      ) : (
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="market_value_inr"
                stroke="#0f172a"
                fill="#0f172a"
                fillOpacity={0.12}
                name="Market Value"
              />
              <Area
                type="monotone"
                dataKey="invested_capital_inr"
                stroke="#10b981"
                fill="#10b981"
                fillOpacity={0.08}
                name="Invested Capital"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
