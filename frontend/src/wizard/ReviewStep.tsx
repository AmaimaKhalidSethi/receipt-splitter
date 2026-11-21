import { useMemo, useRef, useState } from "react";
import { Alert, Button, Card, Money, TextField } from "../components/ui";
import { EXPONENTS, SUPPORTED_CURRENCIES, formatMinor, parseMinor } from "../lib/money";
import { api, describeError, newIdempotencyKey } from "../services/api";
import type { Draft, Receipt } from "../types/api";

export const EMPTY_DRAFT: Draft = {
  merchant: null, receipt_date: null, currency: null, items: [], subtotal: null, tax: null, tax_included: null,
  discount: null, tip: null, total: null, suggested_total: null, warnings: [], field_confidence: {},
};

interface Row { id: number; name: string; quantity: string; total: string; low: boolean }
const LOW = 70;

export function ReviewStep({ draft, onConfirmed }: { draft: Draft; onConfirmed: (r: Receipt) => void }) {
  const nextId = useRef(draft.items.length);
  const idempotencyKey = useRef(newIdempotencyKey()); // one key per review session: retries cannot double-save
  const [currency, setCurrency] = useState(draft.currency && SUPPORTED_CURRENCIES.includes(draft.currency) ? draft.currency : "");
  const [merchant, setMerchant] = useState(draft.merchant ?? "");
  const [date, setDate] = useState(draft.receipt_date ?? "");
  const [rows, setRows] = useState<Row[]>(
    draft.items.map((it, i) => ({ id: i, name: it.name, quantity: String(it.quantity), total: it.line_total, low: it.confidence < LOW })),
  );
  const [tax, setTax] = useState(draft.tax ?? "0");
  const [discount, setDiscount] = useState(draft.discount ?? "0");
  const [tip, setTip] = useState(draft.tip ?? "0");
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const exp = currency ? (EXPONENTS[currency] ?? 2) : 2;

  const calc = useMemo(() => {
    const errors: Record<string, string> = {};
    if (!currency) errors.currency = "Choose a currency.";
    const parsed = (label: string, value: string, key: string): bigint => {
      const v = parseMinor(value, exp);
      if (v === null) errors[key] = `${label}: use a plain amount like 120.50 (at most ${exp} decimals).`;
      return v ?? 0n;
    };
    const lineTotals = rows.map((r, i) => parsed("Line total", r.total, `row-${i}-total`));
    rows.forEach((r, i) => {
      if (!r.name.trim()) errors[`row-${i}-name`] = "Name is required.";
      if (!/^[1-9]\d{0,4}$/.test(r.quantity)) errors[`row-${i}-quantity`] = "Quantity must be a whole number.";
    });
    if (rows.length === 0) errors.items = "Add at least one item.";
    const subtotal = lineTotals.reduce((a, b) => a + b, 0n);
    const t = parsed("Tax", tax, "tax");
    const d = parsed("Discount", discount, "discount");
    const p = parsed("Tip", tip, "tip");
    const gross = subtotal + t + p;
    if (d > gross) errors.discount = "Discount is larger than the bill.";
    const total = gross - d;
    if (total <= 0n && !errors.items && !errors.discount) errors.total = "The total must be greater than zero.";
    return { errors, subtotal, total };
  }, [rows, tax, discount, tip, currency, exp]);

  const printedTotal = draft.total ? parseMinor(draft.total, exp) : null;
  const differs = printedTotal !== null && Object.keys(calc.errors).length === 0 && printedTotal !== calc.total;
  const update = (id: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch, low: false } : r)));
  const show = (key: string) => (submitted ? calc.errors[key] : undefined);

  async function submit() {
    setSubmitted(true);
    if (Object.keys(calc.errors).length > 0) return;
    setSaving(true);
    setServerError(null);
    try {
      const receipt = await api.confirm(
        {
          currency,
          merchant: merchant.trim() || null,
          receipt_date: date || null,
          items: rows.map((r) => ({ name: r.name.trim(), quantity: Number(r.quantity), line_total: r.total.trim() })),
          tax: tax.trim(), discount: discount.trim(), tip: tip.trim(),
          total: formatMinor(calc.total, exp), // a typo guard: the SERVER recomputes and must agree
        },
        idempotencyKey.current,
      );
      onConfirmed(receipt);
    } catch (err) {
      setServerError(describeError(err));
      setSaving(false);
    }
  }

  return (
    <Card>
      <h2 className="font-display text-2xl">Check the details</h2>
      <p className="mt-1 text-sm text-muted">Fix anything the reader got wrong. The server recalculates the total when you confirm.</p>

      {draft.warnings.length > 0 && (
        <ul className="mt-4 space-y-2" aria-label="Warnings from the reader">
          {draft.warnings.map((w) => (<li key={w.code}><Alert tone="warn">{w.message}</Alert></li>))}
        </ul>
      )}

      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <div>
          <label htmlFor="currency" className="mb-1 block text-sm text-muted">Currency</label>
          <select id="currency" value={currency} onChange={(e) => setCurrency(e.target.value)} aria-invalid={show("currency") ? true : undefined}
            className={`w-full rounded-md border bg-graphite px-3 py-2 ${show("currency") ? "border-rose" : "border-line"}`}>
            <option value="">Select…</option>
            {SUPPORTED_CURRENCIES.map((c) => (<option key={c}>{c}</option>))}
          </select>
          {show("currency") && <p className="mt-1 text-xs text-rose">{show("currency")}</p>}
        </div>
        <TextField label="Merchant" value={merchant} onChange={(e) => setMerchant(e.target.value)} maxLength={200} />
        <TextField label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </div>

      <fieldset className="mt-6">
        <legend className="mb-2 text-sm text-muted">Items</legend>
        {show("items") && <p className="mb-2 text-xs text-rose">{show("items")}</p>}
        <div className="space-y-3">
          {rows.map((r, i) => (
            <div key={r.id} className="grid grid-cols-[1fr_4.5rem_8rem_auto] items-start gap-2">
              <TextField label={`Item ${i + 1} name`} value={r.name} onChange={(e) => update(r.id, { name: e.target.value })} error={show(`row-${i}-name`)} hint={r.low ? "Low confidence: please check" : undefined} maxLength={200} />
              <TextField label="Qty" inputMode="numeric" value={r.quantity} onChange={(e) => update(r.id, { quantity: e.target.value })} error={show(`row-${i}-quantity`)} />
              <TextField label="Line total" inputMode="decimal" value={r.total} onChange={(e) => update(r.id, { total: e.target.value })} error={show(`row-${i}-total`)} className="money text-right" />
              <Button variant="ghost" className="mt-6" aria-label={`Remove item ${i + 1}`} onClick={() => setRows((rs) => rs.filter((x) => x.id !== r.id))}>✕</Button>
            </div>
          ))}
        </div>
        <Button variant="ghost" className="mt-3" onClick={() => setRows((rs) => [...rs, { id: nextId.current++, name: "", quantity: "1", total: "", low: false }])}>Add an item</Button>
      </fieldset>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <TextField label="Tax" inputMode="decimal" value={tax} onChange={(e) => setTax(e.target.value)} error={show("tax")} className="money text-right" hint={draft.tax_included ? `Already included in prices: ${draft.tax_included}` : undefined} />
        <TextField label="Discount" inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} error={show("discount")} className="money text-right" />
        <TextField label="Tip / service" inputMode="decimal" value={tip} onChange={(e) => setTip(e.target.value)} error={show("tip")} className="money text-right" />
      </div>

      <dl className="mt-6 space-y-1 border-t border-line pt-4 text-sm" aria-live="polite">
        <div className="flex justify-between"><dt className="text-muted">Subtotal</dt><dd><Money amount={formatMinor(calc.subtotal, exp)} /></dd></div>
        <div className="flex justify-between text-lg"><dt>Total</dt><dd><Money amount={formatMinor(calc.total, exp)} currency={currency} /></dd></div>
      </dl>
      {show("total") && <p className="mt-2 text-xs text-rose">{show("total")}</p>}
      {differs && <div className="mt-3"><Alert tone="warn">This differs from the total the reader found ({draft.total}). Check the items and tax.</Alert></div>}
      {serverError && <div className="mt-4"><Alert tone="error">{serverError}</Alert></div>}
      {submitted && Object.keys(calc.errors).length > 0 && <div className="mt-4"><Alert tone="error">Please fix the highlighted fields.</Alert></div>}

      <Button className="mt-5" loading={saving} onClick={() => void submit()}>Confirm receipt</Button>
    </Card>
  );
}
