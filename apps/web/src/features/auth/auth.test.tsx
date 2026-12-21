import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../App";
import { ADMIN, CASHIER, bodyOf, json, mockApi } from "../../test-utils";

const ORG = {
  "GET /entites": () => [],
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Connexion", () => {
  it("connecte avec le numéro et le mot de passe puis ouvre l'application", async () => {
    const fetchMock = mockApi({ ...ORG, "POST /auth/connexion": () => ADMIN }, null);
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Numéro de téléphone"), "77 000 00 01");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "demo-hgm-2026");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByText("Bonjour Admin")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /auth/connexion")).toEqual({ phone: "77 000 00 01", password: "demo-hgm-2026" });
    const login = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/auth/connexion"));
    expect(login?.[1]).toMatchObject({ credentials: "include", headers: { "X-HGM-Client": "web" } });
  });

  it("affiche le refus du serveur et vide le mot de passe", async () => {
    mockApi({ "POST /auth/connexion": () => json({ detail: "Numéro ou mot de passe incorrect." }, 401) }, null);
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Numéro de téléphone"), "770000001");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "faux");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Numéro ou mot de passe incorrect.");
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  });

  it("montre et masque le mot de passe", async () => {
    mockApi({}, null);
    render(<App />);
    const field = await screen.findByLabelText("Mot de passe");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
    expect(field).toHaveAttribute("type", "text");
  });

  it("explique quoi faire en cas de mot de passe oublié", async () => {
    mockApi({}, null);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Mot de passe oublié ?" }));
    expect(screen.getByText(/mot de passe provisoire/)).toBeInTheDocument();
  });

  it("propose le code PIN sur un appareil autorisé et l'envoie au 4e chiffre", async () => {
    const fetchMock = mockApi(
      {
        ...ORG,
        "GET /auth/appareil": () => ({ pin_available: true, first_name: "Awa" }),
        "POST /auth/pin": () => CASHIER,
      },
      null,
    );
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Bonjour Awa" })).toBeInTheDocument();
    for (const digit of ["4", "7", "1", "9"]) {
      await userEvent.click(screen.getByRole("button", { name: digit }));
    }
    expect(await screen.findByText("Bonjour Awa", { selector: "p" })).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /auth/pin")).toEqual({ pin: "4719" });
  });

  it("après un PIN bloqué, renvoie vers le mot de passe", async () => {
    mockApi(
      {
        "GET /auth/appareil": () => ({ pin_available: true, first_name: "Awa" }),
        "POST /auth/pin": () => json({ detail: "Code PIN bloqué après 5 erreurs. Connectez-vous avec votre mot de passe." }, 423),
      },
      null,
    );
    render(<App />);
    await screen.findByRole("heading", { name: "Bonjour Awa" });
    await userEvent.keyboard("8024");
    expect(await screen.findByRole("alert")).toHaveTextContent("Code PIN bloqué");
    expect(screen.queryByRole("group", { name: "Code PIN" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Utiliser mon mot de passe" }));
    expect(screen.getByLabelText("Mot de passe")).toBeInTheDocument();
  });

  it("impose de remplacer le mot de passe provisoire", async () => {
    const fetchMock = mockApi({
      ...ORG,
      "POST /auth/mot-de-passe": () => ADMIN,
    }, { ...ADMIN, must_change_password: true });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Choisissez votre mot de passe" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Mot de passe provisoire"), "abcd-efgh-jkmn");
    await userEvent.type(screen.getByLabelText("Nouveau mot de passe"), "ma boutique de Thies");
    await userEvent.type(screen.getByLabelText("Retapez le nouveau mot de passe"), "ma boutique de Thies");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));
    expect(await screen.findByText("Bonjour Admin")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /auth/mot-de-passe")).toEqual({
      current_password: "abcd-efgh-jkmn",
      new_password: "ma boutique de Thies",
    });
  });

  it("refuse deux nouveaux mots de passe différents sans appeler le serveur", async () => {
    const fetchMock = mockApi({}, { ...ADMIN, must_change_password: true });
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Mot de passe provisoire"), "abcd-efgh-jkmn");
    await userEvent.type(screen.getByLabelText("Nouveau mot de passe"), "ma boutique de Thies");
    await userEvent.type(screen.getByLabelText("Retapez le nouveau mot de passe"), "autre chose ici");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));
    // Le message s'affiche sous le champ concerné, qui est marqué invalide.
    expect(screen.getByText("Les deux nouveaux mots de passe ne sont pas identiques.")).toBeInTheDocument();
    expect(screen.getByLabelText("Retapez le nouveau mot de passe")).toHaveAttribute("aria-invalid", "true");
    expect(bodyOf(fetchMock, "POST /auth/mot-de-passe")).toBeUndefined();
  });

  it("revient à la connexion quand la session a expiré côté serveur", async () => {
    mockApi({ "GET /caisses/soldes": () => json({ detail: "Votre session a expiré. Reconnectez-vous." }, 401) });
    render(<App />);
    expect(await screen.findByText("Votre session a expiré. Reconnectez-vous.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Se connecter" })).toBeInTheDocument();
  });

  it("se déconnecte seul après la durée d'inactivité", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout"] });
    const fetchMock = mockApi(ORG, { ...ADMIN, idle_minutes: 1 });
    render(<App />);
    expect(await screen.findByText("Bonjour Admin")).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(61_000);
    });
    expect(await screen.findByText("Votre session a expiré. Reconnectez-vous.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/auth/deconnexion"))).toBe(true);
  });

  it("se déconnecte avec le bouton", async () => {
    mockApi(ORG);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Se déconnecter" }));
    expect(await screen.findByText("Vous êtes déconnecté.")).toBeInTheDocument();
  });
});

