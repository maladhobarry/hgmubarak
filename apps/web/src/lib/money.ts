/**
 * Montants et dates du lot 1. Les montants de l'API sont des entiers en FCFA (monnaie de
 * référence, sans décimales) ; les dates de l'organisation suivent le fuseau de Dakar.
 */

const GROUPED = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });

/** 1250000 -> « 1 250 000 FCFA ». */
export function fcfa(amount: number): string {
  return `${GROUPED.format(amount)} FCFA`;
}

/** Montant sans l'unité, pour les tableaux : « 1 250 000 ». */
export function grouped(amount: number): string {
  return GROUPED.format(amount);
}

/** Ne garde que les chiffres d'une saisie, sans zéro au début, 13 chiffres au plus. */
export function digitsOnly(raw: string): string {
  return raw.replace(/\D/g, "").replace(/^0+(?=\d)/, "").slice(0, 13);
}

/** « 1250000 » -> « 1 250 000 » pendant la saisie (ERG-03). */
export function groupDigits(digits: string): string {
  return digits === "" ? "" : GROUPED.format(Number(digits));
}

/** Taux « 655.9570000000 » -> « 655,957 ». */
export function formatRate(rate: string | null): string {
  if (rate === null) {
    return "—";
  }
  const [whole, decimals = ""] = rate.split(".");
  const kept = decimals.replace(/0+$/, "");
  return `${GROUPED.format(Number(whole))}${kept ? `,${kept}` : ""}`;
}

const ZONE = "Africa/Dakar";

/** Date du jour à Dakar, « AAAA-MM-JJ ». */
export function todayIso(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: ZONE }).format(now);
}

export function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** « 2026-12-21 » -> « 21/12/2026 ». */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return `${day}/${month}/${year}`;
}

const SHORT = new Intl.DateTimeFormat("fr-FR", { timeZone: ZONE, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

/** « 21/12 16:05 », à l'heure de Dakar. */
export function formatShort(iso: string): string {
  return SHORT.format(new Date(iso)).replace(",", "");
}

/** Montant en devise (plus petite unité) -> texte : 10050 EUR (2 décimales) -> « 100,50 ». */
export function formatForeign(amount: number, decimals: number): string {
  return new Intl.NumberFormat("fr-FR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(
    amount / 10 ** decimals,
  );
}

/** Saisie « 100,5 » en devise à 2 décimales -> 10050 (plus petite unité) ; null si invalide. */
export function parseForeign(raw: string, decimals: number): number | null {
  const clean = raw.replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d*)?$/.test(clean)) {
    return null;
  }
  const [whole, frac = ""] = clean.split(".");
  if (frac.length > decimals) {
    return null;
  }
  const value = Number(whole + frac.padEnd(decimals, "0"));
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

/** Montant en devise × taux, arrondi au franc (même règle que le serveur, demi au pair). */
export function toReference(foreignMinor: number, decimals: number, rate: string): number {
  const exact = (foreignMinor / 10 ** decimals) * Number(rate);
  const floor = Math.floor(exact);
  const diff = exact - floor;
  if (Math.abs(diff - 0.5) < 1e-9) {
    return floor % 2 === 0 ? floor : floor + 1;
  }
  return Math.round(exact);
}
