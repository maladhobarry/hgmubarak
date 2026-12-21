import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../../App";
import { ADMIN, CASHIER, bodyOf, json, mockApi } from "../../test-utils";
import type { Catalogue, RoleRow, UserRow } from "./types";

const CATALOGUE: Catalogue = {
  modules: ["organisation", "caisses", "credits", "fournisseurs", "pieces", "tableaux", "parametres", "audit", "utilisateurs"],
  actions: ["lire", "creer", "modifier", "supprimer", "valider", "exporter"],
  read_only_actions: ["lire", "exporter"],
};

const role = (over: Partial<RoleRow>): RoleRow => ({
  id: "r-x",
  code: "x",
  name: "X",
  is_system: true,
  is_admin: false,
  read_only: false,
  pin_allowed: false,
  include_children: true,
  permissions: {},
  holders: [],
  ...over,
});

const ROLES: RoleRow[] = [
  role({ id: "r-admin", code: "admin", name: "Super administrateur", is_admin: true }),
  role({
    id: "r-gerant",
    code: "gerant",
    name: "Gérant de branche",
    permissions: { organisation: ["lire"], caisses: ["lire", "creer"] },
    holders: [{ id: "u-9", full_name: "Moussa Fall", entity_code: "SM01-SN-BM01-B01" }],
  }),
  role({ id: "r-audit", code: "auditeur", name: "Auditeur", read_only: true, permissions: { audit: ["lire"] } }),
];

const AWA: UserRow = {
  id: "u-2",
  phone: "+221770000002",
  full_name: "Awa Ndiaye",
  role: { code: "caissier", name: "Caissier" },
  entity_code: "SM01-SN-BM01-B01",
  entity_name: "Branche 1",
  is_active: true,
  locked: true,
  must_change_password: false,
  last_login_at: null,
  mfa_enabled: false,
  deletion_requested: false,
  deletion_reason: null,
  deleted: false,
  purge_from: null,
  purged: false,
};

const ENTITY = (code: string, name: string, depth: number) => ({
  code,
  name,
  type: "branche" as const,
  parent_code: null,
  depth,
  is_active: true,
  address: null,
  phone: null,
  manager_name: null,
  created_at: "2026-12-20T00:00:00Z",
});

const BASE = {
  "GET /entites": () => [
    ENTITY("SM01", "Société mère", 0),
    ENTITY("SM01-SN-BM01-B01", "Branche Liberté", 3),
    ENTITY("SM01-SN-BM01-B02", "Branche Médina", 3),
  ],
  "GET /utilisateurs": () => [AWA],
  "GET /roles": () => ROLES,
  "GET /roles/catalogue": () => CATALOGUE,
  "GET /utilisateurs/u-2/appareils": () => [],
};

async function openUsers() {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Utilisateurs et droits" }));
}

