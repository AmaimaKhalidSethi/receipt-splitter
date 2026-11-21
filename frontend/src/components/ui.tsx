import { useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { groupDigits } from "../lib/money";

type Variant = "primary" | "ghost" | "danger";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-fg text-ink hover:bg-white disabled:bg-panel disabled:text-muted",
  ghost: "border border-line text-fg hover:bg-panel disabled:text-muted",
  danger: "border border-rose/50 text-rose hover:bg-rose/10",
};

export function Button({ variant = "primary", loading = false, children, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed ${VARIANTS[variant]} ${rest.className ?? ""}`}
    >
      {loading && <Spinner />}
      {children}
    </button>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span role={label ? "status" : undefined} className="inline-flex items-center gap-2">
      <span aria-hidden="true" className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-muted border-t-fg" />
      {label && <span className="text-sm text-muted">{label}</span>}
    </span>
  );
}

export function TextField({ label, error, hint, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string | null; hint?: string }) {
  const id = useId();
  const errId = `${id}-err`;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm text-muted">{label}</label>
      <input
        id={id}
        {...rest}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errId : undefined}
        className={`w-full rounded-md border bg-graphite px-3 py-2 text-fg placeholder:text-muted/60 ${error ? "border-rose" : "border-line"} ${rest.className ?? ""}`}
      />
      {hint && !error && <p className="mt-1 text-xs text-muted">{hint}</p>}
      {error && <p id={errId} className="mt-1 text-xs text-rose">{error}</p>}
    </div>
  );
}

const TONES = { error: "border-rose/50 text-rose", warn: "border-brass/50 text-brass", info: "border-line text-muted", ok: "border-teal/50 text-teal" } as const;
export function Alert({ tone = "info", children }: { tone?: keyof typeof TONES; children: ReactNode }) {
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-md border bg-graphite px-4 py-3 text-sm ${TONES[tone]}`}>
      {children}
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-lg border border-line bg-graphite p-5 ${className}`}>{children}</section>;
}

export function Money({ amount, currency, className = "" }: { amount: string; currency?: string; className?: string }) {
  return (
    <span className={`money ${className}`}>
      {currency && <span className="mr-1 text-muted">{currency}</span>}
      {groupDigits(amount)}
    </span>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line px-6 py-10 text-center">
      <p className="font-display text-lg">{title}</p>
      {children && <div className="mt-2 text-sm text-muted">{children}</div>}
    </div>
  );
}

export function StepIndicator({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-6 flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label="Progress">
      {steps.map((s, i) => (
        <li key={s} aria-current={i === current ? "step" : undefined} className={i === current ? "text-fg" : i < current ? "text-teal" : "text-muted"}>
          <span className="money mr-1.5">{i + 1}</span>
          {s}
        </li>
      ))}
    </ol>
  );
}
