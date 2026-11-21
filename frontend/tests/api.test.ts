import { describe, expect, it, vi } from "vitest";
import { ApiError, api, describeError, fetchHealth, setTokenProvider } from "../src/services/api";
import { mockApi } from "./helpers";

describe("fetchHealth", () => {
  it("returns a valid payload", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve({ status: "ok", version: "0.1.0" }) }));
    await expect(fetchHealth()).resolves.toEqual({ status: "ok", version: "0.1.0" });
  });
  it("throws ApiError on non-2xx and on unexpected shapes", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: () => Promise.resolve({}) }));
    await expect(fetchHealth()).rejects.toMatchObject({ name: "ApiError", status: 503 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve({ status: 1 }) }));
    await expect(fetchHealth()).rejects.toBeInstanceOf(ApiError);
  });
  it("normalises a trailing slash in the base URL", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com/");
    const fn = vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve({ status: "ok", version: "1" }) });
    vi.stubGlobal("fetch", fn);
    await fetchHealth();
    expect(fn.mock.calls[0]?.[0]).toBe("https://api.example.com/api/v1/health");
  });
});

describe("request pipeline", () => {
  it("sends the bearer token and the idempotency key, as JSON", async () => {
    setTokenProvider(() => Promise.resolve("abc.def.ghi"));
    const { calls } = mockApi([{ method: "POST", path: /receipts\/confirm/, respond: () => ({ status: 201, data: { id: "r1" } }) }]);
    await api.confirm({ currency: "PKR", items: [], tax: "0", discount: "0", tip: "0", total: "1" }, "key-123");
    expect(calls[0]?.headers.get("Authorization")).toBe("Bearer abc.def.ghi");
    expect(calls[0]?.headers.get("Idempotency-Key")).toBe("key-123");
    expect(calls[0]?.headers.get("Content-Type")).toBe("application/json");
  });

  it("refuses to call authenticated endpoints without a token (no request is made)", async () => {
    setTokenProvider(() => Promise.resolve(null));
    const { fn } = mockApi([]);
    await expect(api.boxes()).rejects.toMatchObject({ code: "unauthorized", status: 401 });
    expect(fn).not.toHaveBeenCalled();
  });

  it("uploads multipart without forcing a Content-Type (the browser adds the boundary)", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    const { calls } = mockApi([{ method: "POST", path: /receipts\/upload/, respond: () => ({ status: 202, data: { job_id: "j1" } }) }]);
    await api.upload(new File([new Uint8Array([1, 2, 3])], "r.png", { type: "image/png" }));
    expect(calls[0]?.body).toBeInstanceOf(FormData);
    expect(calls[0]?.headers.get("Content-Type")).toBeNull();
  });

  it("does not require a token for the public calculator", async () => {
    setTokenProvider(() => Promise.resolve(null));
    const { calls } = mockApi([{ method: "POST", path: /splits\/calculate/, respond: () => ({ data: { base_share: "334.66" } }) }]);
    await api.calculate({ currency: "PKR", total: "1004", participants: 3, policy: "giveaway_box" });
    expect(calls[0]?.headers.get("Authorization")).toBeNull();
  });

  it("normalises server errors including Retry-After", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    mockApi([{ method: "GET", path: /giveaway-box/, respond: () => ({ status: 429, error: { code: "rate_limited", message: "Too many requests." }, headers: { "Retry-After": "7" } }) }]);
    await expect(api.boxes()).rejects.toMatchObject({ status: 429, code: "rate_limited", retryAfterSeconds: 7 });
  });

  it("maps network failures and non-JSON proxy errors", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await expect(api.boxes()).rejects.toMatchObject({ code: "network", status: null });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 })));
    await expect(api.boxes()).rejects.toMatchObject({ code: "http_error", status: 502 });
  });

  it("treats a 2xx without the data envelope as a bad response", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ unexpected: true }), { status: 200 })));
    await expect(api.boxes()).rejects.toMatchObject({ code: "bad_response" });
  });

  it("handles 204 No Content", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    mockApi([{ method: "DELETE", path: /receipts\/r1/, respond: () => ({ status: 204 }) }]);
    await expect(api.deleteReceipt("r1")).resolves.toBeUndefined();
  });
});

describe("describeError", () => {
  it("uses friendly copy for known codes and never leaks unknown objects", () => {
    expect(describeError(new ApiError("x", 413, "payload_too_large"))).toContain("5 MB");
    expect(describeError(new ApiError("Server says hi", 400, "something_new"))).toBe("Server says hi");
    expect(describeError(new Error("secret stack"))).toBe("Something went wrong. Please try again.");
  });
});
