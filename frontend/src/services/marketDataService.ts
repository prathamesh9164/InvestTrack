import { apiRequest } from "@/services/apiClient";
import type { MarketDataStatusResponse } from "@/types/marketData";

export interface ExchangeRateEntry {
  id: string;
  base_currency: string;
  quote_currency: string;
  rate_date: string;
  exchange_rate: string;
  data_source: string;
}

export const marketDataService = {
  getStatus: () => apiRequest<MarketDataStatusResponse>("/market-data/status/"),
  getExchangeRates: () =>
    apiRequest<{ results: ExchangeRateEntry[] }>("/market-data/exchange-rates/"),
  getLatestUsdInrRate: async (): Promise<ExchangeRateEntry | null> => {
    const res = await apiRequest<{ results: ExchangeRateEntry[] }>(
      "/market-data/exchange-rates/"
    );
    return res.results.length > 0 ? res.results[0] : null;
  },
  syncIndia: () =>
    apiRequest<{ status: string; task_id: string }>("/market-data/sync/india/", {
      method: "POST",
    }),
  syncUS: () =>
    apiRequest<{ status: string; task_id: string }>("/market-data/sync/us/", {
      method: "POST",
    }),
  syncNav: (incremental = true) =>
    apiRequest<{ status: string; task_id: string }>("/market-data/sync/nav/", {
      method: "POST",
      body: JSON.stringify({ incremental }),
    }),
  syncExchangeRates: () =>
    apiRequest<{ status: string; task_id: string }>("/market-data/sync/exchange-rates/", {
      method: "POST",
    }),
};
