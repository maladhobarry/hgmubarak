/** Formes des réponses de l'API du lot 1 (caisses, clients, particuliers, paramètres). */
import type { EntityType } from "../organisation/types";

export type Direction = "in" | "out";
export type ModeKind = "cash" | "mobile" | "bank" | "cheque" | "other";
export type MovementKind =
  | "entry"
  | "exit"
  | "transfer_out"
  | "transfer_in"
  | "mode_out"
  | "mode_in"
  | "credit"
  | "person"
  | "cancel";
export type MovementType = "entry" | "exit" | "internal" | "credit" | "person" | "cancel";

export type ModeRef = { code: string; name: string; kind: ModeKind };
export type ModeBalance = ModeRef & { balance: number };
export type CategoryRef = { id: string; direction: Direction; name: string };
export type CurrencyChoice = { code: string; name: string; symbol: string; decimals: number; rate: string | null; stale: boolean };
export type Relation = "parent" | "child" | "sibling";
export type Destination = { code: string; name: string; type: EntityType; relation: Relation };

export type BoxReference = {
  code: string;
  name: string;
  is_active: boolean;
  reference_currency: string;
  total: number;
  modes: ModeBalance[];
  categories: CategoryRef[];
  currencies: CurrencyChoice[];
  destinations: Destination[];
};

export type Movement = {
  id: string;
  entity_code: string;
  entity_name: string;
  mode: ModeRef;
  direction: Direction;
  kind: MovementKind;
  amount: number;
  category: string | null;
  note: string | null;
  party: string | null;
  currency_code: string | null;
  foreign_amount: number | null;
  rate: string | null;
  transfer_id: string | null;
  client_id: string | null;
  person_id: string | null;
  cancels_id: string | null;
  cancelled: boolean;
  created_by: string;
  created_at: string;
};

export type MovementResult = { movement: Movement; mode_balance: number; total: number };
export type MovementPage = { items: Movement[]; count: number; total_in: number; total_out: number };

export type EntityBalance = {
  code: string;
  name: string;
  type: EntityType;
  is_active: boolean;
  by_mode: Record<string, number>;
  total: number;
  transit_out: number;
  transit_in: number;
};

export type Balances = {
  reference_currency: string;
  modes: ModeRef[];
  entities: EntityBalance[];
  totals: { by_mode: Record<string, number>; boxes: number; transit: number; consolidated: number };
  pending: number;
};

export type TransferStatus = "sent" | "received" | "cancelled";
export type Transfer = {
  id: string;
  from_code: string;
  from_name: string;
  to_code: string;
  to_name: string;
  from_mode: ModeRef;
  to_mode: ModeRef;
  amount: number;
  status: TransferStatus;
  note: string | null;
  sent_by: string;
  sent_at: string;
  closed_by: string | null;
  closed_at: string | null;
  cancel_reason: string | null;
  can_receive: boolean;
  can_cancel: boolean;
};

// ---------- clients ----------

export type StatusCode = "zero" | "ok" | "soon" | "late" | "over";
export type ClientStatus = { code: StatusCode; late_days: number; due_in: number | null; oldest_days: number | null; over_limit: boolean };
export type BranchBalance = { code: string; name: string; amount: number };
export type CreditKind = "give" | "receive" | "cancel";

export type Client = {
  id: string;
  name: string;
  phone: string;
  entity_code: string;
  entity_name: string;
  address: string | null;
  note: string | null;
  is_active: boolean;
  credit_limit: number | null;
  limit: number | null;
  balance: number;
  status: ClientStatus;
  branches: BranchBalance[];
  last_op_at: string | null;
  last_op_kind: CreditKind | null;
  last_op_amount: number | null;
};

export type CreditOp = {
  id: string;
  kind: CreditKind;
  amount: number;
  due_date: string | null;
  note: string | null;
  entity_code: string;
  entity_name: string;
  mode: string | null;
  created_by: string;
  created_at: string;
  cancelled: boolean;
  cancels_id: string | null;
  balance_after: number | null;
};

export type OpenDebt = { op_id: string; entity_code: string; created_on: string; due_date: string | null; amount: number; remaining: number };
export type ClientDetail = Client & { operations: CreditOp[]; open_debts: OpenDebt[] };
export type AgingBucket = { start: number; end: number | null; amount: number };
export type ClientList = {
  items: Client[];
  summary: { total: number; with_balance: number; late_total: number; late_count: number; over_count: number; aging: AgingBucket[] };
};
export type Allocation = { op_id: string; created_on: string; applied: number; remaining_after: number };
export type CreditResult = {
  client: Client;
  operation: CreditOp | null;
  allocations: Allocation[];
  over_limit: boolean;
  balance_before: number;
  box_total: number | null;
};

// ---------- particuliers ----------

export type PersonKind = "lend" | "borrow" | "receive" | "repay" | "cancel";
export type Person = {
  id: string;
  name: string;
  phone: string | null;
  relation: string | null;
  note: string | null;
  entity_code: string;
  entity_name: string;
  is_active: boolean;
  balance: number;
  due_date: string | null;
  due_in: number | null;
};
export type PersonOp = {
  id: string;
  kind: PersonKind;
  amount: number;
  due_date: string | null;
  note: string | null;
  entity_code: string;
  mode: string | null;
  created_by: string;
  created_at: string;
  cancelled: boolean;
  cancels_id: string | null;
  balance_after: number | null;
};
export type PersonDetail = Person & { operations: PersonOp[] };
export type PersonResult = { person: Person; operation: PersonOp; box_total: number };

// ---------- paramètres ----------

export type RateSource = "online" | "manual" | "fixed";
export type RateProvider = "er-api" | "frankfurter" | "none";
export type Currency = {
  code: string;
  name: string;
  symbol: string;
  decimals: number;
  is_reference: boolean;
  fixed_rate: string | null;
  is_active: boolean;
  current: { rate: string | null; rate_date: string | null; source: RateSource | null; provider: string | null; at: string | null; stale: boolean };
};
export type PaymentMode = { id: string; code: string; name: string; kind: ModeKind; sort: number; is_active: boolean; off_entities: string[] };
export type Category = { id: string; direction: Direction; name: string; sort: number; is_active: boolean };
export type OrgSettings = {
  reference_currency: string;
  timezone: string;
  rate_provider: RateProvider;
  rate_hour: number;
  default_credit_limit: number | null;
  reminder_days: number;
  rate_tolerance_pct: string;
};
export type Parametres = { settings: OrgSettings; currencies: Currency[]; modes: PaymentMode[]; categories: Category[] };
