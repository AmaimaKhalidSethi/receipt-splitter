/**
 * DISPLAY-ONLY money helpers. The server is the authority for every amount: it re-parses and
 * recomputes. These exist so the review form can show a live preview. They use bigint minor
 * units (never floats), mirroring the backend's strict parser: ASCII digits only, optional
 * thousands commas, no signs, and no more decimals than the currency allows.
 */

export const EXPONENTS: Record<string, number> = { PKR: 2, USD: 2 };
export const SUPPORTED_CURRENCIES = Object.keys(EXPONENTS);
export const MAX_MINOR = 10n ** 12n;

const AMOUNT = /^(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?$/; // JS \d is ASCII-only without the u flag

export function parseMinor(text: string, exponent: number): bigint | null {
  const m = AMOUNT.exec(text.trim());
  if (!m) return null;
  const frac = m[2] ?? "";
  if (frac.length > exponent) return null;
  const whole = BigInt((m[1] ?? "0").replace(/,/g, ""));
  const minor = whole * 10n ** BigInt(exponent) + BigInt(frac.padEnd(exponent, "0") || "0");
  return minor > MAX_MINOR ? null : minor;
}

export function formatMinor(minor: bigint, exponent: number): string {
  if (exponent === 0) return minor.toString();
  const unit = 10n ** BigInt(exponent);
  const frac = (minor % unit).toString().padStart(exponent, "0");
  return `${minor / unit}.${frac}`;
}

/** "1004.00" -> "1,004.00" for display (strings in, strings out; no arithmetic). */
export function groupDigits(amount: string): string {
  const [whole = "", frac] = amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return frac === undefined ? grouped : `${grouped}.${frac}`;
}
