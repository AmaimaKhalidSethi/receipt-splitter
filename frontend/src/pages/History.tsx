import { useState } from "react";
import { Alert, Button, Empty, Money, Spinner } from "../components/ui";
import { usePagedList } from "../hooks/usePagedList";
import { navigate } from "../lib/router";
import { api, describeError } from "../services/api";

export function History() {
  const list = usePagedList((cursor) => api.receipts(cursor));
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function remove(id: string) {
    try {
      await api.deleteReceipt(id);
      list.remove((r) => r.id === id);
      setConfirming(null);
    } catch (e) {
      setError(describeError(e));
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="font-display text-3xl">Receipt history</h1>
      {list.status === "loading" && <Spinner label="Loading receipts…" />}
      {list.status === "error" && <div className="space-y-3"><Alert tone="error">{list.error}</Alert><Button variant="ghost" onClick={list.reload}>Try again</Button></div>}
      {error && <Alert tone="error">{error}</Alert>}
      {list.status === "ready" && list.items.length === 0 && (
        <Empty title="No receipts yet"><Button className="mt-3" onClick={() => navigate("/new")}>Split your first receipt</Button></Empty>
      )}
      <ul className="divide-y divide-line">
        {list.items.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-4 py-3">
            <div>
              <p>{r.merchant ?? "Untitled receipt"}</p>
              <p className="text-xs text-muted">{r.receipt_date ?? new Date(r.created_at).toLocaleDateString()} · {r.has_split ? "split" : "not split yet"}</p>
            </div>
            <div className="flex items-center gap-3">
              <Money amount={r.total} currency={r.currency} />
              {confirming === r.id ? (
                <><Button variant="danger" onClick={() => void remove(r.id)}>Confirm delete</Button><Button variant="ghost" onClick={() => setConfirming(null)}>Cancel</Button></>
              ) : (
                <Button variant="ghost" aria-label={`Delete ${r.merchant ?? "receipt"}`} onClick={() => setConfirming(r.id)}>Delete</Button>
              )}
            </div>
          </li>
        ))}
      </ul>
      {list.hasMore && <Button variant="ghost" loading={list.loadingMore} onClick={list.loadMore}>Load more</Button>}
    </div>
  );
}
