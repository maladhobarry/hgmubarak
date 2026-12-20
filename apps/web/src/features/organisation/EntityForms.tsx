import { useState, type FormEvent } from "react";
import { useT } from "../../i18n";
import type { Entity, EntityType } from "./types";

export type CreateValues = {
  name: string;
  country_code?: string;
  manager_name?: string;
  phone?: string;
};

export type UpdateValues = {
  name: string;
  manager_name: string;
  phone: string;
  address: string;
};

type FormProps<T> = {
  busy: boolean;
  onSubmit: (values: T) => void;
  onCancel: () => void;
};

const optional = (value: string) => (value.trim() === "" ? undefined : value.trim());

export function AddEntityForm({
  childType,
  nextCode,
  busy,
  onSubmit,
  onCancel,
}: FormProps<CreateValues> & { childType: EntityType; nextCode: string | null }) {
  const t = useT();
  const [name, setName] = useState("");
  const [country, setCountry] = useState("");
  const [manager, setManager] = useState("");
  const [phone, setPhone] = useState("");
  const isCountry = childType === "pays";

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({
      name: name.trim(),
      country_code: isCountry ? country.trim().toUpperCase() : undefined,
      manager_name: optional(manager),
      phone: optional(phone),
    });
  }

  return (
    <form className="ui-form ui-enter" onSubmit={submit} aria-label={t.org.add[childType]}>
      <h3>{t.org.add[childType]}</h3>
      {nextCode && (
        <p className="ui-hint">
          {t.org.form.autoCode}
          <span className="montant org-code">{nextCode}</span>
        </p>
      )}
      <label className="ui-field">
        {t.org.form.name}
        <input className="ui-input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      {isCountry && (
        <label className="ui-field">
          {t.org.form.countryCode}
          <input
            required
            className="ui-input montant"
            maxLength={2}
            pattern="[A-Za-z]{2}"
            placeholder="SN"
            value={country}
            onChange={(e) => setCountry(e.target.value)}
          />
        </label>
      )}
      {!isCountry && (
        <>
          <label className="ui-field">
            <span>
              {t.org.form.manager} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input" maxLength={120} value={manager} onChange={(e) => setManager(e.target.value)} />
          </label>
          <label className="ui-field">
            <span>
              {t.org.form.phone} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input montant" type="tel" maxLength={32} value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
        </>
      )}
      <div className="ui-actions">
        <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
          {busy ? t.common.saving : t.common.save}
        </button>
        <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
          {t.common.cancel}
        </button>
      </div>
    </form>
  );
}

export function EditEntityForm({ entity, busy, onSubmit, onCancel }: FormProps<UpdateValues> & { entity: Entity }) {
  const t = useT();
  const [values, setValues] = useState<UpdateValues>({
    name: entity.name,
    manager_name: entity.manager_name ?? "",
    phone: entity.phone ?? "",
    address: entity.address ?? "",
  });
  const set = (field: keyof UpdateValues) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <form className="ui-form ui-enter" onSubmit={submit} aria-label={t.org.edit}>
      <h3>{t.org.edit}</h3>
      <p className="ui-hint">{t.org.form.codeNeverChanges}</p>
      <label className="ui-field">
        {t.org.form.name}
        <input className="ui-input" required maxLength={120} value={values.name} onChange={set("name")} />
      </label>
      <label className="ui-field">
        {t.org.form.manager}
        <input className="ui-input" maxLength={120} value={values.manager_name} onChange={set("manager_name")} />
      </label>
      <label className="ui-field">
        {t.org.form.phone}
        <input className="ui-input montant" type="tel" maxLength={32} value={values.phone} onChange={set("phone")} />
      </label>
      <label className="ui-field">
        {t.org.form.address}
        <input className="ui-input" maxLength={500} value={values.address} onChange={set("address")} />
      </label>
      <div className="ui-actions">
        <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
          {busy ? t.common.saving : t.common.save}
        </button>
        <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
          {t.common.cancel}
        </button>
      </div>
    </form>
  );
}

export function ReasonForm({
  title,
  help,
  confirmLabel,
  busy,
  onSubmit,
  onCancel,
}: FormProps<string> & { title: string; help: string; confirmLabel: string }) {
  const t = useT();
  const [reason, setReason] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(reason.trim());
  }

  return (
    <form className="ui-form ui-enter" onSubmit={submit} aria-label={title}>
      <h3>{title}</h3>
      <p className="ui-hint">{help}</p>
      <label className="ui-field">
        {t.org.form.reason}
        <input className="ui-input" required minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      <div className="ui-actions">
        <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
          {busy ? t.common.saving : confirmLabel}
        </button>
        <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
          {t.common.cancel}
        </button>
      </div>
    </form>
  );
}
