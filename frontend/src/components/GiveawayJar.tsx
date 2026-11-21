/** Decorative jar: coins stack up with the amount. Purely visual (aria-hidden); the amount is text. */
export function GiveawayJar({ coins }: { coins: number }) {
  const n = Math.max(0, Math.min(coins, 14));
  return (
    <svg viewBox="0 0 120 140" width="96" height="112" aria-hidden="true" className="shrink-0">
      <path d="M30 18h60v8c10 6 14 14 14 26v62a14 14 0 0 1-14 14H30a14 14 0 0 1-14-14V52c0-12 4-20 14-26z" fill="none" stroke="var(--color-line)" strokeWidth="3" />
      <rect x="26" y="8" width="68" height="10" rx="3" fill="var(--color-panel)" stroke="var(--color-line)" strokeWidth="2" />
      {Array.from({ length: n }, (_, i) => {
        const row = Math.floor(i / 3);
        const col = i % 3;
        return <ellipse key={i} cx={42 + col * 18 + (row % 2) * 6} cy={122 - row * 9} rx="10" ry="4.5" fill="var(--color-brass)" stroke="var(--color-brass-dim)" strokeWidth="1.5" />;
      })}
    </svg>
  );
}

/** One coin per minor unit up to the cap, so "0.02" shows two coins, nothing misleading. */
export function coinsFor(amount: string): number {
  const digits = amount.replace(/[^0-9]/g, "");
  const minor = Number.parseInt(digits.slice(-4) || "0", 10);
  return Math.min(minor, 14);
}
