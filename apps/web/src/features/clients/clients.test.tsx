import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../App";
import { bodyOf, CASHIER, json, mockApi } from "../../test-utils";
import type { Balances, BoxReference, ClientDetail, ClientList, CreditResult, PersonDetail } from "../cash/types";

const B1 = "SM01-SN-BM01-B01";
const ME = { ...CASHIER, permissions: { ...CASHIER.permissions, credits: ["lire" as const, "creer" as const] } };

const box: BoxReference = {
  code: B1,
  name: "Branche 1",
  is_active: true,
  reference_currency: "XOF",
  total: 100_000,
  modes: [
    { code: "especes", name: "Espèces", kind: "cash", balance: 100_000 },
    { code: "wave", name: "Wave", kind: "mobile", balance: 0 },
  ],
  categories: [],
  currencies: [],
  destinations: [],
};
const balances: Balances = {
  reference_currency: "XOF",
  modes: [],
  entities: [{ code: B1, name: "Branche 1", type: "branche", is_active: true, by_mode: {}, total: 100_000, transit_in: 0, transit_out: 0 }],
  totals: { by_mode: {}, boxes: 100_000, transit: 0, consolidated: 100_000 },
  pending: 0,
};

const fatou: ClientDetail = {
  id: "c-1",
  name: "Fatou Ndiaye",
  phone: "+221774123321",
  entity_code: B1,
  entity_name: "Branche 1",
  address: null,
  note: null,
  is_active: true,
  credit_limit: 200_000,
  limit: 200_000,
  balance: 185_000,
  status: { code: "late", late_days: 12, due_in: null, oldest_days: 23, over_limit: false },
  branches: [{ code: B1, name: "Branche 1", amount: 185_000 }],
  last_op_at: "2026-12-20T10:00:00Z",
  last_op_kind: "receive",
  last_op_amount: 40_000,
  operations: [
    {
      id: "op-1",
      kind: "give",
      amount: 225_000,
      due_date: "2026-12-09",
      note: null,
      entity_code: B1,
      entity_name: "Branche 1",
      mode: null,
      created_by: "Awa",
      created_at: "2026-11-28T10:00:00Z",
      cancelled: false,
      cancels_id: null,
      balance_after: 225_000,
    },
  ],
  open_debts: [],
};
const list: ClientList = {
  items: [fatou],
  summary: {
    total: 185_000,
    with_balance: 1,
    late_total: 185_000,
    late_count: 1,
    over_count: 0,
    aging: [
      { start: 0, end: 30, amount: 185_000 },
      { start: 31, end: 60, amount: 0 },
      { start: 61, end: 90, amount: 0 },
      { start: 91, end: null, amount: 0 },
    ],
  },
};

function routes(extra: Record<string, (url: string, init?: RequestInit) => unknown> = {}) {
  return {
    "GET /caisses/soldes": () => balances,
    [`GET /caisses/${B1}/reference`]: () => box,
    "GET /caisses/transferts": () => [],
    "GET /caisses/mouvements?limit=50": () => ({ items: [], count: 0, total_in: 0, total_out: 0 }),
    "GET /clients?": () => list,
    "GET /clients/c-1": () => fatou,
    ...extra,
  };
}

