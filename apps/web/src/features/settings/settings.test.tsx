import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../App";
import { bodyOf, json, mockApi } from "../../test-utils";
import type { Currency, Parametres } from "../cash/types";

const rate = (value: string | null, extra: Partial<Currency["current"]> = {}) => ({
  rate: value,
  rate_date: "2026-12-21",
  source: "online" as const,
  provider: "er-api",
  at: "2026-12-21T06:00:00Z",
  stale: false,
  ...extra,
});

const data: Parametres = {
  settings: {
    reference_currency: "XOF",
    timezone: "Africa/Dakar",
    rate_provider: "er-api",
    rate_hour: 6,
    default_credit_limit: 500_000,
    reminder_days: 7,
    rate_tolerance_pct: "2.00",
  },
  currencies: [
    { code: "XOF", name: "Franc CFA", symbol: "FCFA", decimals: 0, is_reference: true, fixed_rate: null, is_active: true, current: rate("1", { source: "fixed" }) },
    { code: "USD", name: "Dollar", symbol: "$", decimals: 2, is_reference: false, fixed_rate: null, is_active: true, current: rate("605.4000000000") },
    { code: "GNF", name: "Franc guinéen", symbol: "FG", decimals: 0, is_reference: false, fixed_rate: null, is_active: true, current: rate("0.0703000000", { stale: true, source: "manual" }) },
  ],
  modes: [
    { id: "m-1", code: "especes", name: "Espèces", kind: "cash", sort: 1, is_active: true, off_entities: [] },
    { id: "m-2", code: "wave", name: "Wave", kind: "mobile", sort: 3, is_active: true, off_entities: ["SM01-SN-BM01-B02"] },
  ],
  categories: [
    { id: "c-1", direction: "in", name: "Vente au comptant", sort: 1, is_active: true },
    { id: "c-2", direction: "out", name: "Transport", sort: 3, is_active: true },
  ],
};

async function openSettings(routes: Record<string, (url: string, init?: RequestInit) => unknown>) {
  const fetchMock = mockApi({
    "GET /caisses/soldes": () => json({ detail: "x" }, 500),
    "GET /parametres": () => data,
    ...routes,
  });
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Paramètres" }));
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Paramètres", () => {
  it("signale un taux qui n'est pas du jour", async () => {
    await openSettings({});
    expect(await screen.findByText(/Pas de taux du jour pour GNF/)).toBeInTheDocument();
    expect(screen.getByText("1 USD = 605,4 FCFA")).toBeInTheDocument();
    expect(screen.getByText("Monnaie de référence")).toBeInTheDocument();
  });

  it("ajoute la devise GNF avec son taux", async () => {
    const fetchMock = await openSettings({
      "POST /parametres/devises": () => new Response(JSON.stringify({ ...data.currencies[2], code: "GNF" }), { status: 201 }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter une devise" }));
    await userEvent.type(screen.getByLabelText("Code ISO (3 lettres)"), "gnf");
    await userEvent.type(screen.getByLabelText("Nom"), "Franc guinéen");
    await userEvent.type(screen.getByLabelText("Symbole"), "FG");
    await userEvent.selectOptions(screen.getByLabelText("Décimales"), "0");
    await userEvent.type(screen.getByLabelText("Taux du jour (facultatif)"), "0,0703");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter" }));
    expect(await screen.findByText("Devise GNF ajoutée : utilisable tout de suite.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /parametres/devises")).toEqual({ code: "gnf", name: "Franc guinéen", symbol: "FG", decimals: 0, rate: "0.0703" });
  });

  it("saisit un taux à la main", async () => {
    const fetchMock = await openSettings({ "POST /parametres/devises/USD/taux": () => new Response("{}", { status: 201 }) });
    await userEvent.click((await screen.findAllByRole("button", { name: "Modifier" }))[0] as HTMLElement);
    const input = screen.getByLabelText("Taux du jour : 1 USD = … FCFA");
    await userEvent.clear(input);
    await userEvent.type(input, "606,10");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("Taux USD enregistré.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /parametres/devises/USD/taux")).toEqual({ rate: "606.10" });
  });

  it("coupe un mode et change les seuils", async () => {
    const fetchMock = await openSettings({
      "PATCH /parametres/modes/m-1": () => ({}),
      "PATCH /parametres/reglages": () => data.settings,
    });
    await userEvent.click(await screen.findByRole("tab", { name: "Modes de paiement" }));
    expect(screen.getByText(/Coupé pour : SM01-SN-BM01-B02/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Espèces actif" }));
    expect(bodyOf(fetchMock, "PATCH /parametres/modes/m-1")).toEqual({ is_active: false });
    await userEvent.click(screen.getByRole("tab", { name: "Seuils" }));
    const reminder = screen.getByLabelText("Délai avant relance (jours)");
    await userEvent.clear(reminder);
    await userEvent.type(reminder, "10");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("Paramètres enregistrés.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "PATCH /parametres/reglages")).toMatchObject({ default_credit_limit: 500_000, reminder_days: 10, rate_tolerance_pct: "2.00" });
  });
});
