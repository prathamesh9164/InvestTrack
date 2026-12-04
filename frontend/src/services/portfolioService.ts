import { apiRequest } from "@/services/apiClient";
import type {
  HoldingDetailResponse,
  PortfolioAllocationResponse,
  PortfolioHolding,
  PortfolioSummary,
} from "@/types/portfolio";

export const portfolioService = {
  getSummary: () => apiRequest<PortfolioSummary>("/portfolio/summary/"),
  getHoldings: () => apiRequest<{ results: PortfolioHolding[] }>("/portfolio/holdings/"),
  getHoldingDetail: (assetId: string) =>
    apiRequest<HoldingDetailResponse>(`/portfolio/holdings/${assetId}/`),
  getAllocation: () => apiRequest<PortfolioAllocationResponse>("/portfolio/allocation/"),
};
