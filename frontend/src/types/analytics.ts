import type { PortfolioHolding, PortfolioSummary } from "@/types/portfolio";

export type AnalyticsPeriod = "1W" | "1M" | "3M" | "6M" | "1Y" | "3Y" | "5Y" | "ALL" | "CUSTOM";

export interface AnalyticsOverview extends PortfolioSummary {
  xirr_percentage: string | null;
  xirr_status: "CALCULATED" | "INSUFFICIENT_DATA" | "CONVERGENCE_FAILED";
  xirr_reason: string;
  snapshot_count: number;
  latest_snapshot_date: string | null;
}

export interface PerformancePoint {
  snapshot_date: string;
  market_value_inr: string | null;
  cost_basis_inr: string;
  realized_pnl_inr: string;
  unrealized_pnl_inr: string | null;
  total_pnl_inr: string | null;
  external_cash_flow_inr?: string;
  valuation_completeness: string;
}

export interface AllocationHistoryPoint {
  snapshot_date: string;
  india_inr: string;
  us_inr: string;
  stock_inr: string;
  mutual_fund_inr: string;
  etf_inr: string;
}

export interface AssetPerformanceItem {
  asset_id: string;
  symbol: string;
  asset_name: string;
  asset_category: string;
  market: string;
  currency: string;
  quantity: string;
  cost_basis_inr: string;
  market_value_inr: string | null;
  realized_pnl_inr: string;
  unrealized_pnl_inr: string | null;
  return_percentage: string | null;
  xirr_percentage: string | null;
  xirr_status: string;
  xirr_reason: string;
}

export interface AssetHistoryPoint {
  snapshot_date: string;
  quantity: string;
  average_cost: string;
  market_price: string | null;
  market_value_inr: string | null;
  cost_basis_inr: string;
  unrealized_pnl_inr: string | null;
  valuation_status: string;
}

export interface AssetPerformanceDetail {
  holding: PortfolioHolding;
  xirr_percentage: string | null;
  xirr_status: string;
  xirr_reason: string;
  history: AssetHistoryPoint[];
}
