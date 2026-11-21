import { describe, expect, it } from "vitest";
import { formatMinor, groupDigits, parseMinor } from "../src/lib/money";

describe("parseMinor", () => {
  it.each([["1004", 2, 100400n], ["1,004.5", 2, 100450n], ["0.01", 2, 1n], ["500", 0, 500n], ["1.234", 3, 1234n], [" 12.30 ", 2, 1230n]])("parses %s", (text, exp, minor) => {
    expect(parseMinor(text, exp)).toBe(minor);
  });
  it.each(["", "abc", "-5", "+5", "1e3", "1.", ".5", "1,00", "1 000", "NaN", "1.005", "٣٤٥", "１２３", "99999999999.00"])("rejects %j", (text) => {
    expect(parseMinor(text, 2)).toBeNull();
  });
  it("is strict about decimals per currency exponent", () => {
    expect(parseMinor("10.5", 0)).toBeNull();
    expect(parseMinor("1.2345", 3)).toBeNull();
  });
  it("never loses precision on huge values (bigint, not float)", () => {
    expect(parseMinor("9999999999.99", 2)).toBe(999999999999n);
  });
});

describe("formatMinor / groupDigits", () => {
  it("formats per exponent", () => {
    expect(formatMinor(100400n, 2)).toBe("1004.00");
    expect(formatMinor(1n, 2)).toBe("0.01");
    expect(formatMinor(500n, 0)).toBe("500");
    expect(formatMinor(5n, 3)).toBe("0.005");
  });
  it("round-trips 2000 random amounts for every exponent", () => {
    for (let i = 0; i < 2000; i++) {
      const exp = i % 4;
      const minor = BigInt(Math.floor(Math.random() * 1e9)) * BigInt(Math.floor(Math.random() * 1e3));
      expect(parseMinor(formatMinor(minor, exp), exp)).toBe(minor);
    }
  });
  it("groups digits for display only", () => {
    expect(groupDigits("1004.00")).toBe("1,004.00");
    expect(groupDigits("1234567")).toBe("1,234,567");
    expect(groupDigits("0.02")).toBe("0.02");
  });
});
