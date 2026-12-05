import { apiRequest } from "@/services/apiClient";
import type {
  CreateMutualFundPayload,
  MutualFundScheme,
  NAVEntry,
  NAVImportPreviewResponse,
  NAVImportPreviewRow,
  StatementConfirmItem,
  StatementConfirmResponse,
  StatementPreviewResponse,
} from "@/types/mutualFund";
import type { Transaction } from "@/types/transaction";

export const mutualFundService = {
  list: (params?: { category?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.search) qs.set("search", params.search);
    const query = qs.toString();
    return apiRequest<{ results: MutualFundScheme[] }>(
      `/mutual-funds/${query ? `?${query}` : ""}`
    );
  },

  getById: (id: string) => apiRequest<MutualFundScheme>(`/mutual-funds/${id}/`),

  create: (payload: CreateMutualFundPayload) =>
    apiRequest<MutualFundScheme>("/mutual-funds/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  purchase: (
    id: string,
    payload: {
      investment_date: string;
      investment_amount: string;
      nav: string;
      units_allotted?: string | null;
      charges?: string;
      notes?: string;
    }
  ) =>
    apiRequest<Transaction>(`/mutual-funds/${id}/purchase/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  redeem: (
    id: string,
    payload: {
      redemption_date: string;
      units_redeemed: string;
      redemption_nav: string;
      charges?: string;
      notes?: string;
    }
  ) =>
    apiRequest<Transaction>(`/mutual-funds/${id}/redemption/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getTransactions: (id: string) =>
    apiRequest<{ results: Transaction[] }>(`/mutual-funds/${id}/transactions/`),

  getNavHistory: (id: string) =>
    apiRequest<{ results: NAVEntry[] }>(`/mutual-funds/${id}/nav/`),

  addNav: (id: string, payload: { nav_date: string; nav: string; source?: string }) =>
    apiRequest<NAVEntry>(`/mutual-funds/${id}/nav/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  previewNavCsv: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<NAVImportPreviewResponse>("/mutual-funds/nav/import/preview/", {
      method: "POST",
      body: formData,
    });
  },

  confirmNavCsv: (rows: NAVImportPreviewRow[]) =>
    apiRequest<{ imported_count: number; skipped_count: number }>(
      "/mutual-funds/nav/import/confirm/",
      {
        method: "POST",
        body: JSON.stringify({ rows }),
      }
    ),

  previewStatement: (file: File, columnMapping?: Record<string, string>) => {
    const formData = new FormData();
    formData.append("file", file);
    if (columnMapping && Object.keys(columnMapping).length > 0) {
      formData.append("column_mapping", JSON.stringify(columnMapping));
    }
    return apiRequest<StatementPreviewResponse>("/mutual-funds/statement/preview/", {
      method: "POST",
      body: formData,
    });
  },

  confirmStatement: (payload: {
    filename: string;
    file_type: "CSV" | "EXCEL" | "PDF";
    file_hash: string;
    items: StatementConfirmItem[];
  }) =>
    apiRequest<StatementConfirmResponse>("/mutual-funds/statement/confirm/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
