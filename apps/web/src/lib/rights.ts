import type { ActionCode, Me, ModuleCode } from "../features/auth/types";

/**
 * Le droit est-il coché pour cette personne ? Sert à masquer ce qui n'est pas permis ;
 * le serveur vérifie de toute façon chaque demande (ADR 0008).
 */
export function can(me: Me, module: ModuleCode, action: ActionCode): boolean {
  return me.permissions[module]?.includes(action) ?? false;
}
