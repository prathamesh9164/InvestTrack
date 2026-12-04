import { API_BASE_URL, apiRequest } from "@/services/apiClient";
import type { GenericReportResponse, ReportFilterParams, ReportType } from "@/types/report";

const ENDPOINT_MAP: Record<ReportType, string> = {
  portfolio_summary: "/reports/portfolio-summary/",
  holdings: "/reports/holdings/",
  transactions: "/reports/transactions/",
  realized_pnl: "/reports/realized-pnl/",
  mutual_funds: "/reports/mutual-funds/",
  sips: "/reports/sips/",
  performance: "/reports/performance/",
};

function toQueryString(filters: ReportFilterParams): string {
  const qs = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v) qs.set(k, v);
  });
  const str = qs.toString();
  return str ? `?${str}` : "";
}

async function downloadExport(
  format: "pdf" | "excel" | "csv",
  reportType: ReportType,
  filters: ReportFilterParams
): Promise<void> {
  const csrfMatch =
    typeof document !== "undefined"
      ? document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
      : null;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (csrfMatch) {
    headers["X-CSRFToken"] = decodeURIComponent(csrfMatch[1]);
  }

  const response = await fetch(`${API_BASE_URL}/reports/export/${format}/`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify({ report_type: reportType, ...filters }),
  });

  if (!response.ok) {
    throw new Error(`Export failed with status ${response.status}`);
  }

  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="([^"]+)"/);
  const ext = format === "excel" ? "xlsx" : format;
  const filename = match?.[1] ?? `investtrack_${reportType}.${ext}`;

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export const reportService = {
  fetchPreview: (reportType: ReportType, filters: ReportFilterParams) =>
    apiRequest<GenericReportResponse>(`${ENDPOINT_MAP[reportType]}${toQueryString(filters)}`),

  exportPdf: (reportType: ReportType, filters: ReportFilterParams) =>
    downloadExport("pdf", reportType, filters),

  exportExcel: (reportType: ReportType, filters: ReportFilterParams) =>
    downloadExport("excel", reportType, filters),

  exportCsv: (reportType: ReportType, filters: ReportFilterParams) =>
    downloadExport("csv", reportType, filters),
};
