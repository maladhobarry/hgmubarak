import { useState } from "react";
import { useT } from "../../i18n";
import { useFieldErrors } from "../../lib/useFieldErrors";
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

/** `onSubmit` renvoie l'erreur du serveur (ou rien) : celles qui nomment un champ s'affichent dessous. */
type FormProps<T> = {
  busy: boolean;
  onSubmit: (values: T) => Promise<unknown> | unknown;
  onCancel: () => void;
};

const optional = (value: string) => (value.trim() === "" ? undefined : value.trim());

function Actions({ busy, label, onCancel }: { busy: boolean; label?: string; onCancel: () => void }) {
  const t = useT();
  return (
    <div className="ui-actions">
      <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
        {busy ? t.common.saving : (label ?? t.common.save)}
      </button>
      <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
        {t.common.cancel}
      </button>
    </div>
  );
}

export function AddEntityForm({
  childType,
  nextCode,
  busy,
  onSubmit,
  onCancel,
}: FormProps<CreateValues> & { childType: EntityType; nextCode: string | null }) {
  const t = useT();
  const f = useFieldErrors();
  const [name, setName] = useState("");
  const [country, setCountry] = useState("");
  const [manager, setManager] = useState("");
  const [phone, setPhone] = useState("");
  const isCountry = childType === "pays";

  async function send() {
    const err = await onSubmit({
      name: name.trim(),
      country_code: isCountry ? country.trim().toUpperCase() : undefined,
      manager_name: optional(manager),
      phone: optional(phone),
    });
    f.fromApi(err);
  }

  return (
    <form className="ui-form ui-enter" noValidate onSubmit={f.submit(() => void send())} aria-label={t.org.add[childType]}>
      <h3>{t.org.add[childType]}</h3>
      {nextCode && (
        <p className="ui-hint">
          {t.org.form.autoCode}
          <span className="montant org-code">{nextCode}</span>
        </p>
      )}
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.name}
        <input className="ui-input" required maxLength={120} {...f.field("name")} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        {f.error("name")}
      </div>
      {isCountry && (
        <div className="ui-field">
          <label className="ui-field__label">
          {t.org.form.countryCode}
          <input
            required
            className="ui-input montant"
            maxLength={2}
            pattern="[A-Za-z]{2}"
            placeholder="SN"
            data-error={t.org.form.countryCode}
            {...f.field("country_code")}
            value={country}
            onChange={(e) => setCountry(e.target.value)}
          />
          </label>
          {f.error("country_code")}
        </div>
      )}
      {!isCountry && (
        <>
          <div className="ui-field">
            <label className="ui-field__label">
            <span>
              {t.org.form.manager} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input" maxLength={120} {...f.field("manager_name")} value={manager} onChange={(e) => setManager(e.target.value)} />
            </label>
            {f.error("manager_name")}
          </div>
          <div className="ui-field">
            <label className="ui-field__label">
            <span>
              {t.org.form.phone} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input montant" type="tel" maxLength={32} {...f.field("phone")} value={phone} onChange={(e) => setPhone(e.target.value)} />
            </label>
            {f.error("phone")}
          </div>
        </>
      )}
      <Actions busy={busy} onCancel={onCancel} />
    </form>
  );
}

export function EditEntityForm({ entity, busy, onSubmit, onCancel }: FormProps<UpdateValues> & { entity: Entity }) {
  const t = useT();
  const f = useFieldErrors();
  const [values, setValues] = useState<UpdateValues>({
    name: entity.name,
    manager_name: entity.manager_name ?? "",
    phone: entity.phone ?? "",
    address: entity.address ?? "",
  });
  const set = (field: keyof UpdateValues) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  async function send() {
    f.fromApi(await onSubmit(values));
  }

  return (
    <form className="ui-form ui-enter" noValidate onSubmit={f.submit(() => void send())} aria-label={t.org.edit}>
      <h3>{t.org.edit}</h3>
      <p className="ui-hint">{t.org.form.codeNeverChanges}</p>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.name}
        <input className="ui-input" required maxLength={120} {...f.field("name")} value={values.name} onChange={set("name")} />
        </label>
        {f.error("name")}
      </div>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.manager}
        <input className="ui-input" maxLength={120} {...f.field("manager_name")} value={values.manager_name} onChange={set("manager_name")} />
        </label>
        {f.error("manager_name")}
      </div>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.phone}
        <input className="ui-input montant" type="tel" maxLength={32} {...f.field("phone")} value={values.phone} onChange={set("phone")} />
        </label>
        {f.error("phone")}
      </div>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.address}
        <input className="ui-input" maxLength={500} {...f.field("address")} value={values.address} onChange={set("address")} />
        </label>
        {f.error("address")}
      </div>
      <Actions busy={busy} onCancel={onCancel} />
    </form>
  );
}

export function ReasonForm({
  title,
  help,
  confirmLabel,
  busy,
  danger = false,
  onSubmit,
  onCancel,
}: FormProps<string> & { title: string; help: string; confirmLabel: string; danger?: boolean }) {
  const t = useT();
  const f = useFieldErrors();
  const [reason, setReason] = useState("");

  async function send() {
    f.fromApi(await onSubmit(reason.trim()));
  }

  return (
    <form className="ui-form ui-enter" noValidate onSubmit={f.submit(() => void send())} aria-label={title}>
      <h3>{title}</h3>
      <p className={danger ? "ui-box ui-box--danger" : "ui-hint"}>{help}</p>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.org.form.reason}
        <input className="ui-input" required minLength={3} maxLength={500} {...f.field("reason")} value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {f.error("reason")}
      </div>
      <div className="ui-actions">
        <button type="submit" className={danger ? "ui-btn ui-btn--danger-solid" : "ui-btn ui-btn--primary"} disabled={busy}>
          {busy ? t.common.saving : confirmLabel}
        </button>
        <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
          {t.common.cancel}
        </button>
      </div>
    </form>
  );
}
