import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../App";
import { ADMIN, bodyOf, CASHIER, json, mockApi } from "../../test-utils";
import type { Balances, BoxReference, MovementPage, Transfer } from "./types";

const B1 = "SM01-SN-BM01-B01";
const BM = "SM01-SN-BM01";
const NB = "\u202f";

const reference: BoxReference = {
  code: B1,
  name: "Branche 1",
  is_active: true,
  reference_currency: "XOF",
  total: 623_500,
  modes: [
    { code: "especes", name: "Espèces", kind: "cash", balance: 385_000 },
    { code: "orange_money", name: "Orange Money", kind: "mobile", balance: 142_500 },
    { code: "wave", name: "Wave", kind: "mobile", balance: 96_000 },
  ],
  categories: [
    { id: "c-in", direction: "in", name: "Vente au comptant" },
    { id: "c-tr", direction: "out", name: "Transport" },
    { id: "c-pe", direction: "out", name: "Personnel" },
  ],
  currencies: [{ code: "EUR", name: "Euro", symbol: "€", decimals: 2, rate: "655.9570000000", stale: false }],
  destinations: [{ code: BM, name: "Boutique mère Dakar", type: "boutique_mere", relation: "parent" }],
};

const single: Balances = {
  reference_currency: "XOF",
  modes: reference.modes,
  entities: [{ code: B1, name: "Branche 1", type: "branche", is_active: true, by_mode: { especes: 385_000 }, total: 623_500, transit_out: 0, transit_in: 0 }],
  totals: { by_mode: {}, boxes: 623_500, transit: 0, consolidated: 623_500 },
  pending: 0,
};

const emptyPage: MovementPage = { items: [], count: 0, total_in: 0, total_out: 0 };

