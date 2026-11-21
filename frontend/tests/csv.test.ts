import { describe, expect, it } from "vitest";
import { csvCell, splitToCsv } from "../src/lib/csv";
import type { Split } from "../src/types/api";

describe("csv export", () => {
  it("neutralises spreadsheet formula injection", () => {
    for (const evil of ["=HYPERLINK(\"http://evil\")", "+1+1", "-2+3", "@SUM(A1)", "\t=cmd"]) {
      expect(csvCell(evil).replace(/^"/, "")).toMatch(/^'/);
    }
  });
  it("quotes commas, quotes and newlines", () => {
    expect(csvCell("a,b")).toBe('"a,b"');
    expect(csvCell('say "hi"')).toBe('"say ""hi"""');
    expect(csvCell("line1\nline2")).toBe('"line1\nline2"');
    expect(csvCell("plain")).toBe("plain");
  });
  it("builds the summary", () => {
    const split = { currency: "PKR", total: "1004.00", policy: "giveaway_box", giveaway: "0.02", participants: [{ position: 1, name: "=evil()", amount: "334.66" }] } as unknown as Split;
    const csv = splitToCsv(split, "Al, Barkat");
    expect(csv).toContain('Merchant,"Al, Barkat"');
    expect(csv).toContain("'=evil(),334.66");
    expect(csv).toContain("Giveaway Box,0.02");
  });
});
