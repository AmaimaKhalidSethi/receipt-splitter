import { useEffect, useState } from "react";
import { fetchHealth } from "../services/api";

/**
 * checking: request in flight
 * waking:   still in flight after a few seconds. Render's free tier sleeps after 15 idle
 *           minutes and takes about a minute to wake, so this is expected, not an error.
 * online / offline: final outcomes.
 */
export type ApiStatus = "checking" | "waking" | "online" | "offline";

export const WAKING_AFTER_MS = 4_000;
export const GIVE_UP_AFTER_MS = 75_000;

export function useApiHealth(): ApiStatus {
  const [status, setStatus] = useState<ApiStatus>("checking");

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false; // set on cleanup so React StrictMode's double-run cannot leak state

    const wakingTimer = setTimeout(() => {
      setStatus((s) => (s === "checking" ? "waking" : s));
    }, WAKING_AFTER_MS);
    const giveUpTimer = setTimeout(() => controller.abort(), GIVE_UP_AFTER_MS);

    fetchHealth(controller.signal)
      .then(() => {
        if (!cancelled) setStatus("online");
      })
      .catch(() => {
        if (!cancelled) setStatus("offline");
      })
      .finally(() => {
        clearTimeout(wakingTimer);
        clearTimeout(giveUpTimer);
      });

    return () => {
      cancelled = true;
      clearTimeout(wakingTimer);
      clearTimeout(giveUpTimer);
      controller.abort();
    };
  }, []);

  return status;
}