describe("Mon compte", () => {
  it("permet à une caissière d'activer son code PIN", async () => {
    const fetchMock = mockApi(
      {
        ...ORG,
        "GET /auth/historique": () => [
          { occurred_at: "2026-12-20T17:03:00Z", method: "mot_de_passe", success: true, reason: null, ip_address: null, user_agent: null },
        ],
        "POST /auth/appareil/pin": () => json(null, 204),
      },
      CASHIER,
    );
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Mon compte" }));
    expect(await screen.findByText("Réussie")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Nouveau code PIN"), "47a19");
    await userEvent.type(screen.getByLabelText("Retapez le code PIN"), "4719");
    await userEvent.click(screen.getByRole("button", { name: "Activer le code PIN" }));
    expect(await screen.findByText(/Code PIN enregistré/)).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /auth/appareil/pin")).toEqual({ pin: "4719", device_name: "Appareil de caisse" });
  });

  it("ne propose pas le PIN à un administrateur", async () => {
    mockApi({ ...ORG, "GET /auth/historique": () => [] });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Mon compte" }));
    expect(await screen.findByText("Aucune connexion enregistrée.")).toBeInTheDocument();
    expect(screen.queryByText("Code PIN sur cet appareil")).not.toBeInTheDocument();
    expect(screen.getByText("Toute l'organisation")).toBeInTheDocument();
  });
});

describe("Erreurs sous les champs", () => {
  it("signale les champs obligatoires sous chacun, sans appeler le serveur", async () => {
    const fetchMock = mockApi({}, null);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Se connecter" }));
    const phone = screen.getByLabelText("Numéro de téléphone");
    expect(phone).toHaveAttribute("aria-invalid", "true");
    expect(phone).toHaveFocus();
    expect(screen.getAllByText("Ce champ est obligatoire.")).toHaveLength(2);
    expect(bodyOf(fetchMock, "POST /auth/connexion")).toBeUndefined();
    await userEvent.type(phone, "7");
    expect(screen.getAllByText("Ce champ est obligatoire.")).toHaveLength(1);
  });

  it("place sous le bon champ l'erreur renvoyée par le serveur", async () => {
    mockApi({ "POST /auth/connexion": () => json({ detail: "Ce numéro de téléphone n'est pas valide.", field: "phone" }, 422) }, null);
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Numéro de téléphone"), "abc");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByText("Ce numéro de téléphone n'est pas valide.")).toBeInTheDocument();
    expect(screen.getByLabelText("Numéro de téléphone")).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
