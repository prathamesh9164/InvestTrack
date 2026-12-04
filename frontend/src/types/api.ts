export interface HealthCheckResponse {
  status: "ok" | "degraded";
  service: string;
  database: string;
  timezone: string;
  timestamp: string;
}

export interface ApiErrorPayload {
  detail?: string;
  [key: string]: unknown;
}
