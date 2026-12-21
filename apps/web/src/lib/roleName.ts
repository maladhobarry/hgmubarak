import type { Messages } from "../i18n";

/** Noms d'origine des rôles fournis (en base, en français). */
const DEFAULT_NAMES: Record<string, string> = {
  admin: "Super administrateur",
  responsable_bm: "Responsable boutique mère",
  gerant: "Gérant de branche",
  caissier: "Caissier",
  auditeur: "Auditeur",
};

/**
 * Nom d'un rôle dans la langue de l'interface. Un rôle fourni gardant son nom d'origine est
 * traduit ; un nom choisi par l'organisation (« Chef de branche ») s'affiche tel quel.
 */
export function roleName(t: Messages, role: { code: string; name: string }): string {
  if (DEFAULT_NAMES[role.code] === role.name && role.code in t.roleNames) {
    return t.roleNames[role.code as keyof Messages["roleNames"]];
  }
  return role.name;
}
