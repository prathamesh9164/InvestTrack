export type AssetType = "STOCK" | "MUTUAL_FUND" | "ETF";
export type Market = "INDIA" | "US";
export type Currency = "INR" | "USD";
export type TransactionType = "BUY" | "SELL";
export type TransactionSource = "MANUAL" | "IMPORT" | "SIP";

export interface Asset {
  id: string;
  name: string;
  asset_type: AssetType;
  market: Market;
  exchange: string;
  symbol: string;
  currency: Currency;
  isin: string | null;
  external_identifier: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CreateAssetPayload {
  name: string;
  asset_type: AssetType;
  market: Market;
  exchange: string;
  symbol: string;
  currency: Currency;
  isin?: string | null;
}

export interface TransactionAudit {
  id: string;
  transaction_id: string;
  action: "CREATE" | "UPDATE" | "DELETE";
  old_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
  changed_at: string;
}

export interface Transaction {
  id: string;
  asset: string;
  asset_detail: Asset;
  transaction_type: TransactionType;
  transaction_date: string;
  quantity: string;
  unit_price: string;
  brokerage: string;
  taxes: string;
  other_charges: string;
  currency: Currency;
  exchange_rate_to_inr: string;
  notes: string;
  source: TransactionSource;
  import_batch: string | null;
  gross_value: string;
  total_charges: string;
  net_value: string;
  is_deleted: boolean;
  deleted_at: string | null;
  created_at: string;
  updated_at: string;
  audits?: TransactionAudit[];
}

export interface TransactionPayload {
  asset: string;
  transaction_type: TransactionType;
  transaction_date: string;
  quantity: string;
  unit_price: string;
  brokerage: string;
  taxes: string;
  other_charges: string;
  currency: Currency;
  exchange_rate_to_inr: string;
  notes: string;
  source?: TransactionSource;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ImportPreviewRow {
  row_number: number;
  status: "VALID" | "INVALID" | "DUPLICATE";
  errors: string[];
  is_duplicate: boolean;
  matched_asset_id: string | null;
  asset_will_be_created: boolean;
  asset_name: string;
  asset_symbol: string;
  asset_category: string;
  market: string;
  transaction_type: string;
  transaction_date: string;
  quantity: string;
  unit_price: string;
  currency: string;
  brokerage: string;
  taxes: string;
  other_charges: string;
  exchange_rate_to_inr: string;
  notes: string;
}

export interface ImportPreviewResponse {
  filename: string;
  import_type: "CSV" | "EXCEL";
  file_hash: string;
  already_imported: boolean;
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  duplicate_rows_count: number;
  rows: ImportPreviewRow[];
}

export interface ImportErrorEntry {
  row_number: number;
  status: string;
  asset_symbol: string;
  transaction_date: string;
  reasons: string[];
}

export interface ImportBatchResponse {
  id: string;
  filename: string;
  import_type: "CSV" | "EXCEL";
  file_hash: string;
  status: string;
  total_rows: number;
  successful_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  error_report: ImportErrorEntry[];
  created_at: string;
}