describe("Utilisateurs et droits", () => {
  it("n'apparaît pas dans le menu sans le droit de lire les utilisateurs", async () => {
    mockApi(BASE, CASHIER);
    render(<App />);
    await screen.findByRole("button", { name: "Mon compte" });
    expect(screen.queryByRole("button", { name: "Utilisateurs et droits" })).not.toBeInTheDocument();
  });

  it("ajoute une personne et montre une seule fois son mot de passe provisoire", async () => {
    const fetchMock = mockApi({
      ...BASE,
      "POST /utilisateurs": () =>
        json({ ...AWA, id: "u-3", full_name: "Fatou Sow", locked: false, must_change_password: true, temporary_password: "abcd-efgh-jkmn" }, 201),
    });
    await openUsers();
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter une personne" }));
    await userEvent.type(screen.getByLabelText("Nom complet"), "Fatou Sow");
    await userEvent.type(screen.getByLabelText("Numéro de téléphone"), "77 000 00 77");
    await userEvent.selectOptions(screen.getByLabelText("Rôle"), "gerant");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("abcd-efgh-jkmn")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /utilisateurs")).toEqual({
      full_name: "Fatou Sow",
      phone: "77 000 00 77",
      role: "gerant",
      entity_code: null,
    });
    await userEvent.click(screen.getByRole("button", { name: "C'est noté" }));
    expect(screen.queryByText("abcd-efgh-jkmn")).not.toBeInTheDocument();
  });

  it("retrouve une branche en tapant son nom et la choisit d'office si elle est seule", async () => {
    mockApi(BASE);
    await openUsers();
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter une personne" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Tapez un nom ou un code" }), "médina");
    expect(screen.getByText("1 entité trouvée")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Rattachée à" })).toHaveValue("SM01-SN-BM01-B02");
  });

  it("débloque un compte avec un motif", async () => {
    const fetchMock = mockApi({ ...BASE, "POST /utilisateurs/u-2/debloquer": () => ({ ...AWA, locked: false }) });
    await openUsers();
    await userEvent.click(await screen.findByRole("button", { name: /Awa Ndiaye/ }));
    expect(screen.getAllByText("Bloqué").length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Débloquer" }));
    await userEvent.type(screen.getByLabelText("Motif"), "Vérifié au téléphone");
    await userEvent.click(within(screen.getByRole("form", { name: "Débloquer" })).getByRole("button", { name: "Débloquer" }));
    expect(await screen.findByText("Compte débloqué.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /utilisateurs/u-2/debloquer")).toEqual({ reason: "Vérifié au téléphone" });
  });

  it("demande la suppression d'un compte avec un motif", async () => {
    const fetchMock = mockApi({
      ...BASE,
      "POST /utilisateurs/u-2/suppression/demander": () => ({ ...AWA, deletion_requested: true, deletion_reason: "Départ" }),
    });
    await openUsers();
    await userEvent.click(await screen.findByRole("button", { name: /Awa Ndiaye/ }));
    await userEvent.click(screen.getByRole("button", { name: "Demander la suppression" }));
    await userEvent.click(within(screen.getByRole("form", { name: "Demander la suppression" })).getByRole("button", { name: "Demander la suppression" }));
    expect(screen.getByText("Ce champ est obligatoire.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Motif"), "Départ");
    await userEvent.click(within(screen.getByRole("form", { name: "Demander la suppression" })).getByRole("button", { name: "Demander la suppression" }));
    expect(await screen.findByText(/Un super administrateur doit la valider/)).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /utilisateurs/u-2/suppression/demander")).toEqual({ reason: "Départ" });
  });

  it("signale les demandes en attente et permet au super administrateur de valider", async () => {
    const requested = { ...AWA, deletion_requested: true, deletion_reason: "Départ" };
    const fetchMock = mockApi({
      ...BASE,
      "GET /utilisateurs": () => [requested],
      "POST /utilisateurs/u-2/suppression/valider": () => ({ ...requested, deleted: true, full_name: "—", purge_from: "2027-12-20T00:00:00Z" }),
    });
    await openUsers();
    expect(await screen.findByText("1 demande de suppression attend votre validation.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Awa Ndiaye/ }));
    expect(screen.getByText("Suppression demandée. Motif : Départ")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Valider la suppression" }));
    expect(screen.getByText(/Action définitive/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Motif"), "Validé");
    await userEvent.click(within(screen.getByRole("form", { name: "Valider la suppression" })).getByRole("button", { name: "Valider la suppression" }));
    expect(await screen.findByText(/Compte supprimé : nom et numéro effacés/)).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /utilisateurs/u-2/suppression/valider")).toEqual({ reason: "Validé" });
  });

  it("coche un droit dans la grille et enregistre le rôle", async () => {
    const fetchMock = mockApi({ ...BASE, "PATCH /roles/r-gerant": () => ROLES[1] });
    await openUsers();
    await userEvent.click(screen.getByRole("tab", { name: "Rôles et droits" }));
    expect(await screen.findByRole("heading", { name: "Gérant de branche" })).toBeInTheDocument();
    expect(screen.getByText("Moussa Fall")).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Enregistrer le rôle" });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: "Organisation : Créer" }));
    await userEvent.click(save);
    expect(await screen.findByText(/Rôle enregistré/)).toBeInTheDocument();
    const body = bodyOf(fetchMock, "PATCH /roles/r-gerant") as { permissions: unknown[]; include_children: boolean };
    expect(body.permissions).toContainEqual({ module: "organisation", action: "creer" });
    expect(body.include_children).toBe(true);
  });

  it("n'autorise que Lire et Exporter pour un rôle en lecture seule", async () => {
    mockApi(BASE);
    await openUsers();
    await userEvent.click(screen.getByRole("tab", { name: "Rôles et droits" }));
    await userEvent.click(await screen.findByRole("button", { name: "Auditeur" }));
    expect(screen.getByRole("checkbox", { name: "Caisses et mouvements : Créer" })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "Caisses et mouvements : Lire" })).toBeEnabled();
  });

  it("montre la grille en consultation seule à un non-administrateur", async () => {
    mockApi(BASE, { ...ADMIN, role: { code: "responsable_bm", name: "Responsable", is_admin: false, pin_allowed: false } });
    await openUsers();
    await userEvent.click(screen.getByRole("tab", { name: "Rôles et droits" }));
    expect(await screen.findByText(/seul le super administrateur modifie les rôles/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Organisation : Lire" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Enregistrer le rôle" })).not.toBeInTheDocument();
  });
});
