import { apiRequest } from "@/services/apiClient";
import type { MarketDataStatusResponse } from "@/types/marketData";

export const marketDataService = {
  getStatus: () => apiRequest<MarketDataStatusResponse>("/market-data/status/"),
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
