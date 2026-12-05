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
  historical_pending_count: number;
  skipped_count: number;
  failed_count: number;
  total_invested_amount: string;
  total_accumulated_units: string;
  current_nav: string | null;
  current_nav_date: string | null;
  current_market_value: string | null;
  unrealized_pnl: string | null;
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
  is_historical: boolean;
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

export interface ReconciliationPreviewRow {
  installment_id: string;
  due_date: string;
  status: SIPInstallmentStatus;
  is_historical: boolean;
  expected_amount: string;
  actual_amount: string;
  execution_date: string;
  nav: string | null;
  nav_observation_date: string | null;
  nav_source: string | null;
  nav_status: "EXACT" | "HOLIDAY_SHIFTED" | "MISSING" | "EXECUTED";
  calculated_units: string | null;
  transaction_id: string | null;
  notes: string;
}

export interface ReconciliationPreviewResponse {
  sip_plan_id: string;
  scheme_code: string;
  scheme_name: string;
  nav_records_fetched: number;
  nav_warning: string | null;
  total_historical_installments: number;
  pending_reconciliation_count: number;
  rows: ReconciliationPreviewRow[];
}

export interface ReconcileConfirmItem {
  installment_id: string;
  action: "EXECUTE" | "SKIP" | "FAIL";
  execution_date?: string;
  actual_amount?: string;
  nav?: string;
  notes?: string;
}

export interface ReconcileConfirmResponse {
  sip_plan_id: string;
  executed_count: number;
  skipped_count: number;
  failed_count: number;
  already_processed_count: number;
}

export interface StatementPreviewRow {
  row_number: number;
  amc_name: string;
  scheme_id: string | null;
  scheme_name: string;
  scheme_code: string;
  isin: string;
  folio_number: string;
  transaction_date: string | null;
  transaction_type: "BUY" | "SELL" | null;
  investment_amount: string | null;
  units_allotted: string | null;
  statement_nav: string | null;
  calculated_nav: string | null;
  effective_nav: string | null;
  nav_source: "CALCULATED_FROM_UNITS" | "STATEMENT_NAV" | "MISSING";
  reference_number: string;
  match_status: "MATCHED_SIP_INSTALLMENT" | "UNMATCHED_NEW_TX" | "DUPLICATE" | "INVALID";
  matched_installment_id: string | null;
  matched_sip_plan_id: string | null;
  duplicate_reason: string | null;
  discrepancy_warning: string | null;
  errors: string[];
  recommended_action: "IMPORT" | "SKIP";
}

export interface StatementMissingInstallment {
  installment_id: string;
  sip_plan_id: string;
  scheme_name: string;
  due_date: string;
  expected_amount: string;
}

export interface StatementPreviewResponse {
  filename: string;
  file_type: "CSV" | "EXCEL" | "PDF";
  file_hash: string;
  headers: string[];
  suggested_mapping: Record<string, string>;
  canonical_fields: string[];
  summary: {
    total_rows: number;
    matched_sip_count: number;
    unmatched_new_count: number;
    duplicate_count: number;
    invalid_count: number;
    discrepancy_count: number;
    missing_historical_sip_count: number;
  };
  rows: StatementPreviewRow[];
  missing_historical_installments: StatementMissingInstallment[];
}

export interface StatementConfirmItem {
  action: "IMPORT" | "SKIP";
  scheme_id?: string | null;
  transaction_date?: string | null;
  transaction_type?: "BUY" | "SELL";
  investment_amount?: string | null;
  units_allotted?: string | null;
  effective_nav?: string | null;
  nav_source?: string;
  folio_number?: string;
  reference_number?: string;
  matched_installment_id?: string | null;
}

export interface StatementConfirmResponse {
  batch_id: string;
  imported_count: number;
  matched_sip_executed_count: number;
  skipped_count: number;
  duplicate_skipped_count: number;
}
