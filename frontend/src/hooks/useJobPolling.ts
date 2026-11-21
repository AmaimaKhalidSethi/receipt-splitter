import { useEffect, useState } from "react";
import { ApiError, api } from "../services/api";
import type { Job } from "../types/api";

const MAX_POLLS = 150;

export interface PollState {
  job: Job | null;
  error: ApiError | null;
}

/** Polls an OCR job every 1-2 s until it finishes. Transient 429/503 are retried, not fatal. */
export function useJobPolling(jobId: string, intervalMs = 1000): PollState {
  const [state, setState] = useState<PollState>({ job: null, error: null });

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let polls = 0;

    const tick = async () => {
      try {
        const job = await api.job(jobId, controller.signal);
        if (controller.signal.aborted) return;
        if (job.status === "done" || job.status === "failed") {
          setState({ job, error: null });
          return;
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        const transient = err instanceof ApiError && (err.status === 429 || err.status === 503 || err.code === "network");
        if (!transient) {
          setState({ job: null, error: err instanceof ApiError ? err : new ApiError("Unexpected error") });
          return;
        }
      }
      polls += 1;
      if (polls >= MAX_POLLS) {
        setState({ job: null, error: new ApiError("Reading the receipt is taking too long.", null, "timeout") });
        return;
      }
      timer = setTimeout(() => void tick(), polls < 10 ? intervalMs : intervalMs * 2);
    };
    timer = setTimeout(() => void tick(), 0);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobId, intervalMs]);

  return state;
}
