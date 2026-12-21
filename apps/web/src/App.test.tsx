import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Entity, EntityDetail } from "./features/organisation/types";
import { ADMIN, CASHIER, mockApi } from "./test-utils";

const base = { address: null, phone: null, manager_name: null, created_at: "2026-12-20T00:00:00Z", is_active: true };
const ROOT: Entity = { ...base, code: "SM01", name: "Société mère", type: "societe_mere", parent_code: null, depth: 0 };
const SHOP: Entity = { ...base, code: "SM01-SN-BM01", name: "Boutique mère Dakar", type: "boutique_mere", parent_code: "SM01-SN", depth: 2 };
const B1: Entity = { ...base, code: "SM01-SN-BM01-B01", name: "Branche 1", type: "branche", parent_code: "SM01-SN-BM01", depth: 3 };

const detailOf = (entity: Entity, extra: Partial<EntityDetail> = {}): EntityDetail => ({
  ...entity,
  lineage: [{ code: entity.code, name: entity.name, type: entity.type }],
  children: [],
  next_child_type: "branche",
  next_child_code: `${entity.code}-B02`,
  ...extra,
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** La première page est « Caisses » : on ouvre « Organisation » depuis le menu. */
async function openOrganisation() {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Organisation" }));
}

describe("Organisation", () => {
  it("affiche l'arbre et la fiche de la première entité", async () => {
    mockApi({
      "GET /entites": () => [ROOT, SHOP, B1],
      "GET /entites/SM01": () => detailOf(ROOT, { next_child_type: "pays", next_child_code: null }),
    });
    await openOrganisation();
    const tree = await screen.findByRole("region", { name: "Arbre des entités" });
    expect(within(tree).getByText("SM01-SN-BM01-B01")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Ajouter un pays" })).toBeInTheDocument();
  });

  it("propose de créer la société mère quand il n'y a rien", async () => {
    const fetchMock = mockApi({
      "GET /entites": () => [],
      "POST /entites": () => new Response(JSON.stringify(ROOT), { status: 201 }),
    });
    await openOrganisation();
    await userEvent.click(await screen.findByRole("button", { name: "Créer la société mère" }));
    await userEvent.type(screen.getByLabelText("Nom"), "Société mère");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({ parent_code: null, type: "societe_mere", name: "Société mère" });
  });

  it("ajoute une branche sous la boutique mère choisie et annonce son code", async () => {
    const created: Entity = { ...B1, code: "SM01-SN-BM01-B02", name: "Branche Liberté" };
    let list = [ROOT, SHOP, B1];
    const fetchMock = mockApi({
      "GET /entites": () => list,
      "GET /entites/SM01": () => detailOf(ROOT, { next_child_type: "pays", next_child_code: null }),
      "GET /entites/SM01-SN-BM01": () => detailOf(SHOP),
      "GET /entites/SM01-SN-BM01-B02": () => detailOf(created, { next_child_type: "sous_branche" }),
      "POST /entites": () => {
        list = [...list, created];
        return new Response(JSON.stringify(created), { status: 201 });
      },
    });
    await openOrganisation();
    await userEvent.click(await screen.findByRole("button", { name: /^Boutique mère Dakar/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter une branche" }));
    expect(screen.getAllByText("SM01-SN-BM01-B02").length).toBeGreaterThan(0);
    await userEvent.type(screen.getByLabelText("Nom"), "Branche Liberté");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("C'est fait : « Branche Liberté » a le code SM01-SN-BM01-B02.")).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({ parent_code: "SM01-SN-BM01", type: "branche" });
  });

  it("affiche le message d'erreur du serveur en clair", async () => {
    mockApi({
      "GET /entites": () => [ROOT],
      "GET /entites/SM01": () => detailOf(ROOT),
      "POST /entites/SM01/desactiver": () =>
        new Response(JSON.stringify({ detail: "Entité introuvable : SM01" }), { status: 404 }),
    });
    await openOrganisation();
    await userEvent.click(await screen.findByRole("button", { name: "Désactiver" }));
    await userEvent.type(screen.getByLabelText("Motif"), "Boutique fermée");
    await userEvent.click(screen.getAllByRole("button", { name: "Désactiver" }).at(-1)!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Entité introuvable : SM01");
  });

  it("signale un serveur injoignable", async () => {
    const fetchMock = mockApi({});
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/auth/moi")) {
        return new Response(JSON.stringify(ADMIN), { status: 200 });
      }
      throw new TypeError("réseau");
    });
    await openOrganisation();
    expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de joindre le serveur");
  });

  it("montre l'organisation en consultation seule à un non-administrateur", async () => {
    mockApi(
      {
        "GET /entites": () => [ROOT, SHOP],
        "GET /entites/SM01": () => detailOf(ROOT, { next_child_type: "pays", next_child_code: null }),
      },
      CASHIER,
    );
    await openOrganisation();
    expect(await screen.findByText(/Consultation seule/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ajouter un pays" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Modifier" })).not.toBeInTheDocument();
  });
});

describe("Arbre repliable", () => {
  it("replie une entité et indique combien sont masquées", async () => {
    mockApi({
      "GET /entites": () => [ROOT, SHOP, B1],
      "GET /entites/SM01": () => detailOf(ROOT, { next_child_type: "pays", next_child_code: null }),
    });
    await openOrganisation();
    const tree = await screen.findByRole("region", { name: "Arbre des entités" });
    await userEvent.click(within(tree).getByRole("button", { name: "Replier Boutique mère Dakar" }));
    expect(within(tree).queryByText("SM01-SN-BM01-B01")).not.toBeInTheDocument();
    expect(within(tree).getByText(/1 masquée/)).toBeInTheDocument();
    await userEvent.click(within(tree).getByRole("button", { name: "tout" }));
    expect(within(tree).getByText("SM01-SN-BM01-B01")).toBeInTheDocument();
  });

  it("propose une nouvelle société mère à un administrateur de toute l'organisation", async () => {
    const fetchMock = mockApi({
      "GET /entites": () => [ROOT],
      "GET /entites/SM01": () => detailOf(ROOT, { next_child_type: "pays", next_child_code: null }),
      "POST /entites": () => new Response(JSON.stringify({ ...ROOT, code: "SM02", name: "Groupe 2" }), { status: 201 }),
      "GET /entites/SM02": () => detailOf({ ...ROOT, code: "SM02", name: "Groupe 2" }),
    });
    await openOrganisation();
    await userEvent.click(await screen.findByRole("button", { name: "Nouvelle société mère" }));
    await userEvent.type(screen.getByLabelText("Nom"), "Groupe 2");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("C'est fait : « Groupe 2 » a le code SM02.")).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({ parent_code: null, type: "societe_mere" });
  });
});
