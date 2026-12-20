import { useState, type FormEvent } from "react";
import { ADD_LABEL, type Entity, type EntityType } from "./types";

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
    <form className="org-form" onSubmit={submit} aria-label={ADD_LABEL[childType]}>
      <h3>{ADD_LABEL[childType]}</h3>
      {nextCode && (
        <p className="org-note">
          Code attribué automatiquement : <span className="montant org-code">{nextCode}</span>
        </p>
      )}
      <label>
        Nom
        <input required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      {isCountry && (
        <label>
          Code du pays (2 lettres)
          <input
            required
            className="montant"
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
          <label>
            Responsable <span className="org-optional">(facultatif)</span>
            <input maxLength={120} value={manager} onChange={(e) => setManager(e.target.value)} />
          </label>
          <label>
            Téléphone <span className="org-optional">(facultatif)</span>
            <input type="tel" maxLength={32} value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
        </>
      )}
      <div className="org-actions">
        <button type="submit" className="org-btn org-btn--primary" disabled={busy}>
          {busy ? "Enregistrement…" : "Enregistrer"}
        </button>
        <button type="button" className="org-btn" onClick={onCancel} disabled={busy}>
          Annuler
        </button>
      </div>
    </form>
  );
}

export function EditEntityForm({ entity, busy, onSubmit, onCancel }: FormProps<UpdateValues> & { entity: Entity }) {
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
    <form className="org-form" onSubmit={submit} aria-label="Modifier">
      <h3>Modifier</h3>
      <p className="org-note">Le code ne change jamais : seules ces informations sont modifiables.</p>
      <label>
        Nom
        <input required maxLength={120} value={values.name} onChange={set("name")} />
      </label>
      <label>
        Responsable
        <input maxLength={120} value={values.manager_name} onChange={set("manager_name")} />
      </label>
      <label>
        Téléphone
        <input type="tel" maxLength={32} value={values.phone} onChange={set("phone")} />
      </label>
      <label>
        Adresse
        <input maxLength={500} value={values.address} onChange={set("address")} />
      </label>
      <div className="org-actions">
        <button type="submit" className="org-btn org-btn--primary" disabled={busy}>
          {busy ? "Enregistrement…" : "Enregistrer"}
        </button>
        <button type="button" className="org-btn" onClick={onCancel} disabled={busy}>
          Annuler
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
  const [reason, setReason] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(reason.trim());
  }

  return (
    <form className="org-form" onSubmit={submit} aria-label={title}>
      <h3>{title}</h3>
      <p className="org-note">{help}</p>
      <label>
        Motif
        <input required minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      <div className="org-actions">
        <button type="submit" className="org-btn org-btn--primary" disabled={busy}>
          {busy ? "Enregistrement…" : confirmLabel}
        </button>
        <button type="button" className="org-btn" onClick={onCancel} disabled={busy}>
          Annuler
        </button>
      </div>
    </form>
  );
}
