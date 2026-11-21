import { Alert, Button, Card, Spinner } from "../components/ui";
import { useJobPolling } from "../hooks/useJobPolling";
import { describeError } from "../services/api";
import type { Draft } from "../types/api";

const JOB_ERRORS: Record<string, string> = {
  ocr_timeout: "Reading the receipt took too long.",
  ocr_unavailable: "The receipt reader is unavailable right now.",
  ocr_failed: "We couldn't read that receipt.",
};

export function ProcessingStep({ jobId, onDone, onRetry, onManual }: { jobId: string; onDone: (draft: Draft) => void; onRetry: () => void; onManual: () => void }) {
  const { job, error } = useJobPolling(jobId);

  if (job?.status === "done" && job.draft) {
    return (
      <Card>
        <h2 className="font-display text-2xl">Receipt read</h2>
        <p className="mt-1 text-sm text-muted">Next you'll check every figure. OCR can misread digits, so nothing is final until you confirm.</p>
        <Button className="mt-5" onClick={() => onDone(job.draft as Draft)}>Review the details</Button>
      </Card>
    );
  }
  if (job?.status === "failed" || error) {
    const message = job?.status === "failed" ? (JOB_ERRORS[job.error_code ?? ""] ?? JOB_ERRORS.ocr_failed) : describeError(error);
    return (
      <Card>
        <Alert tone="error">{message}</Alert>
        <div className="mt-4 flex gap-3">
          <Button onClick={onRetry}>Try another photo</Button>
          <Button variant="ghost" onClick={onManual}>Enter it by hand</Button>
        </div>
      </Card>
    );
  }
  return (
    <Card>
      <h2 className="font-display text-2xl">Reading your receipt</h2>
      <div className="mt-4" aria-live="polite">
        <Spinner label="Extracting text. This can take a little while on the free server." />
      </div>
    </Card>
  );
}
