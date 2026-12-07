import type { ApiErrorPayload, HealthCheckResponse } from "@/types/api";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api/proxy";

function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export class ApiError extends Error {
  status: number;
  payload?: ApiErrorPayload;

  constructor(message: string, status: number, payload?: ApiErrorPayload) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

interface RequestOptions extends Omit<RequestInit, "headers"> {
  headers?: Record<string, string>;
  apiKey?: string;
}

function extractErrorMessage(payload: ApiErrorPayload | undefined, status: number): string {
  if (!payload) return `Request failed with status ${status}`;
  if (typeof payload.detail === "string") return payload.detail;
  const firstKey = Object.keys(payload)[0];
  if (firstKey) {
    const val = payload[firstKey];
    if (Array.isArray(val) && val.length > 0) return `${firstKey}: ${String(val[0])}`;
    if (typeof val === "string") return `${firstKey}: ${val}`;
  }
  return `Request failed with status ${status}`;
}

export async function apiRequest<T>(
  endpoint: string,
  options: RequestOptions = {}
): Promise<T> {
  const { headers = {}, apiKey, body, ...rest } = options;
  const normalizedEndpoint = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  const url = `${API_BASE_URL}${normalizedEndpoint}`;

  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  const requestHeaders: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...headers,
  };

  if (apiKey) {
    requestHeaders["X-API-Key"] = apiKey;
  }

  const method = (rest.method ?? "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf) {
      requestHeaders["X-CSRFToken"] = csrf;
    }
  }

  const response = await fetch(url, {
    ...rest,
    body,
    credentials: "include",
    headers: requestHeaders,
  });

  if (!response.ok) {
    let payload: ApiErrorPayload | undefined;
    try {
      payload = (await response.json()) as ApiErrorPayload;
    } catch {
      payload = undefined;
    }
    if (
      typeof window !== "undefined" &&
      (response.status === 401 || response.status === 403) &&
      !normalizedEndpoint.startsWith("/auth/")
    ) {
      window.dispatchEvent(new CustomEvent("investtrack:session-expired"));
    }
    throw new ApiError(extractErrorMessage(payload, response.status), response.status, payload);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const apiService = {
  getHealth: () => apiRequest<HealthCheckResponse>("/health/"),
};
