import { useRef, useState } from "react";
import { Alert, Button, Card, Money, TextField } from "../components/ui";
import { useCalculation } from "../hooks/useCalculation";
import { api, describeError, newIdempotencyKey } from "../services/api";
import type { Policy, Receipt, SavedSplit } from "../types/api";

const MAX_UI = 50;
const POLICIES: { value: Policy; title: string; text: string }[] = [
  { value: "giveaway_box", title: "Leftover to the Giveaway Box", text: "Everyone pays the same; the indivisible change is donated." },
  { value: "round_robin", title: "Spread the leftover", text: "The first few people each pay one extra unit; nothing is donated." },
];
const defaultNames = (n: number, prev: string[] = []) => Array.from({ length: n }, (_, i) => prev[i] ?? `Person ${i + 1}`);

export function ParticipantsStep({ receipt, onSaved }: { receipt: Receipt; onSaved: (s: SavedSplit) => void }) {
  const idempotencyKey = useRef(newIdempotencyKey());
  const [names, setNames] = useState(defaultNames(2));
  const [policy, setPolicy] = useState<Policy>("giveaway_box");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const preview = useCalculation({ currency: receipt.currency, total: receipt.total, participants: names.length, policy });
  const blank = names.some((n) => !n.trim());

  async function save() {
    if (blank) return;
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.saveSplit({ receipt_id: receipt.id, participant_names: names.map((n) => n.trim()), policy }, idempotencyKey.current));
    } catch (err) {
      setError(describeError(err));
      setSaving(false);
    }
  }

  return (
    <Card>
      <h2 className="font-display text-2xl">Who is splitting?</h2>
      <p className="mt-1 text-sm text-muted">Total <Money amount={receipt.total} currency={receipt.currency} /></p>

      <div className="mt-5 flex items-center gap-3">
        <span className="text-sm text-muted" id="count-label">Participants</span>
        <Button variant="ghost" aria-label="Fewer participants" disabled={names.length <= 1} onClick={() => setNames((n) => n.slice(0, -1))}>−</Button>
        <output aria-labelledby="count-label" className="money w-8 text-center text-lg">{names.length}</output>
        <Button variant="ghost" aria-label="More participants" disabled={names.length >= MAX_UI} onClick={() => setNames((n) => defaultNames(n.length + 1, n))}>+</Button>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {names.map((n, i) => (
          <TextField key={i} label={`Name ${i + 1}`} value={n} maxLength={100} error={!n.trim() ? "Name is required." : null}
            onChange={(e) => setNames((all) => all.map((x, j) => (j === i ? e.target.value : x)))} />
        ))}
      </div>

      <fieldset className="mt-6">
        <legend className="mb-2 text-sm text-muted">What happens to the leftover?</legend>
        <div className="space-y-2">
          {POLICIES.map((p) => (
            <label key={p.value} className={`flex cursor-pointer gap-3 rounded-md border p-3 ${policy === p.value ? "border-brass/60 bg-panel" : "border-line"}`}>
              <input type="radio" name="policy" value={p.value} checked={policy === p.value} onChange={() => setPolicy(p.value)} className="mt-1" />
              <span><span className="block text-sm">{p.title}</span><span className="block text-xs text-muted">{p.text}</span></span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="mt-6 border-t border-line pt-4" aria-live="polite">
        {preview.loading && <p className="text-sm text-muted">Calculating…</p>}
        {preview.error && <Alert tone="error">{describeError(preview.error)}</Alert>}
        {preview.data && (
          <p className="text-sm">
            Each pays <Money amount={preview.data.base_share} currency={receipt.currency} />
            {preview.data.giveaway !== "0.00" && <> and <Money amount={preview.data.giveaway} className="text-brass" /> goes to the Giveaway Box</>}
            {policy === "round_robin" && Number(preview.data.remainder.replace(".", "")) > 0 && <>, with some paying one unit more</>}.
          </p>
        )}
      </div>
      {error && <div className="mt-4"><Alert tone="error">{error}</Alert></div>}
      <Button className="mt-5" loading={saving} disabled={blank} onClick={() => void save()}>Save this split</Button>
    </Card>
  );
}
