import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../../App";
import { ADMIN, bodyOf, json, mockApi } from "../../test-utils";

const ORG = { "GET /entites": () => [] };

afterEach(() => {
  window.localStorage.clear();
});

describe("Double authentification", () => {
  it("demande le code après le mot de passe", async () => {
    const fetchMock = mockApi({ ...ORG, "POST /auth/2fa": () => ADMIN }, { ...ADMIN, mfa_step: "verify" });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Code de vérification" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Code à 6 chiffres"), "12a3456");
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    expect(await screen.findByText("Bonjour Admin")).toBeInTheDocument();
    expect(bodyOf(fetchMock, "POST /auth/2fa")).toEqual({ code: "123456" });
  });

  it("refuse un code incomplet sous le champ", async () => {
    mockApi({}, { ...ADMIN, mfa_step: "verify" });
    render(<App />);
    await userEvent.type(await screen.findByLabelText("Code à 6 chiffres"), "123");
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    expect(screen.getByText("Le code a 6 chiffres.")).toBeInTheDocument();
  });

  it("accepte un code de secours", async () => {
    const fetchMock = mockApi({ ...ORG, "POST /auth/2fa": () => ADMIN }, { ...ADMIN, mfa_step: "verify" });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: /utiliser un code de secours/ }));
    await userEvent.type(screen.getByLabelText("Code de secours"), "abcd-efgh");
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    await screen.findByText("Bonjour Admin");
    expect(bodyOf(fetchMock, "POST /auth/2fa")).toEqual({ code: "abcd-efgh" });
  });

  it("fait activer la double authentification puis montre les codes de secours une fois", async () => {
    mockApi(
      {
        ...ORG,
        "GET /auth/2fa/inscription": () => ({ secret: "ABCDEFGHIJKLMNOP", uri: "otpauth://totp/x", qr: "data:image/svg+xml;base64,AA==" }),
        "POST /auth/2fa/inscription": () => ({ recovery_codes: ["aaaa-bbbb", "cccc-dddd"], me: ADMIN }),
      },
      { ...ADMIN, mfa_step: "enroll", mfa_enabled: false },
    );
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Protégez votre compte" })).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /Code QR/ })).toBeInTheDocument();
    expect(screen.getByText("ABCD EFGH IJKL MNOP")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Code à 6 chiffres"), "654321");
    await userEvent.click(screen.getByRole("button", { name: "Activer" }));
    expect(await screen.findByText("aaaa-bbbb")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "J'ai noté mes codes" }));
    expect(await screen.findByText("Bonjour Admin")).toBeInTheDocument();
  });
});

describe("Langue", () => {
  it("passe l'application en anglais et le dit au serveur", async () => {
    const fetchMock = mockApi({ "POST /auth/connexion": () => json({ detail: "Wrong number or password." }, 401) }, null);
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem("hgm.lang")).toBe("en");
    await userEvent.type(screen.getByLabelText("Phone number"), "770000001");
    await userEvent.type(screen.getByLabelText("Password"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong number or password.");
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/auth/connexion"));
    expect(call?.[1]?.headers).toMatchObject({ "Accept-Language": "en" });
  });
});
