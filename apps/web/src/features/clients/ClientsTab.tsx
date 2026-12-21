import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { addDays, fcfa, formatDate, formatShort, grouped, todayIso } from "../../lib/money";
import { can } from "../../lib/rights";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { Me } from "../auth/types";
import { Confirm, FlowHead } from "../cash/Flows";
import { AmountPad, Chips, StatusBadge } from "../cash/parts";
import type { BoxReference, Client, ClientDetail, ClientList, CreditResult } from "../cash/types";
import { ReasonForm } from "../organisation/EntityForms";
import { ContactButtons, phoneLabel } from "./ClientsPage";

type View =
  | { kind: "list" }
  | { kind: "new"; phone?: string }
  | { kind: "detail"; id: string }
  | { kind: "edit"; client: ClientDetail }
  | { kind: "give"; client: ClientDetail }
  | { kind: "receive"; client: ClientDetail };

type Props = { me: Me; box: BoxReference | null; onTouched: () => void };

export function ClientsTab({ me, box, onTouched }: Props) {
  const [view, setView] = useState<View>({ kind: "list" });
  const [notice, setNotice] = useState<string | null>(null);

  const open = (id: string, message: string | null = null) => {
    setNotice(message);
    setView({ kind: "detail", id });
  };

  switch (view.kind) {
    case "new":
      return <ClientForm me={me} box={box} phone={view.phone} onCancel={() => setView({ kind: "list" })} onSaved={(c, m) => open(c.id, m)} />;
    case "edit":
      return <ClientForm me={me} box={box} client={view.client} onCancel={() => open(view.client.id)} onSaved={(c, m) => open(c.id, m)} />;
    case "give":
      return box ? (
        <GiveFlow client={view.client} box={box} onCancel={() => open(view.client.id)} onDone={(m) => { onTouched(); open(view.client.id, m); }} />
      ) : null;
    case "receive":
      return box ? (
        <ReceiveFlow client={view.client} box={box} onCancel={() => open(view.client.id)} onDone={(m) => { onTouched(); open(view.client.id, m); }} />
      ) : null;
    case "detail":
      return (
        <ClientView
          me={me}
          box={box}
          id={view.id}
          notice={notice}
          onBack={() => {
            setNotice(null);
            setView({ kind: "list" });
          }}
          onAction={(next) => {
            setNotice(null);
            setView(next);
          }}
          onTouched={onTouched}
        />
      );
    default:
      return <ClientListView me={me} onOpen={(id) => open(id)} onNew={(phone) => setView({ kind: "new", phone })} />;
  }
}

const AGING_COLORS = ["var(--hgm-positif)", "var(--hgm-ocre)", "var(--hgm-alerte)", "var(--hgm-negatif)"];

