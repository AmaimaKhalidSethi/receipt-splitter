import { describe, expect, it, vi } from "vitest";
import { ApiError, fetchHealth } from "../src/services/api";

function mockFetch(body: unknown, init: { ok?: boolean; status?: number } = {}) {
  const fn = vi.fn().mockResolvedValue({
    ok: init.ok ?? true,
    status: init.status ?? 200,
    json: () => Promise.resolve(body),
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("fetchHealth", () => {
  it("returns a valid health payload", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
    mockFetch({ status: "ok", version: "0.1.0" });
    await expect(fetchHealth()).resolves.toEqual({ status: "ok", version: "0.1.0" });
  });

  it("normalises a trailing slash in the base URL", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com/");
    const fn = mockFetch({ status: "ok", version: "0.1.0" });
    await fetchHealth();
    expect(fn.mock.calls[0]?.[0]).toBe("https://api.example.com/api/v1/health");
  });

  it("throws ApiError with the HTTP status on non-2xx", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
    mockFetch({}, { ok: false, status: 503 });
    await expect(fetchHealth()).rejects.toMatchObject({ name: "ApiError", status: 503 });
  });

  it("rejects an unexpected response shape instead of trusting it", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
    mockFetch({ status: 1 });
    await expect(fetchHealth()).rejects.toBeInstanceOf(ApiError);
  });
});
