export type EntityType = "societe_mere" | "pays" | "boutique_mere" | "branche" | "sous_branche";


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
