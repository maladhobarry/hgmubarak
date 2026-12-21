import { vi } from "vitest";
import type { Me } from "./features/auth/types";

export type Route = (url: string, init?: RequestInit) => unknown;

export const ADMIN: Me = {
  id: "u-1",
  phone: "+221770000001",
  full_name: "Admin Démo",
  first_name: "Admin",
  is_platform: false,
  tenant: { code: "principale", name: "Organisation principale" },
  role: { code: "admin", name: "Super administrateur", is_admin: true, pin_allowed: false },
  permissions: Object.fromEntries(
    ["organisation", "caisses", "credits", "fournisseurs", "pieces", "tableaux", "parametres", "audit", "utilisateurs"].map(
      (module) => [module, ["lire", "creer", "modifier", "supprimer", "valider", "exporter"]],
    ),
  ),
  entity: null,
  must_change_password: false,
  method: "mot_de_passe",
  idle_minutes: 15,
  mfa_step: null,
  mfa_enabled: true,
  mfa_required: true,
};

export const CASHIER: Me = {
  ...ADMIN,
  id: "u-2",
  phone: "+221770000002",
  full_name: "Awa Caissière",
  first_name: "Awa",
  role: { code: "caissier", name: "Caissier", is_admin: false, pin_allowed: true },
  mfa_enabled: false,
  mfa_required: false,
  permissions: { organisation: ["lire"], caisses: ["lire", "creer"] },
  entity: { code: "SM01-SN-BM01-B01", name: "Branche 1" },
};

export const PLATFORM: Me = {
  ...ADMIN,
  id: "u-0",
  phone: "+221770000000",
  full_name: "Plateforme Démo",
  first_name: "Plateforme",
  is_platform: true,
  tenant: null,
  role: null,
  permissions: {},
};

export const json = (body: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status });

/**
 * Remplace fetch par des routes simulées « MÉTHODE /chemin ». Par défaut, l'utilisateur est
 * connecté en administrateur et l'appareil n'a pas de code PIN.
 */
export function mockApi(routes: Record<string, Route>, me: Me | null = ADMIN) {
  const all: Record<string, Route> = {
    "GET /auth/moi": () => (me ? me : json({ detail: "Vous n'êtes pas connecté." }, 401)),
    "GET /auth/appareil": () => ({ pin_available: false, first_name: null }),
    "POST /auth/deconnexion": () => json(null, 204),
    ...routes,
  };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace(/^https?:\/\/[^/]+/, "");
    const key = `${init?.method ?? "GET"} ${url}`;
    const route = all[key];
    if (!route) {
      return json({ detail: `Route non simulée : ${key}` }, 500);
    }
    const result = route(url, init);
    return result instanceof Response ? result : json(result);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const bodyOf = (fetchMock: ReturnType<typeof mockApi>, key: string): unknown => {
  const [method, path] = key.split(" ");
  const call = fetchMock.mock.calls.find(
    ([input, init]) => (init?.method ?? "GET") === method && String(input).endsWith(path ?? ""),
  );
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
};
