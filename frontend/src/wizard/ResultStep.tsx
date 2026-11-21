import { GiveawayJar, coinsFor } from "../components/GiveawayJar";
import { Button, Card, Money } from "../components/ui";
import { downloadCsv, splitToCsv } from "../lib/csv";
import { navigate } from "../lib/router";
import type { Receipt, SavedSplit } from "../types/api";

export function ResultStep({ receipt, saved, onAnother }: { receipt: Receipt; saved: SavedSplit; onAnother: () => void }) {
  const { split } = saved;
  return (
    <Card>
      <h2 className="font-display text-2xl">Split saved</h2>
      <p className="mt-1 text-sm text-muted">{receipt.merchant ?? "Receipt"} · <Money amount={split.total} currency={split.currency} /></p>
      <table className="mt-5 w-full text-sm">
        <caption className="sr-only">Amount owed by each participant</caption>
        <thead><tr className="text-left text-muted"><th className="py-1 font-normal">Person</th><th className="py-1 text-right font-normal">Pays</th></tr></thead>
        <tbody>
          {split.participants.map((p) => (
            <tr key={p.position} className="border-t border-line"><td className="py-2">{p.name}</td><td className="py-2 text-right"><Money amount={p.amount} currency={split.currency} /></td></tr>
          ))}
        </tbody>
      </table>
      <div className="mt-6 flex items-center gap-5 rounded-lg border border-brass/40 bg-panel p-4">
        <GiveawayJar coins={coinsFor(split.giveaway)} />
        <div>
          <p className="text-sm text-muted">This split gave to the Giveaway Box</p>
          <p className="text-2xl text-brass"><Money amount={split.giveaway} currency={split.currency} /></p>
          <p className="mt-1 text-sm text-muted">Box balance: <Money amount={saved.giveaway_balance} currency={split.currency} /></p>
        </div>
      </div>
      <div className="mt-6 flex flex-wrap gap-3">
        <Button onClick={onAnother}>Split another receipt</Button>
        <Button variant="ghost" onClick={() => downloadCsv(`split-${split.id.slice(0, 8)}.csv`, splitToCsv(split, receipt.merchant))}>Export CSV</Button>
        <Button variant="ghost" onClick={() => navigate("/giveaway")}>View the Giveaway Box</Button>
      </div>
    </Card>
  );
}
