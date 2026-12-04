export interface MarketDataSyncLog {
  id: string;
  provider: "UPSTOX" | "MASSIVE" | "MFAPI" | "FRANKFURTER";
  data_category: "INDIA_STOCKS" | "US_STOCKS" | "MUTUAL_FUND_NAV" | "EXCHANGE_RATES";
  started_at: string;
  completed_at: string | null;
  status: "PENDING" | "RUNNING" | "SUCCESS" | "PARTIAL" | "FAILED" | "NOT_CONFIGURED";
  records_fetched: number;
  records_inserted: number;
  records_updated: number;
  failures_count: number;
  error_summary: string;
  celery_task_id: string;
}

export interface ProviderStatusEntry {
  provider: "UPSTOX" | "MASSIVE" | "MFAPI" | "FRANKFURTER";
  data_category: string;
  configuration_status: "CONFIGURED" | "NOT_CONFIGURED";
  data_type: string;
  last_successful_sync: string | null;
  latest_data_date: string | null;
  last_sync: MarketDataSyncLog | null;
}

export interface MarketDataStatusResponse {
  market_data_enabled: boolean;
  providers: ProviderStatusEntry[];
  freshness: {
    india_stocks_stale: boolean;
    us_stocks_stale: boolean;
    mutual_fund_nav_stale: boolean;
    exchange_rate_stale: boolean;
  };
}
