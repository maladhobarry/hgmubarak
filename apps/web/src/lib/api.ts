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

export class ApiError extends Error {
  readonly status: number;
  readonly kind: ErrorKind;

  constructor(status: number, kind: ErrorKind, message = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.kind = kind;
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

let onSessionLost: (() => void) | null = null;

// Un 401 sur ces routes est une réponse normale (mauvais mot de passe, pas encore connecté).
const LOGIN_ROUTES = new Set(["/auth/connexion", "/auth/pin", "/auth/moi"]);

/** Appelé quand le serveur répond 401 hors connexion : la session a expiré ou a été fermée. */
export function setSessionLostHandler(handler: (() => void) | null) {
  onSessionLost = handler;
}

function errorFrom(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") {
    return new ApiError(status, "detail", detail);
  }
  if (Array.isArray(detail)) {
    return new ApiError(status, "invalid");
  }
  return new ApiError(status, status >= 500 ? "server" : "failed");
}

async function request<T>(method: string, path: string, body?: Json): Promise<T> {
  const headers: Record<string, string> = {};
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
};
