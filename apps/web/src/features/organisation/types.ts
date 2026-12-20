export type EntityType = "societe_mere" | "pays" | "boutique_mere" | "branche" | "sous_branche";

export const TYPE_LABEL: Record<EntityType, string> = {
  societe_mere: "Société mère",
  pays: "Pays",
  boutique_mere: "Boutique mère",
  branche: "Branche",
  sous_branche: "Sous-branche",
};

/** Libellé du bouton d'ajout : « Ajouter une branche », « Ajouter un pays »… */
export const ADD_LABEL: Record<EntityType, string> = {
  societe_mere: "Créer la société mère",
  pays: "Ajouter un pays",
  boutique_mere: "Ajouter une boutique mère",
  branche: "Ajouter une branche",
  sous_branche: "Ajouter une sous-branche",
};

export type EntityRef = {
  code: string;
  name: string;
  type: EntityType;
};

export type Entity = EntityRef & {
  parent_code: string | null;
  depth: number;
  is_active: boolean;
  address: string | null;
  phone: string | null;
  manager_name: string | null;
  created_at: string;
};

export type EntityDetail = Entity & {
  lineage: EntityRef[];
  children: Entity[];
  next_child_type: EntityType;
  next_child_code: string | null;
};
