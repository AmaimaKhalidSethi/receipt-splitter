import { useState } from "react";
import { GiveawayJar, coinsFor } from "../components/GiveawayJar";
import { Alert, Button, Card, Money } from "../components/ui";
import { useCalculation } from "../hooks/useCalculation";
import { SUPPORTED_CURRENCIES } from "../lib/money";
import { navigate } from "../lib/router";
import { describeError } from "../services/api";
import type { Policy } from "../types/api";

function Demo() {
  const [currency, setCurrency] = useState("PKR");
  const [total, setTotal] = useState("1004");
  const [people, setPeople] = useState("3");
  const [policy, setPolicy] = useState<Policy>("giveaway_box");
  const n = Number(people);
  const valid = Number.isInteger(n) && n >= 1 && n <= 1000 && /^\d[\d,]*(\.\d+)?$/.test(total);
  const calc = useCalculation(valid ? { currency, total, participants: n, policy } : null);

  return (
    <Card className="bg-panel/60">
      <p className="text-sm text-muted">Try it: this calls the real calculator</p>
      <div className="mt-3 grid grid-cols-[5rem_1fr_5rem] gap-3">
        <label className="text-xs text-muted">Currency
          <select value={currency} onChange={(e) => setCurrency(e.target.value)} className="mt-1 w-full rounded-md border border-line bg-graphite px-2 py-2 text-sm text-fg">
            {SUPPORTED_CURRENCIES.map((c) => (<option key={c}>{c}</option>))}
          </select>
        </label>
        <label className="text-xs text-muted">Bill total
          <input inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} className="money mt-1 w-full rounded-md border border-line bg-graphite px-3 py-2 text-right text-sm text-fg" />
        </label>
        <label className="text-xs text-muted">People
          <input inputMode="numeric" value={people} onChange={(e) => setPeople(e.target.value)} className="money mt-1 w-full rounded-md border border-line bg-graphite px-3 py-2 text-right text-sm text-fg" />
        </label>
      </div>
      <div className="mt-3 flex gap-4 text-xs text-muted" role="radiogroup" aria-label="Leftover policy">
        {(["giveaway_box", "round_robin"] as const).map((p) => (
          <label key={p} className="flex items-center gap-1.5"><input type="radio" checked={policy === p} onChange={() => setPolicy(p)} />{p === "giveaway_box" ? "Leftover to the box" : "Spread the leftover"}</label>
        ))}
      </div>
      <div className="mt-5 min-h-24 border-t border-line pt-4" aria-live="polite">
        {!valid && <p className="text-sm text-muted">Enter a total and a number of people.</p>}
        {valid && calc.loading && <p className="text-sm text-muted">Calculating…</p>}
        {calc.error && <Alert tone="error">{describeError(calc.error)}</Alert>}
        {calc.data && (
          <div className="flex items-center gap-4">
            <GiveawayJar coins={coinsFor(calc.data.giveaway)} />
            <div className="text-sm">
              <p>Each pays <Money amount={calc.data.base_share} currency={currency} className="text-base" /></p>
              <p className="mt-1 text-brass">Giveaway Box: <Money amount={calc.data.giveaway} currency={currency} /></p>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}

export function Landing() {
  return (
    <div>
      <section className="grid items-start gap-10 py-10 md:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="font-display text-4xl leading-tight sm:text-5xl">Split the bill. Keep the change honest.</h1>
          <p className="mt-4 max-w-prose text-muted">
            Upload a receipt, check what the reader found, and divide it fairly. Whatever can't be split evenly goes into a transparent
            Giveaway Box, so no paisa disappears into rounding.
          </p>
          <div className="mt-6 flex gap-3">
            <Button onClick={() => navigate("/new")}>Split a receipt</Button>
            <Button variant="ghost" onClick={() => navigate("/giveaway")}>Giveaway Box</Button>
          </div>
        </div>
        <Demo />
      </section>
      <section className="grid gap-4 border-t border-line py-8 text-sm sm:grid-cols-3" aria-label="How it works">
        {[
          ["1. Read", "OCR reads the photo. It is only a suggestion: you confirm every figure."],
          ["2. Split", "Integer arithmetic, never floats: shares and leftover always add back to the total."],
          ["3. Give", "The leftover lands in your Giveaway Box with a full, append-only history."],
        ].map(([t, d]) => (<div key={t}><h2 className="font-display text-lg">{t}</h2><p className="mt-1 text-muted">{d}</p></div>))}
      </section>
    </div>
  );
}