function cashierRoutes(extra: Record<string, (url: string, init?: RequestInit) => unknown> = {}) {
  return {
    "GET /caisses/soldes": () => single,
    [`GET /caisses/${B1}/reference`]: () => reference,
    "GET /caisses/transferts": () => [],
    "GET /caisses/mouvements?limit=50": () => emptyPage,
    ...extra,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Caisse de la caissière", () => {
  it("montre le total et le détail par mode", async () => {
    mockApi(cashierRoutes(), CASHIER);
    render(<App />);
    const box = await screen.findByRole("region", { name: "Ma caisse" });
    expect(box.textContent).toContain(`623${NB}500`);
    expect(within(box).getByText("Orange Money")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verser" })).toBeInTheDocument();
  });

  it("enregistre une sortie en trois gestes, avec confirmation", async () => {
    const fetchMock = mockApi(
      cashierRoutes({
        [`POST /caisses/${B1}/mouvements`]: () => new Response(JSON.stringify({}), { status: 201 }),
      }),
      CASHIER,
    );
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Sortie" }));
    await userEvent.click(screen.getByRole("button", { name: "5" }));
    await userEvent.click(screen.getByRole("button", { name: "000" }));
    expect(screen.getByLabelText("Montant")).toHaveValue(`5${NB}000`);
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(await screen.findByText("Vérifiez avant de valider")).toBeInTheDocument();
    expect(screen.getByText("380 000 FCFA")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Valider" }));
    expect(await screen.findByText("C'est enregistré.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, `POST /caisses/${B1}/mouvements`)).toMatchObject({
      direction: "out",
      mode: "especes",
      amount: 5000,
      category_id: "c-tr",
    });
  });

  it("refuse sous le champ une sortie plus grande que le mode", async () => {
    mockApi(cashierRoutes(), CASHIER);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Sortie" }));
    await userEvent.type(screen.getByLabelText("Montant"), "400000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(screen.getByLabelText("Montant")).toHaveAccessibleDescription(expect.stringContaining("Il n'y a que 385"));
  });

  it("demande un montant avant de continuer", async () => {
    mockApi(cashierRoutes(), CASHIER);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Entrée" }));
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(screen.getByLabelText("Montant")).toHaveAttribute("aria-invalid", "true");
  });

  it("verse à la boutique mère : l'argent passe en transit", async () => {
    const sent: Transfer = {
      id: "t-1",
      from_code: B1,
      from_name: "Branche 1",
      to_code: BM,
      to_name: "Boutique mère Dakar",
      from_mode: { code: "especes", name: "Espèces", kind: "cash" },
      to_mode: { code: "especes", name: "Espèces", kind: "cash" },
      amount: 250_000,
      status: "sent",
      note: null,
      sent_by: "Awa",
      sent_at: "2026-12-21T14:20:00Z",
      closed_by: null,
      closed_at: null,
      cancel_reason: null,
      can_receive: false,
      can_cancel: true,
    };
    const fetchMock = mockApi(
      cashierRoutes({ [`POST /caisses/${B1}/transferts`]: () => new Response(JSON.stringify(sent), { status: 201 }) }),
      CASHIER,
    );
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Verser" }));
    expect(screen.getAllByText(/reste « en transit »/).length).toBeGreaterThan(0);
    await userEvent.type(screen.getByLabelText("Montant"), "250000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    await userEvent.click(await screen.findByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText("Envoyé : l'argent est en transit jusqu'à la confirmation.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, `POST /caisses/${B1}/transferts`)).toMatchObject({ to_code: BM, from_mode: "especes", amount: 250_000 });
  });
});

describe("Vue d'ensemble du responsable", () => {
  const several: Balances = {
    reference_currency: "XOF",
    modes: [
      { code: "especes", name: "Espèces", kind: "cash" },
      { code: "wave", name: "Wave", kind: "mobile" },
    ],
    entities: [
      { code: BM, name: "Boutique mère Dakar", type: "boutique_mere", is_active: true, by_mode: { especes: 2_450_000 }, total: 2_450_000, transit_out: 0, transit_in: 250_000 },
      { code: B1, name: "Branche 1", type: "branche", is_active: true, by_mode: { especes: 135_000 }, total: 135_000, transit_out: 250_000, transit_in: 0 },
    ],
    totals: { by_mode: { especes: 2_585_000 }, boxes: 2_585_000, transit: 250_000, consolidated: 2_835_000 },
    pending: 1,
  };
  const pending: Transfer = {
    id: "t-1",
    from_code: B1,
    from_name: "Branche 1",
    to_code: BM,
    to_name: "Boutique mère Dakar",
    from_mode: { code: "especes", name: "Espèces", kind: "cash" },
    to_mode: { code: "especes", name: "Espèces", kind: "cash" },
    amount: 250_000,
    status: "sent",
    note: null,
    sent_by: "Awa",
    sent_at: "2026-12-21T14:20:00Z",
    closed_by: null,
    closed_at: null,
    cancel_reason: null,
    can_receive: true,
    can_cancel: false,
  };

  it("montre caisses + transit = total consolidé, et confirme une réception", async () => {
    const fetchMock = mockApi(
      {
        "GET /caisses/soldes": () => several,
        [`GET /caisses/${BM}/reference`]: () => ({ ...reference, code: BM, name: "Boutique mère Dakar", destinations: [] }),
        "GET /caisses/transferts": () => [pending],
        "GET /caisses/mouvements?limit=50": () => emptyPage,
        "POST /caisses/transferts/t-1/recevoir": () => ({ ...pending, status: "received" }),
      },
      { ...ADMIN, entity: { code: BM, name: "Boutique mère Dakar" } },
    );
    render(<App />);
    expect(await screen.findByText("2 835 000 FCFA")).toBeInTheDocument();
    expect(screen.getByText("250 000 à recevoir")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Confirmer la réception" }));
    expect(await screen.findByText("Réception confirmée : l'argent est entré dans la caisse.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url, init]) => String(url).endsWith("/recevoir") && init?.method === "POST")).toBe(true);
  });

  it("annule un mouvement avec un motif", async () => {
    const page: MovementPage = {
      count: 1,
      total_in: 10_000,
      total_out: 0,
      items: [
        {
          id: "m-1",
          entity_code: B1,
          entity_name: "Branche 1",
          mode: { code: "especes", name: "Espèces", kind: "cash" },
          direction: "in",
          kind: "entry",
          amount: 10_000,
          category: "Vente au comptant",
          note: null,
          party: null,
          currency_code: null,
          foreign_amount: null,
          rate: null,
          transfer_id: null,
          client_id: null,
          person_id: null,
          cancels_id: null,
          cancelled: false,
          created_by: "Awa",
          created_at: "2026-12-21T10:00:00Z",
        },
      ],
    };
    const fetchMock = mockApi({
      "GET /caisses/soldes": () => several,
      [`GET /caisses/${BM}/reference`]: () => ({ ...reference, code: BM, name: "Boutique mère Dakar" }),
      "GET /caisses/transferts": () => [],
      "GET /caisses/mouvements?limit=50": () => page,
      "POST /caisses/mouvements/m-1/annuler": () => ({}),
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Annuler" }));
    await userEvent.type(screen.getByLabelText("Motif"), "Doublon");
    const form = screen.getByRole("form", { name: "Annuler ce mouvement" });
    await userEvent.click(within(form).getByRole("button", { name: "Confirmer l'annulation" }));
    expect(await screen.findByText("Mouvement annulé.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /caisses/mouvements/m-1/annuler")).toEqual({ reason: "Doublon" });
  });

  it("signale l'absence de caisse", async () => {
    mockApi({ "GET /caisses/soldes": () => ({ ...single, entities: [] }) }, CASHIER);
    render(<App />);
    expect(await screen.findByText("Aucune caisse dans votre périmètre.")).toBeInTheDocument();
  });

  it("passe l'erreur du serveur sous le champ", async () => {
    mockApi(
      cashierRoutes({
        [`POST /caisses/${B1}/mouvements`]: () => json({ detail: "Le mode Wave n'est pas actif ici.", field: "mode" }, 422),
      }),
      CASHIER,
    );
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Entrée" }));
    await userEvent.type(screen.getByLabelText("Montant"), "1000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    await userEvent.click(await screen.findByRole("button", { name: "Valider" }));
    expect(await screen.findByText("Le mode Wave n'est pas actif ici.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continuer" })).toBeInTheDocument();
  });
});
