import { useState } from "react";
import { Alert, Button, Card } from "../components/ui";
import { api, describeError } from "../services/api";

export const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

/** Client checks are a courtesy for fast feedback only. The server re-validates everything. */
export function precheck(file: File): string | null {
  if (!TYPES.includes(file.type)) return "Please choose a JPEG, PNG or WebP image.";
  if (file.size > MAX_BYTES) return "That file is larger than 5 MB.";
  if (file.size === 0) return "That file is empty.";
  return null;
}

export function UploadStep({ onUploaded, onManual }: { onUploaded: (jobId: string) => void; onManual: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handle(file: File | undefined) {
    if (!file) return;
    const problem = precheck(file);
    if (problem) return setError(problem);
    setError(null);
    setBusy(true);
    try {
      const { job_id } = await api.upload(file);
      onUploaded(job_id);
    } catch (err) {
      setError(describeError(err));
      setBusy(false);
    }
  }

  return (
    <Card>
      <h2 className="font-display text-2xl">Upload a receipt</h2>
      <p className="mt-1 text-sm text-muted">A photo or screenshot, up to 5 MB. The image is read once and never stored.</p>
      <label className="mt-5 flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed border-line px-6 py-10 text-center hover:bg-panel">
        <span className="text-sm">Choose an image</span>
        <span className="text-xs text-muted">JPEG, PNG or WebP</span>
        <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy} onChange={(e) => void handle(e.target.files?.[0])} />
      </label>
      {error && <div className="mt-4"><Alert tone="error">{error}</Alert></div>}
      <div className="mt-5 flex items-center justify-between text-sm">
        <span className="text-muted">No usable photo?</span>
        <Button variant="ghost" onClick={onManual}>Enter the receipt by hand</Button>
      </div>
    </Card>
  );
}
