import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../../App";
import { ADMIN, PLATFORM, bodyOf, json, mockApi } from "../../test-utils";

const TENANT = { id: "t-1", code: "principale", name: "Organisation principale", is_active: true, created_at: "2026-12-20T17:00:00Z", users: 3 };

describe("Plateforme", () => {
  it("ne montre que les organisations clientes au compte plateforme", async () => {
    mockApi({ "GET /plateforme/organisations": () => [TENANT] }, PLATFORM);
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Organisation principale" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Menu" });
    expect(within(nav).queryByText("Organisation")).not.toBeInTheDocument();
    expect(within(nav).queryByText("Utilisateurs et droits")).not.toBeInTheDocument();
    expect(screen.getByText(/vous ne voyez ni leurs boutiques/)).toBeInTheDocument();
  });

  it("crée une organisation et montre le mot de passe de son premier administrateur", async () => {
    const created = { ...TENANT, id: "t-2", code: "quincaillerie", name: "Quincaillerie", users: 1, admin_phone: "+221770000093", temporary_password: "abcd-efgh-jkmn" };
    let list = [TENANT];
    const fetchMock = mockApi(
      {
        "GET /plateforme/organisations": () => list,
        "POST /plateforme/organisations": () => {
          list = [...list, created];
          return json(created, 201);
        },
      },
      PLATFORM,
    );
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Nouvelle organisation" }));
    await userEvent.type(screen.getByLabelText("Nom de l'organisation"), "Quincaillerie");
    await userEvent.type(screen.getByLabelText("Nom du premier administrateur"), "Ibou Ndiaye");
    await userEvent.type(screen.getByLabelText("Son numéro de téléphone"), "770000093");
    await userEvent.click(screen.getByRole("button", { name: "Créer l'organisation" }));
    expect(await screen.findByText("abcd-efgh-jkmn")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /plateforme/organisations")).toEqual({
      name: "Quincaillerie",
      admin_full_name: "Ibou Ndiaye",
      admin_phone: "770000093",
    });
  });

  it("affiche le nom de l'organisation dans le bandeau", async () => {
    mockApi({ "GET /entites": () => [] }, ADMIN);
    render(<App />);
    expect(await screen.findByText("Organisation principale")).toBeInTheDocument();
  });
});
