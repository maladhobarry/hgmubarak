import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { Message, PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, formatPhone } from "../../lib/format";
import { ReasonForm } from "../organisation/EntityForms";
import "./platform.css";

type TenantRow = { id: string; code: string; name: string; is_active: boolean; created_at: string; users: number };
type TenantCreated = TenantRow & { admin_phone: string; temporary_password: string };

/** Espace du propriétaire de la plateforme : créer et suspendre des organisations clientes. */
export function PlatformPage() {
  const t = useT();
  const [tenants, setTenants] = useState<TenantRow[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [toggling, setToggling] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", admin_full_name: "", admin_phone: "" });
  const [created, setCreated] = useState<TenantCreated | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTenants(await api.get<TenantRow[]>("/plateforme/organisations"));
    } catch (err) {
      setError(errorMessage(t, err));
      setTenants([]);
    }
  }, [t]);

  // Synchronisation avec le serveur à l'ouverture de la page.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<TenantCreated>("/plateforme/organisations", form);
      setCreated(result);
      setNotice(t.platform.created(result.name));
      setAdding(false);
      setForm({ name: "", admin_full_name: "", admin_phone: "" });
      await load();
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  async function setActive(tenant: TenantRow, reason: string) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/plateforme/organisations/${tenant.id}/${tenant.is_active ? "desactiver" : "reactiver"}`, { reason });
      setToggling(null);
      await load();
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  const set = (field: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  return (
    <div className="ui-page">
      <PageHeader
        icon="societe_mere"
        title={t.platform.title}
        subtitle={t.platform.subtitle}
        aside={
          !adding && (
            <button type="button" className="ui-btn ui-btn--primary" onClick={() => setAdding(true)}>
              <Icon name="plus" size={20} />
              {t.platform.add}
            </button>
          )
        }
      />
      <p className="ui-box plt-privacy">
        <Icon name="lock" size={18} />
        {t.platform.privacy}
      </p>
      {error && <Message tone="error">{error}</Message>}
      {notice && <Message tone="ok">{notice}</Message>}

      {created && (
        <section className="usr-temp ui-enter" aria-labelledby="plt-temp">
          <h3 id="plt-temp">
            <Icon name="key" />
            {created.name}
          </h3>
          <p className="ui-hint">{t.platform.tempHelp(formatPhone(created.admin_phone))}</p>
          <p className="usr-temp__value montant">{created.temporary_password}</p>
          <button type="button" className="ui-btn ui-btn--primary" onClick={() => setCreated(null)}>
            <Icon name="check" size={20} />
            {t.users.tempDone}
          </button>
        </section>
      )}

      {adding && (
        <section className="ui-card ui-card--pad plt-form">
          <form className="ui-form ui-enter" onSubmit={submit} aria-label={t.platform.addTitle}>
            <h2>{t.platform.addTitle}</h2>
            <p className="ui-hint">{t.platform.addHelp}</p>
            <label className="ui-field">
              {t.platform.name}
              <input className="ui-input" required minLength={2} maxLength={120} value={form.name} onChange={set("name")} />
            </label>
            <label className="ui-field">
              {t.platform.adminName}
              <input className="ui-input" required minLength={2} maxLength={120} value={form.admin_full_name} onChange={set("admin_full_name")} />
            </label>
            <label className="ui-field">
              {t.platform.adminPhone}
              <input className="ui-input montant" type="tel" required maxLength={32} value={form.admin_phone} onChange={set("admin_phone")} />
            </label>
            <div className="ui-actions">
              <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
                {busy ? t.common.saving : t.platform.create}
              </button>
              <button type="button" className="ui-btn" onClick={() => setAdding(false)} disabled={busy}>
                {t.common.cancel}
              </button>
            </div>
          </form>
        </section>
      )}

      {tenants === null ? (
        <output className="ui-hint">{t.common.loading}</output>
      ) : tenants.length === 0 ? (
        <p className="ui-hint">{t.platform.empty}</p>
      ) : (
        <ul className="plt-list">
          {tenants.map((tenant) => (
            <li key={tenant.id} className="ui-card plt-item">
              <div className="plt-item__main">
                <span className={tenant.is_active ? "plt-icon" : "plt-icon plt-icon--off"}>
                  <Icon name="societe_mere" size={24} />
                </span>
                <div className="plt-item__text">
                  <h2>{tenant.name}</h2>
                  <p className="ui-hint">
                    <span className="montant">{tenant.code}</span> · {t.platform.users(tenant.users)} ·{" "}
                    {t.platform.since(formatDateTime(tenant.created_at))}
                  </p>
                </div>
                <span className={tenant.is_active ? "ui-badge ui-badge--ok" : "ui-badge ui-badge--off"}>
                  {tenant.is_active ? t.platform.active : t.platform.inactive}
                </span>
                {toggling !== tenant.id && (
                  <button
                    type="button"
                    className={tenant.is_active ? "ui-btn ui-btn--danger" : "ui-btn"}
                    onClick={() => setToggling(tenant.id)}
                  >
                    <Icon name="power" size={20} />
                    {tenant.is_active ? t.platform.deactivate : t.platform.reactivate}
                  </button>
                )}
              </div>
              {toggling === tenant.id && (
                <ReasonForm
                  title={tenant.is_active ? t.platform.deactivate : t.platform.reactivate}
                  help={tenant.is_active ? t.platform.deactivateHelp : t.platform.reactivateHelp}
                  confirmLabel={tenant.is_active ? t.platform.deactivate : t.platform.reactivate}
                  busy={busy}
                  onSubmit={(reason) => void setActive(tenant, reason)}
                  onCancel={() => setToggling(null)}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
