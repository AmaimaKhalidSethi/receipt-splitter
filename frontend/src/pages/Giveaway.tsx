import { useEffect, useState } from "react";
import { GiveawayJar, coinsFor } from "../components/GiveawayJar";
import { Alert, Button, Card, Empty, Money, Spinner } from "../components/ui";
import { usePagedList } from "../hooks/usePagedList";
import { api, describeError } from "../services/api";
import type { Box } from "../types/api";

const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export function Giveaway() {
  const [boxes, setBoxes] = useState<Box[] | null>(null);
  const [boxError, setBoxError] = useState<string | null>(null);
  const tx = usePagedList((cursor) => api.transactions(cursor));

  useEffect(() => {
    api.boxes().then(setBoxes, (e: unknown) => setBoxError(describeError(e)));
  }, []);

  return (
    <div className="space-y-6">
      <h1 className="font-display text-3xl">Giveaway Box</h1>
      {boxError && <Alert tone="error">{boxError}</Alert>}
      {!boxes && !boxError && <Spinner label="Loading balances…" />}
      {boxes?.length === 0 && <Empty title="The box is empty">Leftover change from your splits collects here. Split a receipt to start it off.</Empty>}
      <div className="grid gap-4 sm:grid-cols-2">
        {boxes?.map((b) => (
          <Card key={b.currency} className="flex items-center gap-5 border-brass/40">
            <GiveawayJar coins={coinsFor(b.balance)} />
            <div><p className="text-sm text-muted">{b.currency} balance</p><p className="text-3xl text-brass"><Money amount={b.balance} /></p></div>
          </Card>
        ))}
      </div>

      <section aria-labelledby="hist">
        <h2 id="hist" className="font-display text-xl">Transaction history</h2>
        {tx.status === "loading" && <div className="mt-3"><Spinner label="Loading history…" /></div>}
        {tx.status === "error" && <div className="mt-3 space-y-3"><Alert tone="error">{tx.error}</Alert><Button variant="ghost" onClick={tx.reload}>Try again</Button></div>}
        {tx.status === "ready" && tx.items.length === 0 && <div className="mt-3"><Empty title="No transactions yet" /></div>}
        {tx.items.length > 0 && (
          <table className="mt-3 w-full text-sm">
            <caption className="sr-only">Deposits into the Giveaway Box, newest first</caption>
            <thead><tr className="text-left text-muted"><th className="py-1 font-normal">When</th><th className="py-1 text-right font-normal">Deposit</th><th className="py-1 text-right font-normal">Balance after</th></tr></thead>
            <tbody>
              {tx.items.map((t) => (
                <tr key={t.id} className="border-t border-line"><td className="py-2 text-muted">{when(t.created_at)}</td><td className="py-2 text-right text-brass"><Money amount={t.amount} /></td><td className="py-2 text-right"><Money amount={t.balance_after} /></td></tr>
              ))}
            </tbody>
          </table>
        )}
        {tx.hasMore && <Button variant="ghost" className="mt-3" loading={tx.loadingMore} onClick={tx.loadMore}>Load more</Button>}
      </section>
    </div>
  );
}
