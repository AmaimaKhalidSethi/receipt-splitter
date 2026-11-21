import { useCallback, useEffect, useRef, useState } from "react";
import { describeError } from "../services/api";
import type { Page } from "../types/api";

export interface PagedState<T> {
  items: T[];
  status: "loading" | "ready" | "error";
  error: string | null;
  hasMore: boolean;
  loadingMore: boolean;
  loadMore: () => void;
  reload: () => void;
  remove: (predicate: (item: T) => boolean) => void;
}

export function usePagedList<T>(fetchPage: (cursor: string | null) => Promise<Page<T>>): PagedState<T> {
  const fetchRef = useRef(fetchPage);
  useEffect(() => {
    fetchRef.current = fetchPage; // latest fetcher, updated after render (never during it)
  });
  const [items, setItems] = useState<T[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [status, setStatus] = useState<PagedState<T>["status"]>("loading");
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchRef.current(null).then(
      (page) => {
        if (cancelled) return;
        setItems(page.items);
        setCursor(page.next_cursor);
        setStatus("ready");
      },
      (err: unknown) => {
        if (cancelled) return;
        setError(describeError(err));
        setStatus("error");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [nonce]);

  const loadMore = useCallback(() => {
    if (!cursor) return;
    setLoadingMore(true);
    fetchRef.current(cursor).then(
      (page) => {
        setItems((prev) => [...prev, ...page.items]);
        setCursor(page.next_cursor);
        setLoadingMore(false);
      },
      (err: unknown) => {
        setError(describeError(err));
        setLoadingMore(false);
      },
    );
  }, [cursor]);

  const reload = useCallback(() => {
    setStatus("loading");
    setError(null);
    setNonce((n) => n + 1);
  }, []);
  const remove = useCallback((predicate: (item: T) => boolean) => setItems((prev) => prev.filter((i) => !predicate(i))), []);

  return { items, status, error, hasMore: cursor !== null, loadingMore, loadMore, reload, remove };
}
