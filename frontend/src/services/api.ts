import { getApiBaseUrl } from "../lib/env";
import type { HealthResponse } from "../types/api";

export class ApiError extends Error {
  readonly status: number | null;
  constructor(message: string, status: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.status === "string" && typeof v.version === "string";
}

/** GET /api/v1/health. The response is validated, never trusted blindly. */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/health`, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new ApiError(`Health check failed with HTTP ${res.status}`, res.status);
  }
  const data: unknown = await res.json();
  if (!isHealthResponse(data)) {
    throw new ApiError("Health check returned an unexpected response shape");
  }
  return data;
}
