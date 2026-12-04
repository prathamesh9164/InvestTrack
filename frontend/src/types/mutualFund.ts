import type { PortfolioHolding } from "@/types/portfolio";

export type MFCategory =
  | "EQUITY"
  | "DEBT"
  | "HYBRID"
  | "INDEX"
  | "ELSS"
  | "LIQUID"
  | "OTHER";
export type MFPlanType = "DIRECT" | "REGULAR";
export type MFOptionType = "GROWTH" | "IDCW";
export type MFStatus = "ACTIVE" | "INACTIVE" | "CLOSED";

export interface MutualFundScheme {
  id: string;
  asset_id: string;
  scheme_name: string;
  scheme_code: string;
  isin: string | null;
  fund_house: string;
  category: MFCategory;
  market: "INDIA";
  currency: "INR";
  plan_type: MFPlanType;
  option_type: MFOptionType;
  status: MFStatus;
  created_at: string;
  updated_at: string;
  holding: PortfolioHolding;
  breakdown: {
    buy_count: number;
    sell_count: number;
    total_bought_quantity: string;
    total_sold_quantity: string;
    total_buy_cost: string;
    total_sell_proceeds: string;
  };
}

export interface CreateMutualFundPayload {
  scheme_name: string;
  scheme_code: string;
  isin?: string | null;
  fund_house: string;
  category: MFCategory;
  plan_type: MFPlanType;
  option_type: MFOptionType;
  status: MFStatus;
}

export interface NAVEntry {
  id: string;
  nav_date: string;
  nav: string;
  currency: "INR";
  source: string;
  fetched_at: string;
}

export interface NAVImportPreviewRow {
  row_number: number;
  status: "VALID" | "INVALID" | "DUPLICATE";
  errors: string[];
  scheme_code: string;
  scheme_id: string | null;
  nav_date: string;
  nav: string;
  source: string;
}

export interface NAVImportPreviewResponse {
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  duplicate_rows_count: number;
  rows: NAVImportPreviewRow[];
}

export type SIPStatus = "ACTIVE" | "PAUSED" | "COMPLETED" | "CANCELLED";
export type SIPInstallmentStatus = "SCHEDULED" | "EXECUTED" | "SKIPPED" | "FAILED";

export interface SIPPlan {
  id: string;
  asset: string;
  scheme_id: string;
  scheme_name: string;
  scheme_code: string;
  name: string;
  monthly_amount: string;
  currency: "INR" | "USD";
  frequency: "MONTHLY" | "WEEKLY" | "QUARTERLY";
  start_date: string;
  end_date: string | null;
  installment_day: number;
  next_installment_date: string | null;
  total_planned_installments: number | null;
  status: SIPStatus;
  total_installments: number;
  executed_count: number;
  scheduled_count: number;
  skipped_count: number;
  failed_count: number;
  total_invested_amount: string;
  created_at: string;
  updated_at: string;
}

export interface CreateSIPPayload {
  scheme_id: string;
  name?: string;
  monthly_amount: string;
  start_date: string;
  end_date?: string | null;
  installment_day: number;
  total_planned_installments?: number | null;
}

export interface SIPInstallment {
  id: string;
  sip_plan: string;
  due_date: string;
  expected_amount: string;
  actual_amount: string | null;
  execution_date: string | null;
  nav: string | null;
  units_allotted: string | null;
  status: SIPInstallmentStatus;
  transaction: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}
