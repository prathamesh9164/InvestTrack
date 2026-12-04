import { API_BASE_URL, apiRequest } from "@/services/apiClient";
import type {
  ImportBatchResponse,
  ImportPreviewResponse,
  PaginatedResponse,
  Transaction,
  TransactionPayload,
} from "@/types/transaction";

export interface TransactionFilters {
  search?: string;
  transaction_type?: string;
  market?: string;
  asset_category?: string;
  start_date?: string;
  end_date?: string;
  ordering?: "transaction_date" | "-transaction_date";
  page?: number;
}

export const transactionService = {
  list: (filters: TransactionFilters = {}) => {
    const qs = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== undefined && value !== "") {
        qs.set(key, String(value));
      }
    });
    const query = qs.toString();
    return apiRequest<PaginatedResponse<Transaction>>(
      `/transactions/${query ? `?${query}` : ""}`
    );
  },

  getById: (id: string) => apiRequest<Transaction>(`/transactions/${id}/`),

  create: (payload: TransactionPayload) =>
    apiRequest<Transaction>("/transactions/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  update: (id: string, payload: Partial<TransactionPayload>) =>
    apiRequest<Transaction>(`/transactions/${id}/`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  remove: (id: string) =>
    apiRequest<void>(`/transactions/${id}/`, {
      method: "DELETE",
    }),

  previewImport: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<ImportPreviewResponse>("/transactions/import/preview/", {
      method: "POST",
      body: formData,
    });
  },

  confirmImport: (preview: ImportPreviewResponse) =>
    apiRequest<ImportBatchResponse>("/transactions/import/confirm/", {
      method: "POST",
      body: JSON.stringify(preview),
    }),

  getImportBatch: (id: string) =>
    apiRequest<ImportBatchResponse>(`/transactions/import/${id}/`),

  getTemplateUrl: () => `${API_BASE_URL}/transactions/import/template/`,
};
