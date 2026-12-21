import { describe, expect, it } from "vitest";
import { addDays, digitsOnly, fcfa, formatDate, formatForeign, formatRate, groupDigits, parseForeign, todayIso, toReference } from "./money";

const NNBSP = "\u202f";

describe("money", () => {
  it("groups thousands like the receipts", () => {
    expect(fcfa(1_250_000)).toBe(`1${NNBSP}250${NNBSP}000 FCFA`);
    expect(groupDigits("385000")).toBe(`385${NNBSP}000`);
    expect(groupDigits("")).toBe("");
  });

  it("keeps digits only while typing", () => {
    expect(digitsOnly("1 250 000 FCFA")).toBe("1250000");
    expect(digitsOnly("007")).toBe("7");
    expect(digitsOnly("12345678901234567")).toHaveLength(13);
  });

  it("formats rates and dates", () => {
    expect(formatRate("655.9570000000")).toBe("655,957");
    expect(formatRate("600.0000000000")).toBe("600");
    expect(formatRate(null)).toBe("—");
    expect(formatDate("2026-12-21")).toBe("21/12/2026");
    expect(addDays("2026-12-30", 7)).toBe("2027-01-06");
    expect(todayIso(new Date("2026-12-21T23:30:00Z"))).toBe("2026-12-21");
  });

  it("parses and converts foreign amounts", () => {
    expect(parseForeign("100,5", 2)).toBe(10_050);
    expect(parseForeign("100,505", 2)).toBeNull();
    expect(parseForeign("abc", 2)).toBeNull();
    expect(parseForeign("0", 0)).toBeNull();
    expect(formatForeign(10_050, 2)).toBe("100,50");
    expect(toReference(10_050, 2, "655.957")).toBe(65_924);
    expect(toReference(1, 0, "2.5")).toBe(2);
    expect(toReference(3, 0, "0.5")).toBe(2);
  });
});