function ClientListView({ me, onOpen, onNew }: { me: Me; onOpen: (id: string) => void; onNew: (phone?: string) => void }) {
  const t = useT();
  const tc = t.finance.clients;
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [data, setData] = useState<ClientList | null>(null);
  const [lookup, setLookup] = useState<string | null>(null);
  const canCreate = can(me, "credits", "creer");

  useEffect(() => {
    let alive = true;
    const params = new URLSearchParams();
    if (q.trim()) {
      params.set("q", q.trim());
    }
    if (status) {
      params.set("statut", status);
    }
    const timer = window.setTimeout(() => {
      api
        .get<ClientList>(`/clients?${params.toString()}`)
        .then((result) => alive && setData(result))
        .catch(() => alive && setData(null));
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [q, status]);

  // Un numéro complet sans résultat dans la liste : on cherche dans toute l'organisation.
  async function findByPhone() {
    setLookup(null);
    try {
      const found = await api.get<Client>(`/clients/par-telephone?telephone=${encodeURIComponent(q)}`);
      onOpen(found.id);
    } catch {
      setLookup(tc.notFoundCreate);
    }
  }

  const digits = q.replace(/\D/g, "");
  const summary = data?.summary;
  return (
    <>
      {summary && (
        <>
          <div className="fin-kpis">
            <div className="fin-kpi">
              <span>{tc.owed}</span>
              <span className="amt amt--in">{fcfa(summary.total)}</span>
              <small>{tc.owedHint(summary.with_balance)}</small>
            </div>
            <div className="fin-kpi">
              <span>{tc.late}</span>
              <span className="amt amt--transit">{fcfa(summary.late_total)}</span>
              <small>{tc.lateHint(summary.late_count)}</small>
            </div>
            <div className="fin-kpi">
              <span>{tc.over}</span>
              <span className="amt amt--out">{summary.over_count}</span>
              <small>{tc.overHint}</small>
            </div>
          </div>
          <section className="ui-card ui-card--pad" aria-labelledby="cli-aging">
            <h2 id="cli-aging">{tc.agingTitle}</h2>
            <div className="fin-aging">
              {summary.aging.map((bucket, index) => {
                const pct = summary.total ? Math.round((bucket.amount * 100) / summary.total) : 0;
                return (
                  <div key={bucket.start}>
                    <strong>{tc.aging(bucket.start, bucket.end)}</strong>
                    <span className="amt">{fcfa(bucket.amount)}</span>
                    <span className="fin-bar" aria-hidden="true">
                      <span style={{ width: `${pct}%`, background: AGING_COLORS[index] }} />
                    </span>
                    <small className="fin-sub">{tc.share(pct)}</small>
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}
      <section className="ui-card ui-card--pad" aria-labelledby="cli-list">
        <div className="fin-head">
          <h2 id="cli-list">{tc.listTitle}</h2>
          {canCreate && (
            <button type="button" className="ui-btn ui-btn--primary" onClick={() => onNew(digits.length >= 9 ? q : undefined)}>
              <Icon name="plus" size={20} />
              {tc.newClient}
            </button>
          )}
        </div>
        <div className="fin-filters">
          <label className="ui-field" style={{ gridColumn: "span 2" }}>
            <span className="ui-field__label">{tc.search}</span>
            <input className="ui-input" type="search" maxLength={120} value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <label className="ui-field">
            <span className="ui-field__label">{tc.status}</span>
            <select className="ui-input" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{tc.statusAll}</option>
              <option value="owing">{tc.statusOwing}</option>
              <option value="over">{tc.statuses.over}</option>
              <option value="late">{tc.late}</option>
              <option value="soon">{tc.statuses.soon(3)}</option>
              <option value="ok">{tc.statuses.ok}</option>
              <option value="zero">{tc.statuses.zero}</option>
            </select>
          </label>
        </div>
        {data && data.items.length === 0 ? (
          <>
            <Message tone="info">{tc.none}</Message>
            {digits.length >= 9 && (
              <div className="ui-actions">
                <button type="button" className="ui-btn" onClick={() => void findByPhone()}>
                  <Icon name="search" size={20} />
                  {tc.findByPhone}
                </button>
                <span className="ui-hint">{tc.findHint}</span>
              </div>
            )}
            {lookup && <Message tone="info">{lookup}</Message>}
          </>
        ) : (
          data && (
            <div className="fin-scroll">
              <table className="fin-table" style={{ minWidth: 820 }}>
                <thead>
                  <tr>
                    <th scope="col">{tc.colClient}</th>
                    <th scope="col">{tc.colBranch}</th>
                    <th scope="col" className="num">
                      {tc.colOwes}
                    </th>
                    <th scope="col">{tc.colStatus}</th>
                    <th scope="col">{tc.colOldest}</th>
                    <th scope="col">{tc.colLast}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <button type="button" className="fin-row-button" onClick={() => onOpen(c.id)}>
                          {c.name}
                          <span className="fin-sub fin-mono">{phoneLabel(c.phone)}</span>
                        </button>
                      </td>
                      <td>{c.entity_name}</td>
                      <td className={`num amt ${c.balance > 0 ? "amt--in" : "amt--neutral"}`} style={{ fontWeight: 700 }}>
                        {grouped(c.balance)}
                      </td>
                      <td>
                        <StatusBadge status={c.status} />
                      </td>
                      <td className="fin-mono">{c.status.oldest_days === null ? "—" : tc.days(c.status.oldest_days)}</td>
                      <td className="fin-sub">
                        {c.last_op_at
                          ? `${formatShort(c.last_op_at)} · ${c.last_op_kind === "give" ? tc.opGive : tc.opReceive} ${grouped(c.last_op_amount ?? 0)}`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </section>
    </>
  );
}

function ClientView({
  me,
  box,
  id,
  notice,
  onBack,
  onAction,
  onTouched,
}: {
  me: Me;
  box: BoxReference | null;
  id: string;
  notice: string | null;
  onBack: () => void;
  onAction: (view: View) => void;
  onTouched: () => void;
}) {
  const t = useT();
  const tc = t.finance.clients;
  const [client, setClient] = useState<ClientDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState(notice);
  const [cancelling, setCancelling] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const canCreate = can(me, "credits", "creer") && box?.is_active;
  const canCancel = can(me, "credits", "supprimer");

  const load = useCallback(async () => {
    try {
      setClient(await api.get<ClientDetail>(`/clients/${id}`));
    } catch (err) {
      setError(errorMessage(t, err));
    }
  }, [id, t]);

  // Synchronisation avec le serveur à l'ouverture de la fiche.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  if (!client) {
    return error ? <Message tone="error">{error}</Message> : <p className="ui-hint">{tc.loading}</p>;
  }
  const late = client.status.code === "late" || (client.status.over_limit && client.status.late_days > 0);
  return (
    <div className="cli-detail">
      <button type="button" className="ui-link" onClick={onBack}>
        <Icon name="back" size={18} />
        {tc.back}
      </button>
      {message && <Message tone="ok">{message}</Message>}
      {error && <Message tone="error">{error}</Message>}
      <div className="fin-box">
        <section className="ui-card fin-balance" aria-label={client.name}>
          <h2 style={{ marginBottom: 2 }}>{client.name}</h2>
          <span className="fin-sub fin-mono">{phoneLabel(client.phone)}</span>
          <p className="fin-balance__label" style={{ marginTop: 14 }}>
            {tc.owes}
          </p>
          <p className="fin-balance__total amt--in" style={{ color: client.balance > 0 ? "var(--hgm-positif)" : "var(--hgm-neutre)" }}>
            {grouped(client.balance)} <small>FCFA</small>
          </p>
          <div className="cli-badges">
            {late ? <span className="ui-badge ui-badge--warn">{tc.lateLong(client.status.late_days)}</span> : <StatusBadge status={client.status} />}
            {client.status.over_limit && late && <span className="ui-badge ui-badge--ko">{tc.statuses.over}</span>}
          </div>
          <p className="fin-note" style={{ padding: "8px 0 14px" }}>
            {[
              ...client.branches.map((b) => `${b.name} ${grouped(b.amount)}`),
              client.limit === null ? tc.noLimit : tc.limit(fcfa(client.limit)),
            ].join(" · ")}
          </p>
        </section>
        <div className="cli-side">
          {canCreate && (
            <div className="fin-actions">
              <button type="button" className="fin-action fin-action--out" onClick={() => onAction({ kind: "give", client })}>
                <Icon name="arrow_out" size={30} />
                {tc.give}
                <small>{tc.giveHint}</small>
              </button>
              <button
                type="button"
                className="fin-action fin-action--in"
                disabled={client.balance <= 0}
                onClick={() => onAction({ kind: "receive", client })}
              >
                <Icon name="arrow_in" size={30} />
                {tc.receive}
                <small>{tc.receiveHint}</small>
              </button>
            </div>
          )}
          <ContactButtons phone={client.phone} text={tc.whatsappText(client.name, fcfa(client.balance))} />
          {can(me, "credits", "modifier") && (
            <button type="button" className="ui-btn" onClick={() => onAction({ kind: "edit", client })}>
              <Icon name="edit" size={18} />
              {tc.edit}
            </button>
          )}
        </div>
      </div>
      {cancelling && (
        <ReasonForm
          title={tc.cancelOpTitle}
          help={tc.cancelOpHelp}
          confirmLabel={t.finance.cash.confirmCancel}
          danger
          busy={busy}
          onCancel={() => setCancelling(null)}
          onSubmit={async (reason) => {
            setBusy(true);
            try {
              setClient(await api.post<ClientDetail>(`/clients/operations/${cancelling}/annuler`, { reason }));
              setCancelling(null);
              setMessage(tc.opCancelled);
              onTouched();
              return null;
            } catch (err) {
              return err;
            } finally {
              setBusy(false);
            }
          }}
        />
      )}
      <section className="ui-card ui-card--pad" aria-labelledby="cli-ops">
        <h2 id="cli-ops">{tc.operations}</h2>
        {client.operations.length === 0 ? (
          <p className="fin-note">{tc.noOperation}</p>
        ) : (
          <ul className="fin-list">
            {client.operations.map((op) => {
              const tone = op.kind === "give" ? "out" : op.kind === "receive" ? "in" : "neutral";
              return (
                <li key={op.id} className={op.cancelled ? "is-cancelled" : undefined}>
                  <span className={`fin-dot amt--${tone}`}>
                    <Icon name={op.kind === "give" ? "arrow_out" : op.kind === "receive" ? "arrow_in" : "history"} size={18} />
                  </span>
                  <span className="fin-list__main">
                    <strong>
                      {op.kind === "give" ? tc.opGive : op.kind === "receive" ? tc.opReceive : tc.opCancel}
                      {op.mode ? ` · ${op.mode}` : ""} · {op.entity_name}
                    </strong>
                    <span className="fin-sub">
                      {[formatShort(op.created_at), op.created_by, op.due_date ? tc.due(formatDate(op.due_date)) : "", op.note ?? ""]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  <span className="fin-list__amount">
                    <span className={`amt amt--${tone}`}>
                      {op.kind === "give" ? "+ " : op.kind === "receive" ? "− " : ""}
                      {grouped(op.amount)}
                    </span>
                    {op.balance_after !== null && <span className="fin-sub fin-mono">{tc.balanceAfter(grouped(op.balance_after))}</span>}
                    {op.cancelled && <span className="ui-badge ui-badge--off ui-badge--sm">{t.finance.cash.cancelled}</span>}
                  </span>
                  {canCancel && op.kind !== "cancel" && !op.cancelled && (
                    <button type="button" className="ui-btn ui-btn--danger" onClick={() => setCancelling(op.id)}>
                      {tc.cancelOp}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}

function ClientForm({
  me,
  box,
  client,
  phone,
  onCancel,
  onSaved,
}: {
  me: Me;
  box: BoxReference | null;
  client?: ClientDetail;
  phone?: string;
  onCancel: () => void;
  onSaved: (client: ClientDetail, message: string) => void;
}) {
  const t = useT();
  const tc = t.finance.clients;
  const f = useFieldErrors();
  const [form, setForm] = useState({
    name: client?.name ?? "",
    phone: client ? phoneLabel(client.phone) : (phone ?? ""),
    address: client?.address ?? "",
    credit_limit: client?.credit_limit === null || client === undefined ? "" : String(client.credit_limit),
    note: client?.note ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));
  const entity = box?.code ?? me.entity?.code ?? null;

  async function save() {
    setBusy(true);
    setError(null);
    const limit = form.credit_limit.replace(/\D/g, "");
    try {
      const saved = client
        ? await api.patch<ClientDetail>(`/clients/${client.id}`, {
            name: form.name.trim(),
            phone: form.phone,
            address: form.address,
            note: form.note,
            ...(limit ? { credit_limit: Number(limit) } : { clear_credit_limit: true }),
          })
        : await api.post<ClientDetail>("/clients", {
            name: form.name.trim(),
            phone: form.phone,
            entity_code: entity ?? undefined,
            address: form.address.trim() || undefined,
            note: form.note.trim() || undefined,
            credit_limit: limit ? Number(limit) : undefined,
          });
      onSaved(saved, client ? tc.form.saved : tc.form.created(saved.name));
    } catch (err) {
      setBusy(false);
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    }
  }

  const field = (key: keyof typeof form, label: string, props: Record<string, unknown>, hint?: ReactNode, optional = false) => (
    <div className="ui-field">
      <label className="ui-field__label">
        <span>
          {label} {optional && <span className="ui-optional">{t.common.optional}</span>}
        </span>
        <input className="ui-input" {...props} {...f.field(key)} value={form[key]} onChange={(e) => set(key)(e.target.value)} />
      </label>
      {f.error(key)}
      {hint && <span className="ui-hint">{hint}</span>}
    </div>
  );

  return (
    <form className="ui-card ui-card--pad fin-flow ui-enter" noValidate onSubmit={f.submit(() => void save())} aria-label={client ? tc.edit : tc.newClient}>
      <FlowHead title={client ? tc.edit : tc.newClient} onBack={onCancel} />
      {error && <Message tone="error">{error}</Message>}
      {field("name", tc.form.name, { required: true, minLength: 2, maxLength: 120, autoComplete: "off" })}
      {field("phone", tc.form.phone, { required: true, minLength: 6, maxLength: 32, inputMode: "tel", autoComplete: "off" }, tc.form.phoneHint)}
      {field("credit_limit", tc.form.limit, { inputMode: "numeric", maxLength: 16 }, tc.form.limitHintNone, true)}
      {field("address", tc.form.address, { maxLength: 500 }, undefined, true)}
      {field("note", tc.form.note, { maxLength: 500 }, undefined, true)}
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy}>
        {busy ? t.common.saving : client ? t.common.save : tc.form.create}
      </button>
    </form>
  );
}

const DUE_OPTIONS = ["none", "7", "15", "30"] as const;
type Due = (typeof DUE_OPTIONS)[number];

function GiveFlow({ client, box, onCancel, onDone }: { client: ClientDetail; box: BoxReference; onCancel: () => void; onDone: (message: string) => void }) {
  const t = useT();
  const tc = t.finance.clients;
  const f = useFieldErrors();
  const [digits, setDigits] = useState("");
  const [due, setDue] = useState<Due>("7");
  const [note, setNote] = useState("");
  const [step, setStep] = useState<"form" | "confirm">("form");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const amount = Number(digits || "0");
  const after = client.balance + amount;
  const over = client.limit !== null && amount > 0 && after > client.limit;
  const dueDate = due === "none" ? null : addDays(todayIso(), Number(due));
  const overAlert = over ? (
    <p className="fin-alert fin-alert--danger" role="alert">
      <Icon name="alert" size={22} />
      {tc.overAlert(fcfa(after), fcfa(client.limit ?? 0))}
    </p>
  ) : null;

  async function validate() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<CreditResult>(`/clients/${client.id}/donner`, {
        entity_code: box.code,
        amount,
        due_date: dueDate ?? undefined,
        note: note.trim() || undefined,
      });
      onDone(result.over_limit ? tc.gaveOver : tc.gave);
    } catch (err) {
      setBusy(false);
      if (f.fromApi(err)) {
        setStep("form");
      } else {
        setError(errorMessage(t, err));
      }
    }
  }

  if (step === "confirm") {
    const lines: [string, ReactNode][] = [
      [tc.colClient, `${client.name} · ${phoneLabel(client.phone)}`],
      [tc.dueLabel, dueDate ? formatDate(dueDate) : tc.dueNone],
    ];
    if (note.trim()) {
      lines.push([t.finance.flow.note, note.trim()]);
    }
    return (
      <Confirm
        tone="out"
        kind={
          <>
            <Icon name="arrow_out" size={22} />
            {tc.iGive}
          </>
        }
        amount={amount}
        lines={lines}
        alert={overAlert}
        after={{ label: tc.owesAfter, before: client.balance, after, tone: "in", note: <span className="fin-sub">{tc.noCash}</span> }}
        busy={busy}
        error={error}
        onValidate={() => void validate()}
        onBack={() => setStep("form")}
      />
    );
  }

  return (
    <form
      className="fin-flow ui-enter"
      noValidate
      aria-label={tc.giveTitle(client.name)}
      onSubmit={f.submit(() => (amount > 0 ? setStep("confirm") : f.set("amount", t.finance.flow.amountRequired)))}
    >
      <FlowHead title={tc.giveTitle(client.name)} onBack={onCancel} />
      <AmountPad
        label={tc.iGive}
        value={digits}
        onChange={(value) => {
          setDigits(value);
          f.clear("amount");
        }}
        tone="out"
        fieldProps={f.field("amount")}
        error={f.error("amount")}
        hint={<span className="ui-hint">{tc.owes} : {fcfa(client.balance)}</span>}
      />
      {overAlert}
      <Chips
        legend={tc.dueLabel}
        options={DUE_OPTIONS.map((d) => ({ value: d, label: d === "none" ? tc.dueNone : tc.dueDays(Number(d)) }))}
        value={due}
        onChange={setDue}
      />
      <label className="ui-field">
        <span className="ui-field__label">
          {t.finance.flow.note} <span className="ui-optional">{t.common.optional}</span>
        </span>
        <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <p className="fin-note" style={{ textAlign: "center" }}>
        {tc.noCash}
      </p>
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block">
        {t.finance.flow.continue}
      </button>
    </form>
  );
}

function ReceiveFlow({ client, box, onCancel, onDone }: { client: ClientDetail; box: BoxReference; onCancel: () => void; onDone: (message: string) => void }) {
  const t = useT();
  const tc = t.finance.clients;
  const f = useFieldErrors();
  const [digits, setDigits] = useState("");
  const [mode, setMode] = useState(box.modes[0]?.code ?? "");
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<CreditResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const amount = Number(digits || "0");
  const body = { entity_code: box.code, amount, mode, note: note.trim() || undefined };

  async function check() {
    if (amount <= 0) {
      f.set("amount", t.finance.flow.amountRequired);
      return;
    }
    if (amount > client.balance) {
      f.set("amount", tc.tooMuch(fcfa(client.balance)));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.post<CreditResult>(`/clients/${client.id}/recevoir`, { ...body, dry_run: true }));
    } catch (err) {
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  async function validate() {
    setBusy(true);
    setError(null);
    try {
      await api.post<CreditResult>(`/clients/${client.id}/recevoir`, body);
      onDone(tc.gotPaid);
    } catch (err) {
      setBusy(false);
      if (f.fromApi(err)) {
        setPreview(null);
      } else {
        setError(errorMessage(t, err));
      }
    }
  }

  if (preview) {
    const after = client.balance - amount;
    const remainingLate = client.status.late_days > 0 && after > 0;
    return (
      <Confirm
        tone="in"
        kind={
          <>
            <Icon name="arrow_in" size={22} />
            {tc.receiveTitle(client.name)}
          </>
        }
        amount={amount}
        lines={[
          [t.finance.flow.paidWith, box.modes.find((m) => m.code === mode)?.name ?? mode],
          [tc.entersBox, `${t.finance.cash.myBox} · ${box.name}`],
        ]}
        extra={
          <section className="ui-card fin-confirm" aria-labelledby="cli-alloc">
            <h3 id="cli-alloc" style={{ margin: 0, fontSize: "1rem" }}>
              {tc.oldestFirst}
            </h3>
            <ul className="fin-list">
              {preview.allocations.map((a) => (
                <li key={a.op_id}>
                  <span className="fin-list__main">
                    <strong>{tc.saleOf(formatDate(a.created_on))}</strong>
                  </span>
                  <span className="amt">{grouped(a.applied)}</span>
                  <span className={a.remaining_after === 0 ? "amt--in" : "amt--transit"} style={{ fontWeight: 700, minWidth: 110, textAlign: "right" }}>
                    {a.remaining_after === 0 ? tc.settled : tc.remains(grouped(a.remaining_after))}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        }
        after={{
          label: tc.owesAfter,
          before: client.balance,
          after,
          tone: "in",
          note: remainingLate ? <span className="amt--transit" style={{ fontWeight: 700 }}>{tc.stillLate(client.status.late_days)}</span> : undefined,
        }}
        busy={busy}
        error={error}
        onValidate={() => void validate()}
        onBack={() => setPreview(null)}
      />
    );
  }

  return (
    <form className="fin-flow ui-enter" noValidate aria-label={tc.receiveTitle(client.name)} onSubmit={f.submit(() => void check())}>
      <FlowHead title={tc.receiveTitle(client.name)} onBack={onCancel} />
      {error && <Message tone="error">{error}</Message>}
      <AmountPad
        label={tc.iReceive}
        value={digits}
        onChange={(value) => {
          setDigits(value);
          f.clear("amount");
        }}
        tone="in"
        fieldProps={f.field("amount")}
        error={f.error("amount")}
        hint={<span className="ui-hint">{tc.owes} : {fcfa(client.balance)}</span>}
      />
      <Chips legend={t.finance.flow.paidWith} options={box.modes.map((m) => ({ value: m.code, label: m.name }))} value={mode} onChange={setMode} />
      <label className="ui-field">
        <span className="ui-field__label">
          {t.finance.flow.note} <span className="ui-optional">{t.common.optional}</span>
        </span>
        <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy}>
        {t.finance.flow.continue}
      </button>
    </form>
  );
}
