import { vi } from "vitest";

export interface Route { method: string; path: RegExp; respond: (init: { body: unknown; headers: Headers }) => { status?: number; data?: unknown; error?: { code: string; message: string }; headers?: Record<string, string> } }

/** A tiny fake server: routes are matched in order against `METHOD /api/v1/...`. */
export function mockApi(routes: Route[]) {
  const calls: { method: string; path: string; body: unknown; headers: Headers }[] = [];
  const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const path = url.pathname + url.search;
    const headers = new Headers(init?.headers);
    let body: unknown = init?.body;
    if (typeof body === "string") body = JSON.parse(body);
    calls.push({ method, path, body, headers });
    const route = routes.find((r) => r.method === method && r.path.test(path));
    if (!route) return Promise.resolve(new Response(JSON.stringify({ error: { code: "not_found", message: "no route" } }), { status: 404 }));
    const r = route.respond({ body, headers });
    const status = r.status ?? 200;
    const payload = r.error ? { error: r.error } : { data: r.data };
    return Promise.resolve(new Response(status === 204 ? null : JSON.stringify(payload), { status, headers: r.headers }));
  });
  vi.stubGlobal("fetch", fn);
  return { calls, fn };
}

export const draft = {
  merchant: "Al-Barkat", receipt_date: "2026-11-14", currency: "PKR",
  items: [{ name: "Chicken Karahi", quantity: 2, line_total: "1800.00", confidence: 95 }, { name: "Naan", quantity: 1, line_total: "60.00", confidence: 40 }],
  subtotal: "1860.00", tax: "297.60", tax_included: null, discount: null, tip: null, total: "2157.60", suggested_total: null,
  warnings: [{ code: "digit_corrected", message: "1 amount(s) had letters misread as digits and were corrected; please verify them." }],
  field_confidence: { total: 95 },
};
