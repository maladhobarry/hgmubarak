/**
 * Affichage des montants. Les montants arrivent de l'API en entiers (plus petite unité).
 * Séparateur de milliers : espace insécable fine, comme sur les reçus (1 250 000).
 */

const MINOR_UNITS: Record<string, number> = {
  XOF: 0,
  XAF: 0,
  GNF: 0,
  USD: 2,
  EUR: 2,
  CNY: 2,
  AED: 2,
};

const CURRENCY_LABEL: Record<string, string> = { XOF: "FCFA", XAF: "FCFA" };

export function formatAmount(amountMinor: number, currency: string): string {
  const digits = MINOR_UNITS[currency];
  if (digits === undefined) {
    throw new Error(`Devise inconnue : ${currency}`);
  }
  if (!Number.isSafeInteger(amountMinor)) {
    throw new Error("Le montant doit être un entier en plus petite unité.");
  }
  const value = amountMinor / 10 ** digits;
  const text = new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
  return `${text} ${CURRENCY_LABEL[currency] ?? currency}`;
}

const DATE_TIME = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** « 20/12/2026 17:03 », dans le fuseau de l'appareil. */
export function formatDateTime(iso: string): string {
  return DATE_TIME.format(new Date(iso));
}

/** « +221771234567 » -> « +221 77 123 45 67 » (numéros sénégalais) ; sinon inchangé. */
export function formatPhone(phone: string): string {
  const match = /^\+221(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(phone);
  return match ? `+221 ${match.slice(1).join(" ")}` : phone;
}
