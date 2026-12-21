/**
 * Pièces communes aux écrans du lot 1 : pavé de montant, choix en puces, onglets, statut,
 * liste des caisses du périmètre.
 */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Icon, type IconName } from "../../components/Icon";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { digitsOnly, groupDigits } from "../../lib/money";
import type { Entity } from "../organisation/types";
import type { Balances, ClientStatus, EntityBalance } from "./types";
import "./finance.css";

type Tone = "in" | "out" | "neutral";

type AmountPadProps = {
  label: string;
  value: string;
  onChange: (digits: string) => void;
  tone: Tone;
  fieldProps: Record<string, unknown>;
  error: ReactNode;
  hint?: ReactNode;
  suffix?: string;
};

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "000", "0"];

/**
 * Montant en très gros, avec un pavé large (ERG-03) : les milliers s'affichent pendant la
 * saisie. Le champ accepte aussi le clavier (ordinateur) ; seuls les chiffres sont gardés.
 */
export function AmountPad({ label, value, onChange, tone, fieldProps, error, hint, suffix = "FCFA" }: AmountPadProps) {
  const t = useT();
  return (
    <div className={`pad pad--${tone}`}>
      <label className="pad__display">
        <span className="pad__label">{label}</span>
        <span className="pad__line">
          <input
            className="pad__input"
            inputMode="numeric"
            autoComplete="off"
            aria-label={label}
            required
            {...fieldProps}
            value={groupDigits(value)}
            placeholder="0"
            onChange={(e) => onChange(digitsOnly(e.target.value))}
          />
          <span className="pad__unit">{suffix}</span>
        </span>
      </label>
      {error}
      {hint}
      <fieldset className="pad__keys">
        <legend className="sr-only">{t.finance.pad.amount}</legend>
        {KEYS.map((key) => (
          <button key={key} type="button" className="pad__key" onClick={() => onChange(digitsOnly(value + key))}>
            {key}
          </button>
        ))}
        <button
          type="button"
          className="pad__key pad__key--erase"
          aria-label={t.finance.pad.erase}
          onClick={() => onChange(value.slice(0, -1))}
        >
          <Icon name="erase" size={26} />
        </button>
      </fieldset>
    </div>
  );
}

type Choice<T extends string> = { value: T; label: string; icon?: IconName };

/** Choix unique en grosses puces (mode de paiement, catégorie, échéance…). */
export function Chips<T extends string>({
  legend,
  options,
  value,
  onChange,
  tone = "neutral",
}: {
  legend: string;
  options: Choice<T>[];
  value: T | "";
  onChange: (value: T) => void;
  tone?: Tone;
}) {
  return (
    <fieldset className="chips">
      <legend className="chips__legend">{legend}</legend>
      <div className="chips__row">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={option.value === value}
            className={`chip chip--${tone}`}
            onClick={() => onChange(option.value)}
          >
            {option.icon && <Icon name={option.icon} size={18} />}
            {option.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

/** Onglets : un seul panneau visible. */
export function Tabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
}: {
  label: string;
  tabs: { key: T; label: string }[];
  value: T;
  onChange: (key: T) => void;
}) {
  return (
    <div className="fin-tabs" role="tablist" aria-label={label}>
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          role="tab"
          aria-selected={tab.key === value}
          className={tab.key === value ? "fin-tab fin-tab--on" : "fin-tab"}
          onClick={() => onChange(tab.key)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

const STATUS_CLASS: Record<ClientStatus["code"], string> = {
  zero: "ui-badge ui-badge--off",
  ok: "ui-badge ui-badge--ok",
  soon: "ui-badge ui-badge--warn",
  late: "ui-badge ui-badge--warn",
  over: "ui-badge ui-badge--ko",
};

/** Statut d'un client : à jour, échéance proche, en retard, plafond dépassé, soldé (CRE-04). */
export function StatusBadge({ status }: { status: ClientStatus }) {
  const t = useT().finance.clients.statuses;
  const text =
    status.code === "soon"
      ? t.soon(status.due_in ?? 0)
      : status.code === "late"
        ? t.late(status.late_days)
        : status.code === "over"
          ? t.over
          : status.code === "ok"
            ? t.ok
            : t.zero;
  return <span className={STATUS_CLASS[status.code]}>{text}</span>;
}

/** Ligne « libellé … valeur » des écrans de confirmation. */
export function Line({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="fin-line">
      <span>{label}</span>
      <strong>{children}</strong>
    </div>
  );
}

/** Les caisses du périmètre de la personne (une par entité), et celle choisie par défaut. */
export function useBoxes(myCode: string | null) {
  const [balances, setBalances] = useState<Balances | null>(null);
  const [failed, setFailed] = useState(false);

  const reload = useCallback(async () => {
    try {
      setBalances(await api.get<Balances>("/caisses/soldes"));
      setFailed(false);
    } catch {
      setFailed(true);
      setBalances(null);
    }
  }, []);

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void reload();
  }, [reload]);

  const boxes = balances?.entities ?? [];
  const fallback = boxes.find((b) => b.code === myCode) ?? boxes.find((b) => b.is_active) ?? null;
  return { balances, boxes, fallback, failed, reload };
}

/** Les caisses sous la forme attendue par le choix d'entité (avec la profondeur). */
export function asEntities(boxes: EntityBalance[]): Entity[] {
  const top = Math.min(...boxes.map((b) => b.code.split("-").length));
  return boxes.map((b) => ({
    code: b.code,
    name: b.name,
    type: b.type,
    is_active: b.is_active,
    parent_code: b.code.includes("-") ? b.code.slice(0, b.code.lastIndexOf("-")) : null,
    depth: b.code.split("-").length - top,
    address: null,
    phone: null,
    manager_name: null,
    created_at: "",
  }));
}
