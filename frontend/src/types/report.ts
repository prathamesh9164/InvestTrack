export type ReportType =
  | "portfolio_summary"
  | "holdings"
  | "transactions"
  | "realized_pnl"
  | "mutual_funds"
  | "sips"
  | "performance";

export interface ReportFilterParams {
  period?: string;
  start_date?: string;
  end_date?: string;
  market?: string;
  asset_category?: string;
  asset_id?: string;
  transaction_type?: string;
}

export interface GenericReportResponse {
  report_type: ReportType;
  generated_at: string;
  reporting_period: string;
  count?: number;
  summary?: Record<string, string | number | null>;
  rows?: Record<string, unknown>[];
  total_realized_pnl_inr?: string;
}
