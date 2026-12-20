/**
 * Client HTTP de l'API. Les messages d'erreur du serveur sont déjà en français simple :
 * on les affiche tels quels ; sinon un message générique compréhensible.
 */

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8010";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type Json = Record<string, unknown>;

function messageFrom(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return "Certains champs sont incomplets ou incorrects. Vérifiez-les puis réessayez.";
  }
  if (status >= 500) {
    return "Le serveur a rencontré un problème. Réessayez dans un instant.";
  }
  return "La demande n'a pas abouti. Réessayez.";
}

async function request<T>(method: string, path: string, body?: Json): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Impossible de joindre le serveur. Vérifiez la connexion.");
  }
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, messageFrom(response.status, data));
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body: Json) => request<T>("POST", path, body),
  patch: <T>(path: string, body: Json) => request<T>("PATCH", path, body),
};
