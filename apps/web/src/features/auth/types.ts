export type ModuleCode =
  | "organisation"
  | "caisses"
  | "credits"
  | "fournisseurs"
  | "pieces"
  | "tableaux"
  | "parametres"
  | "audit"
  | "utilisateurs";

export type ActionCode = "lire" | "creer" | "modifier" | "supprimer" | "valider" | "exporter";

export type Permissions = Partial<Record<ModuleCode, ActionCode[]>>;

export type RoleSummary = { code: string; name: string; is_admin: boolean; pin_allowed: boolean };

export type LoginMethod = "mot_de_passe" | "pin";

export type Me = {
  id: string;
  phone: string;
  full_name: string;
  first_name: string;
  /** Compte plateforme : crée les organisations clientes, ne voit pas leurs données. */
  is_platform: boolean;
  tenant: { code: string; name: string } | null;
  role: RoleSummary | null;
  permissions: Permissions;
  entity: { code: string; name: string } | null;
  must_change_password: boolean;
  method: LoginMethod;
  idle_minutes: number;
  /** "verify" : code de double authentification attendu ; "enroll" : à activer d'abord. */
  mfa_step: "verify" | "enroll" | null;
  mfa_enabled: boolean;
  mfa_required: boolean;
};

export type DeviceStatus = {
  pin_available: boolean;
  first_name: string | null;
};

export type LoginEvent = {
  occurred_at: string;
  method: LoginMethod;
  success: boolean;
  reason: string | null;
  ip_address: string | null;
  user_agent: string | null;
};
