import type { Entity } from "./types";

/** Trait dessiné dans une colonne de l'arbre, à gauche d'une entité. */
export type Guide = "pipe" | "tee" | "elbow" | "blank";

const parentOf = (code: string) => (code.includes("-") ? code.slice(0, code.lastIndexOf("-")) : null);

/**
 * Traits de liaison de l'arbre (│ ├ └), calculés depuis les codes : une colonne par niveau.
 * La liste doit être triée comme l'arbre (le serveur la renvoie triée par chemin).
 */
export function treeGuides(entities: Entity[]): Map<string, Guide[]> {
  const lastChild = new Map<string | null, string>();
  for (const entity of entities) {
    lastChild.set(parentOf(entity.code), entity.code);
  }
  const isLast = (code: string) => lastChild.get(parentOf(code)) === code;

  // Une personne rattachée à une branche ne voit que sa partie de l'arbre : les traits partent
  // du niveau le plus haut qu'elle voit, pas de la société mère.
  const base = Math.min(...entities.map((e) => e.code.split("-").length));
  const guides = new Map<string, Guide[]>();
  for (const entity of entities) {
    const segments = entity.code.split("-");
    const columns: Guide[] = [];
    for (let level = base; level < segments.length; level += 1) {
      const ancestor = segments.slice(0, level + 1).join("-");
      if (level === segments.length - 1) {
        columns.push(isLast(ancestor) ? "elbow" : "tee");
      } else {
        columns.push(isLast(ancestor) ? "blank" : "pipe");
      }
    }
    guides.set(entity.code, columns);
  }
  return guides;
}
