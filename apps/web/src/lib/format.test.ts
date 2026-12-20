import { describe, expect, it } from "vitest";
import { formatAmount, formatPhone } from "./format";

const normalize = (text: string) => text.replace(/[\u202f\u00a0]/g, " ");

describe("formatAmount", () => {
  it("affiche le franc CFA sans décimales, avec FCFA", () => {
    expect(normalize(formatAmount(1_250_000, "XOF"))).toBe("1 250 000 FCFA");
  });

  it("affiche les dollars avec deux décimales", () => {
    expect(normalize(formatAmount(1250, "USD"))).toBe("12,50 USD");
  });

  it("refuse une devise inconnue", () => {
    expect(() => formatAmount(1, "ZZZ")).toThrow("Devise inconnue");
  });

  it("refuse un montant non entier", () => {
    expect(() => formatAmount(1.5, "XOF")).toThrow("entier");
  });
});

describe("formatPhone", () => {
  it("groupe les chiffres d'un numéro sénégalais", () => {
    expect(formatPhone("+221771234567")).toBe("+221 77 123 45 67");
  });

  it("laisse les autres numéros tels quels", () => {
    expect(formatPhone("+224620000000")).toBe("+224620000000");
  });
});
