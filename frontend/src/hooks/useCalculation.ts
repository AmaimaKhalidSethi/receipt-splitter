import { useEffect, useState } from "react";
import { ApiError, api } from "../services/api";
import type { Calculation, Policy } from "../types/api";

export interface CalcParams {
  currency: string;
  total: string;
  participants: number;
  policy: Policy;
}
type Outcome = { key: string; data: Calculation | null; error: ApiError | null };

/** Debounced call to the REAL split endpoint: the UI never re-implements the money maths. */
export function useCalculation(params: CalcParams | null, debounceMs = 350) {
  const key = params ? JSON.stringify(params) : "";
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  useEffect(() => {
    if (!params) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api.calculate(params, controller.signal).then(
        (data) => setOutcome({ key, data, error: null }),
        (err: unknown) => {
          if (!controller.signal.aborted) setOutcome({ key, data: null, error: err instanceof ApiError ? err : new ApiError("Unexpected error") });
        },
      );
    }, debounceMs);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
    // `key` fully describes `params`; depending on the object would refire on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, debounceMs]);

  const fresh = outcome !== null && outcome.key === key;
  return {
    loading: params !== null && !fresh,
    data: fresh ? outcome.data : null,
    error: fresh ? outcome.error : null,
  };
}
