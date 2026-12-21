import { useId, useMemo, useState, type ReactNode } from "react";
import type { Entity } from "../features/organisation/types";
import { useT } from "../i18n";
import { Icon } from "./Icon";
import "./EntityPicker.css";

type Props = {
  label: string;
  entities: Entity[];
  /** Code choisi ; "" = toute l'organisation. */
  value: string;
  onChange: (code: string) => void;
  /** Proposer « Toute l'organisation » (personnes rattachées à tout le réseau). */
  allowAll: boolean;
  /** Attributs du champ (nom, état invalide…) et message d'erreur à afficher dessous. */
  fieldProps?: Record<string, unknown>;
  errorNode?: ReactNode;
};

/**
 * Choix d'une entité quand il y a beaucoup de branches : on tape un bout de nom ou de code,
 * la liste se réduit, puis on choisit. La liste reste une liste native (claire au téléphone).
 */
export function EntityPicker({ label, entities, value, onChange, allowAll, fieldProps, errorNode }: Props) {
  const t = useT();
  const id = useId();
  const [query, setQuery] = useState("");

  const options = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return entities.filter(
      (e) =>
        e.code === value ||
        (e.is_active && (needle === "" || e.name.toLowerCase().includes(needle) || e.code.toLowerCase().includes(needle))),
    );
  }, [entities, query, value]);

  const typed = query.trim().toLowerCase();
  const matches = entities.filter(
    (e) => e.is_active && (e.name.toLowerCase().includes(typed) || e.code.toLowerCase().includes(typed)),
  ).length;

  function filter(text: string) {
    setQuery(text);
    const needle = text.trim().toLowerCase();
    const hits = entities.filter(
      (e) => e.is_active && needle !== "" && (e.name.toLowerCase().includes(needle) || e.code.toLowerCase().includes(needle)),
    );
    // Un seul résultat : il est choisi tout de suite.
    if (hits.length === 1 && hits[0]) {
      onChange(hits[0].code);
    }
  }

  return (
    <fieldset className="picker">
      <legend>{label}</legend>
      <label className="sr-only" htmlFor={`${id}-q`}>
        {t.users.entitySearch}
      </label>
      <span className="ui-input-group">
        <span className="ui-input-icon ui-input-icon--lead">
          <Icon name="search" size={20} />
        </span>
        <input
          id={`${id}-q`}
          type="search"
          autoComplete="off"
          placeholder={t.users.entitySearch}
          value={query}
          onChange={(e) => filter(e.target.value)}
        />
      </span>
      <label className="sr-only" htmlFor={id}>
        {label}
      </label>
      <select
        id={id}
        className="ui-input"
        required={!allowAll}
        {...fieldProps}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {allowAll && <option value="">{t.users.wholeOrganisation}</option>}
        {!allowAll && value === "" && (
          <option value="" disabled>
            {t.users.entityChoose}
          </option>
        )}
        {options.map((entity) => (
          <option key={entity.code} value={entity.code}>
            {query ? "" : "\u2003".repeat(entity.depth)}
            {entity.name} · {entity.code}
          </option>
        ))}
      </select>
      {errorNode}
      {query !== "" && (
        <p className="ui-hint" aria-live="polite">
          {matches === 0 ? t.users.entityNone : t.users.entityCount(matches)}
        </p>
      )}
    </fieldset>
  );
}
