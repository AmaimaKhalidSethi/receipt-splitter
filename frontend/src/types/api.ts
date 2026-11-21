/** Mirrors backend schemas (backend/app/schemas/api.py). Money is ALWAYS a decimal string. */
export interface HealthResponse {
  status: string;
  version: string;
}

export type Policy = "giveaway_box" | "round_robin";
export type JobStatus = "queued" | "processing" | "done" | "failed";

export interface DraftItem { name: string; quantity: number; line_total: string; confidence: number }
export interface DraftWarning { code: string; message: string }
export interface Draft {
  merchant: string | null;
  receipt_date: string | null;
  currency: string | null;
  items: DraftItem[];
  subtotal: string | null;
  tax: string | null;
  tax_included: string | null;
  discount: string | null;
  tip: string | null;
  total: string | null;
  suggested_total: string | null;
  warnings: DraftWarning[];
  field_confidence: Record<string, number>;
}
export interface Job {
  job_id: string;
  status: JobStatus;
  draft: Draft | null;
  ocr_confidence: number | null;
  rotation_degrees: number | null;
  engine: string | null;
  error_code: string | null;
}

export interface ConfirmItem { name: string; quantity: number; line_total: string }
export interface ConfirmReceiptBody {
  currency: string;
  merchant?: string | null;
  receipt_date?: string | null;
  items: ConfirmItem[];
  tax: string;
  discount: string;
  tip: string;
  total: string;
}
export interface ReceiptItem { position: number; name: string; quantity: number; line_total: string }
export interface Participant { position: number; name: string; amount: string }
export interface Split {
  id: string; receipt_id: string; currency: string; total: string; participant_count: number;
  base_share: string; remainder: string; giveaway: string; policy: Policy;
  participants: Participant[]; created_at: string;
}
export interface Receipt {
  id: string; merchant: string | null; receipt_date: string | null; currency: string;
  subtotal: string; tax: string; discount: string; tip: string; total: string;
  items: ReceiptItem[]; split: Split | null; created_at: string;
}
export interface ReceiptSummary {
  id: string; merchant: string | null; receipt_date: string | null; currency: string;
  total: string; has_split: boolean; created_at: string;
}
export interface Page<T> { items: T[]; next_cursor: string | null }
export interface Calculation {
  currency: string; total: string; participant_count: number; base_share: string;
  remainder: string; shares: string[]; giveaway: string; policy: Policy;
}
export interface SavedSplit { split: Split; giveaway_balance: string; replayed: boolean }
export interface Box { currency: string; balance: string; updated_at: string }
export interface Transaction {
  id: string; split_id: string; kind: string; amount: string; balance_after: string; created_at: string;
}
