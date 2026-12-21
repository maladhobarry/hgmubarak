/**
 * Client HTTP de l'API.
 * - La session voyage dans un cookie HttpOnly (`credentials: "include"`) : le code JavaScript
 *   n'y a jamais accès.
 * - Chaque écriture porte l'en-tête X-HGM-Client (protection CSRF, ADR 0007).
 * - Les messages du serveur sont déjà en français simple : on les affiche tels quels.
 */
import type { Messages } from "../i18n";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8010";

type ErrorKind = "detail" | "unreachable" | "invalid" | "server" | "failed";

/** Erreur de saisie rattachée à un champ : message du serveur, ou règle à traduire ici. */
export type FieldProblem = { message?: string; type?: string; limit?: number };

export class ApiError extends Error {
  readonly status: number;
  readonly kind: ErrorKind;
  /** Problèmes par nom de champ (« phone », « new_password »…), à afficher sous le champ. */
  readonly fields: Record<string, FieldProblem>;

  constructor(status: number, kind: ErrorKind, message = "", fields: Record<string, FieldProblem> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.kind = kind;
    this.fields = fields;
  }
}

/** Texte à montrer pour une erreur, dans la langue de l'interface. */
export function errorMessage(t: Messages, error: unknown): string {
  if (!(error instanceof ApiError)) {
    return t.common.unexpectedError;
  }
  switch (error.kind) {
    case "detail":
      return error.message;
    case "unreachable":
      return t.api.unreachable;
    case "invalid":
      return t.api.invalidFields;
    case "server":
      return t.api.serverError;
    default:
      return t.api.failed;
  }
}

type Json = Record<string, unknown>;

let language = "fr";

/** Langue envoyée au serveur (Accept-Language) : ses messages d'erreur la suivent. */
export function setApiLanguage(value: string) {
  language = value;
}

let onSessionLost: (() => void) | null = null;

// Un 401 sur ces routes est une réponse normale (mauvais mot de passe, pas encore connecté).
const LOGIN_ROUTES = new Set(["/auth/connexion", "/auth/pin", "/auth/moi"]);

/** Appelé quand le serveur répond 401 hors connexion : la session a expiré ou a été fermée. */
export function setSessionLostHandler(handler: (() => void) | null) {
  onSessionLost = handler;
}

type PydanticIssue = { loc?: unknown[]; type?: string; ctx?: { min_length?: number; max_length?: number } };

function errorFrom(status: number, body: unknown): ApiError {
  const payload = body as { detail?: unknown; field?: unknown } | null;
  const detail = payload?.detail;
  if (typeof detail === "string") {
    const field = typeof payload?.field === "string" ? payload.field : null;
    return field
      ? new ApiError(status, "detail", detail, { [field]: { message: detail } })
      : new ApiError(status, "detail", detail);
  }
  if (Array.isArray(detail)) {
    // Erreurs de validation : chaque problème est rattaché au champ nommé en dernier dans `loc`.
    const fields: Record<string, FieldProblem> = {};
    for (const issue of detail as PydanticIssue[]) {
      const name = issue.loc?.at(-1);
      if (typeof name === "string" && !fields[name]) {
        fields[name] = { type: issue.type, limit: issue.ctx?.min_length ?? issue.ctx?.max_length };
      }
    }
    return new ApiError(status, "invalid", "", fields);
  }
  return new ApiError(status, status >= 500 ? "server" : "failed");
}

async function request<T>(method: string, path: string, body?: Json): Promise<T> {
  const headers: Record<string, string> = { "Accept-Language": language };
  if (body) {
    headers["Content-Type"] = "application/json";
  }
  if (method !== "GET") {
    headers["X-HGM-Client"] = "web";
  }
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      credentials: "include",
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "unreachable");
  }
  const data: unknown = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !LOGIN_ROUTES.has(path)) {
      onSessionLost?.();
    }
    throw errorFrom(response.status, data);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body: Json = {}) => request<T>("POST", path, body),
  patch: <T>(path: string, body: Json) => request<T>("PATCH", path, body),
  put: <T>(path: string, body: Json) => request<T>("PUT", path, body),
};
