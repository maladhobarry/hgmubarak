export type Role = "admin" | "gerant" | "caissier" | "auditeur";

export type LoginMethod = "mot_de_passe" | "pin";

export type Me = {
  id: string;
  phone: string;
  full_name: string;
  first_name: string;
  role: Role;
  entity: { code: string; name: string } | null;
  must_change_password: boolean;
  method: LoginMethod;
  idle_minutes: number;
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
