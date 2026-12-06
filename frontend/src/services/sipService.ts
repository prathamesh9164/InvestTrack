import { apiRequest } from "@/services/apiClient";
import type {
  CreateSIPPayload,
  ReconcileConfirmItem,
  ReconcileConfirmResponse,
  ReconciliationPreviewResponse,
  SIPInstallment,
  SIPPlan,
} from "@/types/mutualFund";

export const sipService = {
  list: (statusFilter?: string) => {
    const qs = statusFilter ? `?status=${statusFilter}` : "";
    return apiRequest<{ results: SIPPlan[] }>(`/sips/${qs}`);
  },

  getById: (id: string) => apiRequest<SIPPlan>(`/sips/${id}/`),

  create: (payload: CreateSIPPayload) =>
    apiRequest<SIPPlan>("/sips/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  pause: (id: string) => apiRequest<SIPPlan>(`/sips/${id}/pause/`, { method: "POST" }),
  resume: (id: string) => apiRequest<SIPPlan>(`/sips/${id}/resume/`, { method: "POST" }),
  cancel: (id: string) => apiRequest<SIPPlan>(`/sips/${id}/cancel/`, { method: "POST" }),

  generateInstallments: (
    id: string,
    payload: { additional_months: number; new_end_date?: string | null }
  ) =>
    apiRequest<{
      generated_count: number;
      generated_dates: string[];
      installments: SIPInstallment[];
      last_installment_date: string | null;
      end_date: string | null;
      next_installment_date: string | null;
      total_installments: number;
      restriction_reason: "end_date" | "total_planned_installments" | null;
    }>(`/sips/${id}/generate-installments/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getInstallments: (id: string) =>
    apiRequest<{ results: SIPInstallment[] }>(`/sips/${id}/installments/`),

  executeInstallment: (
    installmentId: string,
    payload: {
      execution_date: string;
      actual_amount: string;
      nav: string;
      units_allotted?: string | null;
      notes?: string;
    }
  ) =>
    apiRequest<SIPInstallment>(`/sips/installments/${installmentId}/execute/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  skipInstallment: (installmentId: string, notes = "") =>
    apiRequest<SIPInstallment>(`/sips/installments/${installmentId}/skip/`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),

  failInstallment: (installmentId: string, notes = "") =>
    apiRequest<SIPInstallment>(`/sips/installments/${installmentId}/fail/`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),

  previewReconciliation: (id: string, fetchNav = true) =>
    apiRequest<ReconciliationPreviewResponse>(
      `/sips/${id}/reconcile/preview/?fetch_nav=${fetchNav ? "true" : "false"}`
    ),

  confirmReconciliation: (id: string, items: ReconcileConfirmItem[]) =>
    apiRequest<ReconcileConfirmResponse>(`/sips/${id}/reconcile/confirm/`, {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
};
