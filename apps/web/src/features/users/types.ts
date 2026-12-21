import type { ActionCode, ModuleCode, Permissions } from "../auth/types";

export type UserRow = {
  id: string;
  phone: string;
  full_name: string;
  role: { code: string; name: string };
  entity_code: string | null;
  entity_name: string | null;
  is_active: boolean;
  locked: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  mfa_enabled: boolean;
  deletion_requested: boolean;
  deletion_reason: string | null;
  deleted: boolean;
  purge_from: string | null;
  purged: boolean;
};

export type UserWithPassword = UserRow & { temporary_password: string };

export type Device = {
  id: string;
  name: string;
  pin_enabled: boolean;
  pin_locked: boolean;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
};

export type RoleRow = {
  id: string;
  code: string;
  name: string;
  is_system: boolean;
  is_admin: boolean;
  read_only: boolean;
  pin_allowed: boolean;
  include_children: boolean;
  permissions: Permissions;
  holders: { id: string; full_name: string; entity_code: string | null }[];
};

export type Catalogue = {
  modules: ModuleCode[];
  actions: ActionCode[];
  read_only_actions: ActionCode[];
};
