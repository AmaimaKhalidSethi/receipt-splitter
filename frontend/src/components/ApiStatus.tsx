import type { ApiStatus as Status } from "../hooks/useApiHealth";

const COPY: Record<Status, { label: string; dot: string }> = {
  checking: { label: "Contacting server…", dot: "bg-zinc-500" },
  waking: { label: "Waking the server, this can take up to a minute…", dot: "bg-amber-400" },
  online: { label: "Server online", dot: "bg-emerald-400" },
  offline: { label: "Server unreachable", dot: "bg-rose-400" },
};

export function ApiStatus({ status }: { status: Status }) {
  const { label, dot } = COPY[status];
  return (
    // role="status" is a polite live region: screen readers announce state changes.
    <p role="status" className="flex items-center gap-2 text-sm text-zinc-400">
      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${dot}`} />
      {label}
    </p>
  );
}
