import type { Split } from "../types/api";

/** Spreadsheet apps execute cells starting with = + - @ (or tab/CR) as formulas. Names are
 *  user-typed, so such cells are prefixed with an apostrophe (OWASP CSV-injection guidance). */
export function csvCell(value: string): string {
  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[",\n\r]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function splitToCsv(split: Split, merchant: string | null): string {
  const rows: string[][] = [
    ["Merchant", merchant ?? ""],
    ["Currency", split.currency],
    ["Total", split.total],
    ["Policy", split.policy],
    [],
    ["Participant", "Amount"],
    ...split.participants.map((p) => [p.name, p.amount]),
    [],
    ["Giveaway Box", split.giveaway],
  ];
  return rows.map((r) => r.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

export function downloadCsv(filename: string, csv: string): void {
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