async function openClients() {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Clients et crédits" }));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Clients et crédits", () => {
  it("montre qui doit combien, et depuis quand", async () => {
    mockApi(routes(), ME);
    await openClients();
    expect(await screen.findByText("En retard · 12 j")).toBeInTheDocument();
    expect(screen.getByText("0 à 30 jours")).toBeInTheDocument();
    expect(screen.getByText("23 j")).toBeInTheDocument();
  });

  it("alerte au dépassement du plafond sans bloquer la vente", async () => {
    const result: CreditResult = { client: fatou, operation: null, allocations: [], over_limit: true, balance_before: 185_000, box_total: null };
    const fetchMock = mockApi(routes({ "POST /clients/c-1/donner": () => new Response(JSON.stringify(result), { status: 201 }) }), ME);
    await openClients();
    await userEvent.click(await screen.findByRole("button", { name: /Fatou Ndiaye/ }));
    expect(await screen.findByText("En retard de 12 jours")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Donner/ }));
    await userEvent.type(screen.getByLabelText("Je donne à crédit"), "60000");
    expect(screen.getByRole("alert")).toHaveTextContent("plafond de 200 000 FCFA dépassé");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    await userEvent.click(await screen.findByRole("button", { name: "Valider" }));
    expect(await screen.findByText("Vente à crédit enregistrée. Plafond dépassé : le gérant est prévenu.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /clients/c-1/donner")).toMatchObject({ entity_code: B1, amount: 60_000 });
  });

  it("montre l'imputation sur la plus ancienne dette avant de recevoir", async () => {
    const preview: CreditResult = {
      client: fatou,
      operation: null,
      allocations: [
        { op_id: "op-1", created_on: "2026-11-28", applied: 110_000, remaining_after: 0 },
        { op_id: "op-2", created_on: "2026-12-08", applied: 40_000, remaining_after: 35_000 },
      ],
      over_limit: false,
      balance_before: 185_000,
      box_total: null,
    };
    const fetchMock = mockApi(
      routes({
        "POST /clients/c-1/recevoir": (_url, init) => (String(init?.body).includes("dry_run") ? preview : { ...preview, box_total: 250_000 }),
      }),
      ME,
    );
    await openClients();
    await userEvent.click(await screen.findByRole("button", { name: /Fatou Ndiaye/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Recevoir/ }));
    await userEvent.type(screen.getByLabelText("Je reçois"), "150000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    const allocation = await screen.findByRole("region", { name: "Rembourse d'abord la dette la plus ancienne" });
    expect(within(allocation).getByText("Vente du 28/11/2026")).toBeInTheDocument();
    expect(within(allocation).getByText("Soldée")).toBeInTheDocument();
    expect(within(allocation).getByText("Reste 35 000")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Valider" }));
    expect(await screen.findByText("Remboursement enregistré.")).toBeInTheDocument();
    const calls = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/recevoir"));
    expect(calls).toHaveLength(2);
  });

  it("refuse sous le champ un remboursement plus grand que la dette", async () => {
    mockApi(routes(), ME);
    await openClients();
    await userEvent.click(await screen.findByRole("button", { name: /Fatou Ndiaye/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Recevoir/ }));
    await userEvent.type(screen.getByLabelText("Je reçois"), "200000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(screen.getByLabelText("Je reçois")).toHaveAccessibleDescription(expect.stringContaining("ne doit que 185"));
  });

  it("crée un client et affiche l'erreur de numéro sous le champ", async () => {
    const fetchMock = mockApi(
      routes({ "POST /clients": () => json({ detail: "Un client a déjà ce numéro : Awa.", field: "phone" }, 409) }),
      ME,
    );
    await openClients();
    await userEvent.click(await screen.findByRole("button", { name: "Nouveau client" }));
    await userEvent.type(screen.getByLabelText("Nom"), "Moussa");
    await userEvent.type(screen.getByLabelText("Téléphone"), "771234567");
    await userEvent.click(screen.getByRole("button", { name: "Créer le client" }));
    expect(await screen.findByText("Un client a déjà ce numéro : Awa.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /clients")).toMatchObject({ name: "Moussa", phone: "771234567", entity_code: B1 });
  });
});

describe("Particuliers", () => {
  const lender: PersonDetail = {
    id: "p-1",
    name: "Ibrahima Diop",
    phone: null,
    relation: "Prêteur",
    note: null,
    entity_code: B1,
    entity_name: "Branche 1",
    is_active: true,
    balance: -300_000,
    due_date: "2027-01-31",
    due_in: 41,
    operations: [],
  };

  it("affiche « je lui dois » et rembourse par la caisse", async () => {
    const fetchMock = mockApi(
      routes({
        "GET /particuliers": () => [lender],
        "GET /particuliers/p-1": () => lender,
        "POST /particuliers/p-1/operations": () => new Response(JSON.stringify({}), { status: 201 }),
      }),
      ME,
    );
    await openClients();
    await userEvent.click(screen.getByRole("tab", { name: "Particuliers" }));
    await userEvent.click(await screen.findByRole("button", { name: /Ibrahima Diop/ }));
    expect(await screen.findByText("Je lui dois")).toBeInTheDocument();
    expect(screen.getByText(/dans 41 jours/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Il me rembourse/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Je rembourse/ }));
    await userEvent.type(screen.getByLabelText("Montant"), "50000");
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    await userEvent.click(await screen.findByRole("button", { name: "Valider" }));
    expect(await screen.findByText("Opération enregistrée.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /particuliers/p-1/operations")).toMatchObject({ kind: "repay", amount: 50_000, mode: "especes" });
  });
});
