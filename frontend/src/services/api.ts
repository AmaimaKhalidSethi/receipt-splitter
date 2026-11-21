import { getApiBaseUrl } from "../lib/env";
import { getSupabase } from "../lib/supabase";
import type {
  Box, Calculation, ConfirmReceiptBody, HealthResponse, Job, Page, Policy, Receipt,
  ReceiptSummary, SavedSplit, Transaction,
} from "../types/api";

/** A normalised API failure. `code` is the backend's stable error code (or "network"/"timeout"). */
export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string;
  readonly retryAfterSeconds: number | null;
  constructor(message: string, status: number | null = null, code = "unknown", retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = retryAfter;
  }
}

// The token is read from the Supabase session at request time (supabase-js refreshes it when
// needed), so there is no registration step that could race with component effects.
let tokenProvider: () => Promise<string | null> = async () =>
  (await getSupabase()?.auth.getSession())?.data.session?.access_token ?? null;
/** Test seam: override how the access token is obtained. */
export function setTokenProvider(fn: () => Promise<string | null>): void {
  tokenProvider = fn;
}

const TIMEOUT_MS = 75_000; // Render's free tier can take about a minute to wake

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  form?: FormData;
  auth?: boolean;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.auth) {
    const token = await tokenProvider();
    if (!token) throw new ApiError("Please sign in to continue.", 401, "unauthorized");
    headers.Authorization = `Bearer ${token}`;
  }
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form; // the browser sets the multipart boundary itself
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  const signal = opts.signal ? AbortSignal.any([opts.signal, timeout]) : timeout;

  let res: Response;
  try {
    res = await fetch(`${getApiBaseUrl()}/api/v1${path}`, { method: opts.method ?? "GET", headers, body, signal });
  } catch (err) {
    if (opts.signal?.aborted) throw err; // caller cancelled: let it propagate untouched
    if (timeout.aborted) throw new ApiError("The server took too long to respond.", null, "timeout");
    throw new ApiError("Could not reach the server. Check your connection and try again.", null, "network");
  }
  if (res.status === 204) return undefined as T;
  let payload: unknown = null;
  try {
    payload = await res.json();
  } catch {
    /* non-JSON error page from a proxy */
  }
  if (!res.ok) {
    const e = (payload as { error?: { code?: string; message?: string } } | null)?.error;
    const retry = Number(res.headers.get("Retry-After"));
    throw new ApiError(e?.message ?? `Request failed (HTTP ${res.status}).`, res.status, e?.code ?? "http_error", Number.isFinite(retry) && retry > 0 ? retry : null);
  }
  const data = (payload as { data?: T } | null)?.data;
  if (data === undefined) throw new ApiError("The server sent an unexpected response.", res.status, "bad_response");
  return data;
}

function isHealth(v: unknown): v is HealthResponse {
  return typeof v === "object" && v !== null && typeof (v as HealthResponse).status === "string" && typeof (v as HealthResponse).version === "string";
}

/** GET /health is not enveloped. The response is validated, never trusted blindly. */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/health`, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) throw new ApiError(`Health check failed with HTTP ${res.status}`, res.status, "health_failed");
  const data: unknown = await res.json();
  if (!isHealth(data)) throw new ApiError("Health check returned an unexpected response shape", null, "bad_response");
  return data;
}

export const newIdempotencyKey = (): string => crypto.randomUUID();

export const api = {
  calculate: (b: { currency: string; total: string; participants: number; policy: Policy }, signal?: AbortSignal) =>
    request<Calculation>("/splits/calculate", { method: "POST", body: b, signal }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ job_id: string }>("/receipts/upload", { method: "POST", form, auth: true });
  },
  job: (id: string, signal?: AbortSignal) => request<Job>(`/receipts/jobs/${id}`, { auth: true, signal }),
  confirm: (body: ConfirmReceiptBody, key: string) =>
    request<Receipt>("/receipts/confirm", { method: "POST", body, auth: true, idempotencyKey: key }),
  saveSplit: (b: { receipt_id: string; participant_names: string[]; policy: Policy }, key: string) =>
    request<SavedSplit>("/splits/save", { method: "POST", body: b, auth: true, idempotencyKey: key }),
  receipts: (cursor?: string | null) =>
    request<Page<ReceiptSummary>>(`/receipts?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, { auth: true }),
  deleteReceipt: (id: string) => request<void>(`/receipts/${id}`, { method: "DELETE", auth: true }),
  boxes: () => request<Box[]>("/giveaway-box", { auth: true }),
  transactions: (cursor?: string | null) =>
    request<Page<Transaction>>(`/giveaway-box/transactions?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, { auth: true }),
};

/** Friendly copy for known backend codes; falls back to the server message. */
export function describeError(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong. Please try again.";
  const map: Record<string, string> = {
    unauthorized: "Please sign in to continue.",
    payload_too_large: "That file is too large. The limit is 5 MB.",
    image_too_large: "That image has too many pixels. Try a smaller photo.",
    unsupported_type: "Only JPEG, PNG or WebP images are accepted.",
    type_mismatch: "The file's extension does not match its content.",
    invalid_image: "That image could not be read. Try another photo.",
    ocr_busy: "The reader is busy right now. Please try again in a few seconds.",
    rate_limited: "You're going a little fast. Please wait a moment.",
    already_split: "This receipt has already been split.",
    db_unavailable: "The database is waking up. Please retry in a moment.",
  };
  return map[err.code] ?? err.message;
}
