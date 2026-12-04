import { apiRequest } from "@/services/apiClient";
import type {
  Asset,
  AssetType,
  CreateAssetPayload,
  Market,
  PaginatedResponse,
} from "@/types/transaction";

export const assetService = {
  list: (params?: { asset_type?: AssetType; market?: Market; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.asset_type) qs.set("asset_type", params.asset_type);
    if (params?.market) qs.set("market", params.market);
    if (params?.search) qs.set("search", params.search);
    const query = qs.toString();
    return apiRequest<PaginatedResponse<Asset>>(`/assets/${query ? `?${query}` : ""}`);
  },

  search: (params: { q?: string; asset_type?: string; market?: string }) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.asset_type) qs.set("asset_type", params.asset_type);
    if (params.market) qs.set("market", params.market);
    const query = qs.toString();
    return apiRequest<{ results: Asset[] }>(`/assets/search/${query ? `?${query}` : ""}`);
  },

  create: (payload: CreateAssetPayload) =>
    apiRequest<Asset>("/assets/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
