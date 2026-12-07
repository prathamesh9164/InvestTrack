import { apiRequest } from "@/services/apiClient";

export interface AuthStatusResponse {
  authenticated: boolean;
  auth_required: boolean;
}

export interface AuthLoginResponse {
  authenticated: boolean;
}

export const authService = {
  getStatus: () => apiRequest<AuthStatusResponse>("/auth/status/"),

  login: (passcode: string) =>
    apiRequest<AuthLoginResponse>("/auth/login/", {
      method: "POST",
      body: JSON.stringify({ passcode }),
    }),

  logout: () =>
    apiRequest<AuthLoginResponse>("/auth/logout/", {
      method: "POST",
    }),
};
