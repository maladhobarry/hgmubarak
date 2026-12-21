import { useCallback, useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { Message, PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { digitsOnly, formatRate, formatShort, groupDigits } from "../../lib/money";
import { can } from "../../lib/rights";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { Me } from "../auth/types";
import { Tabs } from "../cash/parts";
import type { Category, Currency, Direction, ModeKind, Parametres, PaymentMode, RateProvider } from "../cash/types";

type Tab = "currencies" | "modes" | "categories" | "thresholds";

/** Paramètres de l'organisation (PRM) : devises et taux, modes de paiement, catégories, seuils. */
export function SettingsPage({ me }: { me: Me }) {
  const t = useT();
  const ts = t.finance.settings;
  const [tab, setTab] = useState<Tab>("currencies");
  const [data, setData] = useState<Parametres | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canEdit = can(me, "parametres", "modifier");
  const canCreate = can(me, "parametres", "creer");

  const load = useCallback(async () => {
    try {
      setData(await api.get<Parametres>("/parametres"));
    } catch (err) {
      setError(errorMessage(t, err));
    }
  }, [t]);

  // Synchronisation avec le serveur à l'ouverture de la page.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  const done = useCallback(
    (message: string) => {
      setNotice(message);
      setError(null);
      void load();
    },
    [load],
  );

  return (
    <div className="ui-page fin">
      <PageHeader icon="settings" title={ts.title} subtitle={ts.subtitle} />
      <Tabs
        label={ts.title}
        tabs={[
          { key: "currencies", label: ts.tabCurrencies },
          { key: "modes", label: ts.tabModes },
          { key: "categories", label: ts.tabCategories },
          { key: "thresholds", label: ts.tabThresholds },
        ]}
        value={tab}
        onChange={(key) => {
          setTab(key);
          setNotice(null);
        }}
      />
      {notice && <Message tone="ok">{notice}</Message>}
      {error && <Message tone="error">{error}</Message>}
      {!data ? (
        !error && <p className="ui-hint">{ts.loading}</p>
      ) : (
        <>
          {tab === "currencies" && <Currencies data={data} canEdit={canEdit} canCreate={canCreate} onDone={done} onError={setError} />}
          {tab === "modes" && <Modes data={data} canEdit={canEdit} canCreate={canCreate} onDone={done} onError={setError} />}
          {tab === "categories" && <Categories data={data} canEdit={canEdit} canCreate={canCreate} onDone={done} />}
          {tab === "thresholds" && <Thresholds data={data} canEdit={canEdit} onDone={done} />}
        </>
      )}
    </div>
  );
}

type SectionProps = {
  data: Parametres;
  canEdit: boolean;
  canCreate: boolean;
  onDone: (message: string) => void;
  onError: (message: string | null) => void;
};

const PROVIDERS: RateProvider[] = ["er-api", "frankfurter", "none"];

function Currencies({ data, canEdit, canCreate, onDone, onError }: SectionProps) {
  const t = useT();
  const ts = t.finance.settings;
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const stale = data.currencies.filter((c) => !c.is_reference && c.fixed_rate === null && c.is_active && c.current.stale);

  async function saveSettings(body: Record<string, unknown>) {
    try {
      await api.patch("/parametres/reglages", body);
      onDone(ts.saved);
    } catch (err) {
      onError(errorMessage(t, err));
    }
  }

  async function refresh() {
    setBusy(true);
    try {
      const result = await api.post<{ updated: string[]; missing: string[] }>("/parametres/taux/actualiser");
      onDone([ts.refreshed(result.updated.join(", ")), result.missing.length ? ts.missing(result.missing.join(", ")) : ""].join(" ").trim());
    } catch (err) {
      onError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="ui-card ui-card--pad" aria-labelledby="set-auto">
        <div>
          <h2 id="set-auto">{ts.autoTitle}</h2>
          <p className="fin-note">{ts.autoHelp}</p>
        </div>
        <div className="fin-filters">
          <label className="ui-field" style={{ gridColumn: "span 2" }}>
            <span className="ui-field__label">{ts.provider}</span>
            <select
              className="ui-input"
              disabled={!canEdit}
              value={data.settings.rate_provider}
              onChange={(e) => void saveSettings({ rate_provider: e.target.value })}
            >
              {PROVIDERS.map((p) => (
                <option key={p} value={p}>
                  {ts.providers[p]}
                </option>
              ))}
            </select>
          </label>
          <label className="ui-field">
            <span className="ui-field__label">{ts.hour}</span>
            <select
              className="ui-input"
              disabled={!canEdit || data.settings.rate_provider === "none"}
              value={data.settings.rate_hour}
              onChange={(e) => void saveSettings({ rate_hour: Number(e.target.value) })}
            >
              {Array.from({ length: 24 }, (_, h) => (
                <option key={h} value={h}>
                  {String(h).padStart(2, "0")}:00
                </option>
              ))}
            </select>
          </label>
          {canEdit && data.settings.rate_provider !== "none" && (
            <button type="button" className="ui-btn" disabled={busy} onClick={() => void refresh()}>
              <Icon name="history" size={20} />
              {busy ? ts.refreshing : ts.refresh}
            </button>
          )}
        </div>
        <p className="fin-note">
          {ts.reference} : <strong>{data.settings.reference_currency}</strong> · {ts.timezone} : <strong>{data.settings.timezone}</strong>
        </p>
      </section>
      {stale.length > 0 && (
        <output className="fin-alert fin-alert--warn">
          <Icon name="alert" size={22} />
          {ts.staleBanner(stale.map((c) => c.code).join(", "))}
        </output>
      )}
      <section className="ui-card ui-card--pad" aria-labelledby="set-cur">
        <div className="fin-head">
          <div>
            <h2 id="set-cur">{ts.currenciesTitle}</h2>
            <p className="fin-note">{ts.currenciesHelp}</p>
          </div>
          {canCreate && !adding && (
            <button type="button" className="ui-btn ui-btn--primary" onClick={() => setAdding(true)}>
              <Icon name="plus" size={20} />
              {ts.addCurrency}
            </button>
          )}
        </div>
        {adding && (
          <CurrencyForm
            onCancel={() => setAdding(false)}
            onSaved={(code) => {
              setAdding(false);
              onDone(ts.form.created(code));
            }}
          />
        )}
        {editing && (
          <RateForm
            currency={data.currencies.find((c) => c.code === editing) as Currency}
            onCancel={() => setEditing(null)}
            onSaved={(code) => {
              setEditing(null);
              onDone(ts.rateSaved(code));
            }}
          />
        )}
        <div className="fin-scroll">
          <table className="fin-table" style={{ minWidth: 900 }}>
            <thead>
              <tr>
                <th scope="col">{ts.colCode}</th>
                <th scope="col">{ts.colName}</th>
                <th scope="col">{ts.colSymbol}</th>
                <th scope="col">{ts.colDecimals}</th>
                <th scope="col">{ts.colRate}</th>
                <th scope="col">{ts.colSource}</th>
                <th scope="col">{ts.colUpdated}</th>
                {canEdit && <th scope="col">{ts.colAction}</th>}
              </tr>
            </thead>
            <tbody>
              {data.currencies.map((c) => (
                <CurrencyRow key={c.code} currency={c} canEdit={canEdit} onEdit={() => setEditing(c.code)} onDone={onDone} onError={onError} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function CurrencyRow({
  currency: c,
  canEdit,
  onEdit,
  onDone,
  onError,
}: {
  currency: Currency;
  canEdit: boolean;
  onEdit: () => void;
  onDone: (message: string) => void;
  onError: (message: string | null) => void;
}) {
  const t = useT();
  const ts = t.finance.settings;
  const source = c.is_reference ? null : c.current.source;
  async function toggle() {
    try {
      await api.patch(`/parametres/devises/${c.code}`, { is_active: !c.is_active });
      onDone(ts.saved);
    } catch (err) {
      onError(errorMessage(t, err));
    }
  }
  return (
    <tr className={c.is_active ? undefined : "is-cancelled"}>
      <th scope="row" className="fin-mono amt--brand">
        {c.code}
      </th>
      <td>
        {c.name}
        {!c.is_active && (
          <span className="ui-badge ui-badge--off ui-badge--sm" style={{ marginLeft: 8 }}>
            {ts.off}
          </span>
        )}
      </td>
      <td>{c.symbol}</td>
      <td className="fin-mono">{c.decimals}</td>
      <td>
        {c.is_reference ? (
          <span className="ui-badge ui-badge--off">{ts.referenceBadge}</span>
        ) : c.current.rate ? (
          <span className="fin-mono" style={{ fontWeight: 600 }}>
            {ts.rateLine(c.code, formatRate(c.current.rate))}
          </span>
        ) : (
          <span className="amt--transit">{ts.noRate}</span>
        )}
      </td>
      <td>
        {source === null ? (
          "—"
        ) : c.current.stale ? (
          <span className="ui-badge ui-badge--warn">{ts.stale}</span>
        ) : (
          <span className="fin-sub">{ts.sources[source]}</span>
        )}
      </td>
      <td className="fin-mono fin-sub">{c.current.at ? formatShort(c.current.at) : "—"}</td>
      {canEdit && (
        <td>
          {!c.is_reference && (
            <span className="ui-actions" style={{ flexWrap: "nowrap" }}>
              {c.fixed_rate === null && c.is_active && (
                <button type="button" className="ui-btn" onClick={onEdit}>
                  {ts.editRate}
                </button>
              )}
              <button type="button" className="ui-btn" onClick={() => void toggle()}>
                {c.is_active ? ts.turnOff : ts.turnOn}
              </button>
            </span>
          )}
        </td>
      )}
    </tr>
  );
}

function RateForm({ currency, onCancel, onSaved }: { currency: Currency; onCancel: () => void; onSaved: (code: string) => void }) {
  const t = useT();
  const ts = t.finance.settings;
  const f = useFieldErrors();
  const [rate, setRate] = useState(currency.current.rate ? formatRate(currency.current.rate).replace(/\s/g, "") : "");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    const value = rate.replace(/\s/g, "").replace(",", ".");
    if (!/^\d+(\.\d{1,10})?$/.test(value) || Number(value) <= 0) {
      f.set("rate", t.forms.invalid);
      return;
    }
    setBusy(true);
    try {
      await api.post(`/parametres/devises/${currency.code}/taux`, { rate: value, note: note.trim() || undefined });
      onSaved(currency.code);
    } catch (err) {
      setBusy(false);
      if (!f.fromApi(err)) {
        f.set("rate", errorMessage(t, err));
      }
    }
  }

  return (
    <form className="ui-box fin-inline-form ui-enter" noValidate onSubmit={f.submit(() => void save())} aria-label={`${ts.editRate} · ${currency.code}`}>
      <div className="ui-field">
        <label className="ui-field__label">
          {ts.rateLabel(currency.code)}
          <input className="ui-input fin-mono" inputMode="decimal" required {...f.field("rate")} value={rate} onChange={(e) => setRate(e.target.value)} />
        </label>
        {f.error("rate")}
      </div>
      <label className="ui-field">
        <span className="ui-field__label">{ts.rateNote}</span>
        <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
        {busy ? t.common.saving : t.common.save}
      </button>
      <button type="button" className="ui-btn" onClick={onCancel}>
        {t.common.cancel}
      </button>
    </form>
  );
}

function CurrencyForm({ onCancel, onSaved }: { onCancel: () => void; onSaved: (code: string) => void }) {
  const t = useT();
  const ts = t.finance.settings;
  const f = useFieldErrors();
  const [form, setForm] = useState({ code: "", name: "", symbol: "", decimals: "2", rate: "" });
  const [busy, setBusy] = useState(false);

  async function save() {
    const rate = form.rate.replace(/\s/g, "").replace(",", ".");
    if (rate && (!/^\d+(\.\d{1,10})?$/.test(rate) || Number(rate) <= 0)) {
      f.set("rate", t.forms.invalid);
      return;
    }
    setBusy(true);
    try {
      const created = await api.post<Currency>("/parametres/devises", {
        code: form.code.trim(),
        name: form.name.trim(),
        symbol: form.symbol.trim(),
        decimals: Number(form.decimals),
        rate: rate || undefined,
      });
      onSaved(created.code);
    } catch (err) {
      setBusy(false);
      if (!f.fromApi(err)) {
        f.set("code", errorMessage(t, err));
      }
    }
  }

  const input = (key: keyof typeof form, label: string, props: Record<string, unknown>) => (
    <div className="ui-field">
      <label className="ui-field__label">
        {label}
        <input className="ui-input" {...props} {...f.field(key)} value={form[key]} onChange={(e) => setForm((c) => ({ ...c, [key]: e.target.value }))} />
      </label>
      {f.error(key)}
    </div>
  );

  return (
    <form className="ui-box fin-inline-form ui-enter" noValidate onSubmit={f.submit(() => void save())} aria-label={ts.addCurrency}>
      {input("code", ts.form.code, { required: true, minLength: 3, maxLength: 3, autoComplete: "off", style: { textTransform: "uppercase" } })}
      {input("name", ts.form.name, { required: true, maxLength: 60 })}
      {input("symbol", ts.form.symbol, { required: true, maxLength: 8 })}
      <label className="ui-field" style={{ flex: "0 1 120px" }}>
        <span className="ui-field__label">{ts.form.decimals}</span>
        <select className="ui-input" value={form.decimals} onChange={(e) => setForm((c) => ({ ...c, decimals: e.target.value }))}>
          {[0, 1, 2, 3, 4].map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </label>
      {input("rate", ts.form.rate, { inputMode: "decimal" })}
      <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
        {busy ? t.common.saving : ts.form.create}
      </button>
      <button type="button" className="ui-btn" onClick={onCancel}>
        {t.common.cancel}
      </button>
    </form>
  );
}

const KINDS: ModeKind[] = ["cash", "mobile", "bank", "cheque", "other"];

function Modes({ data, canEdit, canCreate, onDone, onError }: SectionProps) {
  const t = useT();
  const ts = t.finance.settings;
  const f = useFieldErrors();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<ModeKind>("mobile");
  const [cutting, setCutting] = useState<string | null>(null);
  const [entity, setEntity] = useState("");

  async function patch(mode: PaymentMode, body: Record<string, unknown>) {
    try {
      await api.patch(`/parametres/modes/${mode.id}`, body);
      onDone(ts.saved);
    } catch (err) {
      onError(errorMessage(t, err));
    }
  }

  async function setOff(mode: PaymentMode, codes: string[]) {
    try {
      await api.put(`/parametres/modes/${mode.id}/entites-coupees`, { entity_codes: codes });
      setCutting(null);
      setEntity("");
      onDone(ts.saved);
    } catch (err) {
      if (!f.fromApi(err)) {
        onError(errorMessage(t, err));
      }
    }
  }

  async function add() {
    try {
      await api.post("/parametres/modes", { name: name.trim(), kind });
      setName("");
      onDone(ts.saved);
    } catch (err) {
      if (!f.fromApi(err)) {
        onError(errorMessage(t, err));
      }
    }
  }

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="set-modes">
      <div>
        <h2 id="set-modes">{ts.modesTitle}</h2>
        <p className="fin-note">{ts.modesHelp}</p>
      </div>
      <ul className="fin-list">
        {data.modes.map((mode) => (
          <li key={mode.id}>
            <span className="fin-list__main">
              <strong>{mode.name}</strong>
              <span className="fin-sub">
                {ts.kinds[mode.kind]} · {mode.off_entities.length ? ts.cutFor(mode.off_entities.join(", ")) : ts.everywhere}
              </span>
            </span>
            {canEdit && mode.is_active && (
              <span className="ui-actions">
                {mode.off_entities.map((code) => (
                  <button
                    key={code}
                    type="button"
                    className="ui-btn"
                    onClick={() => void setOff(mode, mode.off_entities.filter((c) => c !== code))}
                  >
                    {ts.cutRemove(code)}
                  </button>
                ))}
                <button type="button" className="ui-btn" onClick={() => setCutting(cutting === mode.id ? null : mode.id)}>
                  {ts.cutAdd}
                </button>
              </span>
            )}
            <button
              type="button"
              role="switch"
              className="fin-switch"
              aria-checked={mode.is_active}
              aria-label={ts.active(mode.name)}
              disabled={!canEdit}
              onClick={() => void patch(mode, { is_active: !mode.is_active })}
            />
            {cutting === mode.id && (
              <form
                className="fin-inline-form"
                style={{ flexBasis: "100%" }}
                noValidate
                onSubmit={f.submit(() => void setOff(mode, [...mode.off_entities, entity.trim().toUpperCase()]))}
              >
                <div className="ui-field">
                  <label className="ui-field__label">
                    {ts.cutEntity}
                    <input
                      className="ui-input fin-mono"
                      required
                      maxLength={255}
                      placeholder="SM01-SN-BM01-B02"
                      {...f.field("entity_codes")}
                      value={entity}
                      onChange={(e) => setEntity(e.target.value)}
                    />
                  </label>
                  {f.error("entity_codes")}
                </div>
                <button type="submit" className="ui-btn ui-btn--primary">
                  {t.common.save}
                </button>
              </form>
            )}
          </li>
        ))}
      </ul>
      {canCreate && (
        <form className="fin-inline-form" noValidate onSubmit={f.submit(() => void add())} aria-label={ts.addMode}>
          <div className="ui-field">
            <label className="ui-field__label">
              {ts.modeName}
              <input className="ui-input" required maxLength={60} {...f.field("name")} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {f.error("name")}
          </div>
          <label className="ui-field" style={{ flex: "0 1 200px" }}>
            <span className="ui-field__label">{ts.modeKind}</span>
            <select className="ui-input" value={kind} onChange={(e) => setKind(e.target.value as ModeKind)}>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ts.kinds[k]}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="ui-btn ui-btn--primary">
            <Icon name="plus" size={20} />
            {ts.addMode}
          </button>
        </form>
      )}
    </section>
  );
}

function Categories({ data, canEdit, canCreate, onDone }: Omit<SectionProps, "onError">) {
  const ts = useT().finance.settings;
  return (
    <section className="ui-card ui-card--pad" aria-labelledby="set-cat">
      <h2 id="set-cat">{ts.categoriesTitle}</h2>
      <div className="fin-grid-2">
        {(["in", "out"] as Direction[]).map((direction) => (
          <CategoryColumn
            key={direction}
            direction={direction}
            items={data.categories.filter((c) => c.direction === direction)}
            canEdit={canEdit}
            canCreate={canCreate}
            onDone={onDone}
          />
        ))}
      </div>
    </section>
  );
}

function CategoryColumn({
  direction,
  items,
  canEdit,
  canCreate,
  onDone,
}: {
  direction: Direction;
  items: Category[];
  canEdit: boolean;
  canCreate: boolean;
  onDone: (message: string) => void;
}) {
  const t = useT();
  const ts = t.finance.settings;
  const f = useFieldErrors();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function add() {
    try {
      await api.post("/parametres/categories", { direction, name: name.trim() });
      setName("");
      onDone(ts.saved);
    } catch (err) {
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    }
  }

  async function toggle(category: Category) {
    try {
      await api.patch(`/parametres/categories/${category.id}`, { is_active: !category.is_active });
      onDone(ts.saved);
    } catch (err) {
      setError(errorMessage(t, err));
    }
  }

  return (
    <div className="ui-form" style={{ gap: 12 }}>
      <h3 style={{ margin: 0, fontSize: "1.0625rem" }} className={direction === "in" ? "amt--in" : "amt--out"}>
        {direction === "in" ? ts.inTitle : ts.outTitle}
      </h3>
      {error && <Message tone="error">{error}</Message>}
      <div className="chips__row">
        {items.map((c) => (
          <span key={c.id} className="chip" style={{ cursor: "default", opacity: c.is_active ? 1 : 0.55 }}>
            {c.name}
            {canEdit && (
              <button
                type="button"
                className="fin-more"
                style={{ minHeight: 32, fontSize: "0.875rem" }}
                onClick={() => void toggle(c)}
              >
                {c.is_active ? ts.turnOff : ts.turnOn}
              </button>
            )}
          </span>
        ))}
      </div>
      {canCreate && (
        <form className="fin-inline-form" noValidate onSubmit={f.submit(() => void add())} aria-label={`${ts.addCategory} · ${direction === "in" ? ts.inTitle : ts.outTitle}`}>
          <div className="ui-field">
            <label className="ui-field__label">
              {ts.categoryName}
              <input className="ui-input" required maxLength={60} {...f.field("name")} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {f.error("name")}
          </div>
          <button type="submit" className="ui-btn ui-btn--primary">
            <Icon name="plus" size={20} />
            {ts.addCategory}
          </button>
        </form>
      )}
    </div>
  );
}

function Thresholds({ data, canEdit, onDone }: { data: Parametres; canEdit: boolean; onDone: (message: string) => void }) {
  const t = useT();
  const ts = t.finance.settings;
  const f = useFieldErrors();
  const [limit, setLimit] = useState(data.settings.default_credit_limit === null ? "" : String(data.settings.default_credit_limit));
  const [reminder, setReminder] = useState(String(data.settings.reminder_days));
  const [tolerance, setTolerance] = useState(data.settings.rate_tolerance_pct.replace(".", ","));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    const pct = tolerance.replace(",", ".");
    if (!/^\d{1,3}(\.\d{1,2})?$/.test(pct) || Number(pct) > 100) {
      f.set("rate_tolerance_pct", t.forms.invalid);
      return;
    }
    setBusy(true);
    try {
      await api.patch("/parametres/reglages", {
        ...(limit ? { default_credit_limit: Number(limit) } : { clear_credit_limit: true }),
        reminder_days: Number(reminder),
        rate_tolerance_pct: pct,
      });
      onDone(ts.saved);
    } catch (err) {
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="ui-card ui-card--pad" style={{ maxWidth: 560 }} noValidate onSubmit={f.submit(() => void save())} aria-labelledby="set-thr">
      <h2 id="set-thr">{ts.thresholdsTitle}</h2>
      {error && <Message tone="error">{error}</Message>}
      <div className="ui-field">
        <label className="ui-field__label">
          {ts.creditLimit}
          <span className="ui-input-group">
            <input
              className="ui-input fin-mono"
              inputMode="numeric"
              disabled={!canEdit}
              {...f.field("default_credit_limit")}
              value={groupDigits(limit)}
              onChange={(e) => setLimit(digitsOnly(e.target.value))}
            />
            <span className="ui-input-addon">FCFA</span>
          </span>
        </label>
        {f.error("default_credit_limit")}
        <span className="ui-hint">{ts.creditLimitHint}</span>
      </div>
      <div className="ui-field">
        <label className="ui-field__label">
          {ts.reminder}
          <input
            className="ui-input fin-mono"
            type="number"
            min={1}
            max={365}
            required
            disabled={!canEdit}
            {...f.field("reminder_days")}
            value={reminder}
            onChange={(e) => setReminder(e.target.value)}
          />
        </label>
        {f.error("reminder_days")}
        <span className="ui-hint">{ts.reminderHint}</span>
      </div>
      <div className="ui-field">
        <label className="ui-field__label">
          {ts.tolerance}
          <input
            className="ui-input fin-mono"
            inputMode="decimal"
            required
            disabled={!canEdit}
            {...f.field("rate_tolerance_pct")}
            value={tolerance}
            onChange={(e) => setTolerance(e.target.value)}
          />
        </label>
        {f.error("rate_tolerance_pct")}
        <span className="ui-hint">{ts.toleranceHint}</span>
      </div>
      {canEdit && (
        <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
          {busy ? t.common.saving : t.common.save}
        </button>
      )}
    </form>
  );
}
