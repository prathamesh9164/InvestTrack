import type { AssetType, Currency, Market, TransactionSource, TransactionType } from "@/types/transaction";

export type ValuationStatus = "AVAILABLE" | "MISSING_PRICE" | "MISSING_FX_RATE";
export type ValuationCompleteness = "COMPLETE" | "PARTIAL" | "UNAVAILABLE" | "EMPTY";

export interface PortfolioSummary {
  currency: "INR";
  total_invested_capital_inr: string;
  current_market_value_inr: string | null;
  realized_pnl_inr: string;
  unrealized_pnl_inr: string | null;
  total_pnl_inr: string | null;
  overall_return_percentage: string | null;
  held_assets_count: number;
  missing_price_count: number;
  missing_fx_count: number;
  valuation_completeness: ValuationCompleteness;
  usd_inr_rate: string | null;
  usd_inr_rate_date: string | null;
}

export interface InrValuation {
  invested_capital_inr: string;
  market_value_inr: string | null;
  realized_pnl_inr: string;
  unrealized_pnl_inr: string | null;
  total_pnl_inr: string | null;
  fx_rate_used: string | null;
  fx_rate_date: string | null;
}

export interface PortfolioHolding {
  asset_id: string;
  asset_name: string;
  symbol: string;
  asset_category: AssetType;
  market: Market;
  exchange: string;
  currency: Currency;
  quantity: string;
  weighted_average_cost: string;
  remaining_cost_basis: string;
  remaining_cost_basis_inr: string;
  latest_market_price: string | null;
  market_price_date: string | null;
  market_price_source: string | null;
  market_price_data_type?: string | null;
  is_stale_price?: boolean;
  current_market_value: string | null;
  realized_pnl: string;
  realized_pnl_inr: string;
  unrealized_pnl: string | null;
  total_pnl: string | null;
  return_percentage: string | null;
  inr_valuation: InrValuation;
  valuation_status: ValuationStatus;
}

export interface HoldingTransactionItem {
  id: string;
  transaction_type: TransactionType;
  transaction_date: string;
  quantity: string;
  unit_price: string;
  brokerage: string;
  taxes: string;
  other_charges: string;
  gross_value: string;
  total_charges: string;
  net_value: string;
  currency: Currency;
  exchange_rate_to_inr: string;
  source: TransactionSource;
  notes: string;
}

export interface HoldingDetailResponse {
  holding: PortfolioHolding;
  breakdown: {
    buy_count: number;
    sell_count: number;
    total_bought_quantity: string;
    total_sold_quantity: string;
    total_buy_cost: string;
    total_sell_proceeds: string;
  };
  transactions: HoldingTransactionItem[];
}

export interface AllocationBucket {
  label: string;
  market_value_inr: string;
  percentage: string;
}

export interface AssetAllocationItem {
  asset_id: string;
  symbol: string;
  asset_name: string;
  market_value_inr: string;
  percentage: string;
}

export interface PortfolioAllocationResponse {
  total_valued_market_value_inr: string;
  excluded_unvalued_assets_count: number;
  by_category: AllocationBucket[];
  by_market: AllocationBucket[];
  by_asset: AssetAllocationItem[];
}
