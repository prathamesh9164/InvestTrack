import { apiRequest } from "@/services/apiClient";
import type {
  AllocationHistoryPoint,
  AnalyticsOverview,
  AssetPerformanceDetail,
  AssetPerformanceItem,
  PerformancePoint,
} from "@/types/analytics";

export interface PerformanceQueryParams {
  period?: string;
  start_date?: string;
  end_date?: string;
  market?: string;
  asset_category?: string;
  asset_id?: string;
}

function buildQuery(params: PerformanceQueryParams): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v) qs.set(k, v);
  });
  const str = qs.toString();
  return str ? `?${str}` : "";
}

export const analyticsService = {
  getOverview: () => apiRequest<AnalyticsOverview>("/analytics/overview/"),

  getPerformance: (params: PerformanceQueryParams) =>
    apiRequest<{ series: PerformancePoint[]; count: number }>(
      `/analytics/performance/${buildQuery(params)}`
    ),

  getAllocationHistory: (params: PerformanceQueryParams) =>
    apiRequest<{ series: AllocationHistoryPoint[] }>(
      `/analytics/allocation-history/${buildQuery(params)}`
    ),

  getAssetPerformanceList: () =>
    apiRequest<{ results: AssetPerformanceItem[] }>("/analytics/asset-performance/"),

  getAssetPerformanceDetail: (assetId: string, params: PerformanceQueryParams) =>
    apiRequest<AssetPerformanceDetail>(
      `/analytics/asset-performance/${assetId}/${buildQuery(params)}`
    ),

  generateSnapshot: (snapshotDate?: string) =>
    apiRequest<{ created: boolean; snapshot: { snapshot_date: string } }>(
      "/analytics/snapshots/generate/",
      {
        method: "POST",
        body: JSON.stringify(snapshotDate ? { snapshot_date: snapshotDate } : {}),
      }
    ),
};
