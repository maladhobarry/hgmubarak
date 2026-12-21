import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { fcfa, formatDate, formatShort, grouped } from "../../lib/money";
import { can } from "../../lib/rights";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { Me } from "../auth/types";
import { Confirm, FlowHead } from "../cash/Flows";
import { AmountPad, Chips } from "../cash/parts";
import type { BoxReference, Person, PersonDetail, PersonKind, PersonResult } from "../cash/types";
import { ReasonForm } from "../organisation/EntityForms";
import { phoneLabel } from "./ClientsPage";

type Op = Exclude<PersonKind, "cancel">;
type View = { kind: "list" } | { kind: "new" } | { kind: "detail"; id: string } | { kind: "op"; person: PersonDetail; op: Op };
type Props = { me: Me; box: BoxReference | null; onTouched: () => void };

/** Sens de chaque opération dans la caisse : prêter et rembourser font sortir l'argent. */
const OUT: Record<Op, boolean> = { lend: true, repay: true, borrow: false, receive: false };

export function PersonsTab({ me, box, onTouched }: Props) {
  const [view, setView] = useState<View>({ kind: "list" });
  const [notice, setNotice] = useState<string | null>(null);
  const open = (id: string, message: string | null = null) => {
    setNotice(message);
    setView({ kind: "detail", id });
  };

  if (view.kind === "new") {
    return <PersonForm box={box} onCancel={() => setView({ kind: "list" })} onSaved={(p, m) => open(p.id, m)} />;
  }
  if (view.kind === "op" && box) {
    return (
      <PersonOpFlow
        person={view.person}
        op={view.op}
        box={box}
        onCancel={() => open(view.person.id)}
        onDone={(m) => {
          onTouched();
          open(view.person.id, m);
        }}
      />
    );
  }
  if (view.kind === "detail") {
    return (
      <PersonView
        me={me}
        box={box}
        id={view.id}
        notice={notice}
        onBack={() => setView({ kind: "list" })}
        onOp={(person, op) => setView({ kind: "op", person, op })}
        onTouched={onTouched}
      />
    );
  }
  return <PersonList me={me} onOpen={(id) => open(id)} onNew={() => setView({ kind: "new" })} />;
}

function balanceText(t: ReturnType<typeof useT>, balance: number): { label: string; tone: string } {
  const tp = t.finance.persons;
  if (balance > 0) {
    return { label: tp.heOwes, tone: "amt--in" };
  }
  if (balance < 0) {
    return { label: tp.iOwe, tone: "amt--out" };
  }
  return { label: tp.even, tone: "amt--neutral" };
}

function PersonList({ me, onOpen, onNew }: { me: Me; onOpen: (id: string) => void; onNew: () => void }) {
  const t = useT();
  const tp = t.finance.persons;
  const [q, setQ] = useState("");
  const [people, setPeople] = useState<Person[] | null>(null);

  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      api
        .get<Person[]>(`/particuliers${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`)
        .then((rows) => alive && setPeople(rows))
        .catch(() => alive && setPeople([]));
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [q]);

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="per-list">
      <div className="fin-head">
        <h2 id="per-list">{t.finance.clients.tabPersons}</h2>
        {can(me, "credits", "creer") && (
          <button type="button" className="ui-btn ui-btn--primary" onClick={onNew}>
            <Icon name="plus" size={20} />
            {tp.newPerson}
          </button>
        )}
      </div>
      <label className="ui-field" style={{ maxWidth: 420 }}>
        <span className="ui-field__label">{t.finance.clients.search}</span>
        <input className="ui-input" type="search" maxLength={120} value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {people && people.length === 0 && <Message tone="info">{tp.none}</Message>}
      {people && people.length > 0 && (
        <div className="fin-scroll">
          <table className="fin-table" style={{ minWidth: 620 }}>
            <thead>
              <tr>
                <th scope="col">{tp.colName}</th>
                <th scope="col">{tp.form.relation}</th>
                <th scope="col" className="num">
                  {tp.colBalance}
                </th>
                <th scope="col">{tp.colDue}</th>
              </tr>
            </thead>
            <tbody>
              {people.map((p) => {
                const b = balanceText(t, p.balance);
                return (
                  <tr key={p.id}>
                    <td>
                      <button type="button" className="fin-row-button" onClick={() => onOpen(p.id)}>
                        {p.name}
                        <span className="fin-sub fin-mono">{phoneLabel(p.phone)}</span>
                      </button>
                    </td>
                    <td>{p.relation ?? "—"}</td>
                    <td className={`num amt ${b.tone}`} style={{ fontWeight: 700 }}>
                      <span className="fin-sub" style={{ marginRight: 8 }}>
                        {b.label}
                      </span>
                      {grouped(Math.abs(p.balance))}
                    </td>
                    <td className="fin-mono">{p.due_date ? formatDate(p.due_date) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function PersonView({
  me,
  box,
  id,
  notice,
  onBack,
  onOp,
  onTouched,
}: {
  me: Me;
  box: BoxReference | null;
  id: string;
  notice: string | null;
  onBack: () => void;
  onOp: (person: PersonDetail, op: Op) => void;
  onTouched: () => void;
}) {
  const t = useT();
  const tp = t.finance.persons;
  const [person, setPerson] = useState<PersonDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState(notice);
  const [cancelling, setCancelling] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setPerson(await api.get<PersonDetail>(`/particuliers/${id}`));
    } catch (err) {
      setError(errorMessage(t, err));
    }
  }, [id, t]);

  // Synchronisation avec le serveur à l'ouverture de la fiche.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  if (!person) {
    return error ? <Message tone="error">{error}</Message> : <p className="ui-hint">{t.common.loading}</p>;
  }
  const b = balanceText(t, person.balance);
  const writable = can(me, "credits", "creer") && box?.is_active;
  const actions: { op: Op; label: string; out: boolean; disabled: boolean }[] = [
    { op: "lend", label: tp.lend, out: true, disabled: false },
    { op: "borrow", label: tp.borrow, out: false, disabled: false },
    { op: "receive", label: tp.receive, out: false, disabled: person.balance <= 0 },
    { op: "repay", label: tp.repay, out: true, disabled: person.balance >= 0 },
  ];
  return (
    <div className="cli-detail">
      <button type="button" className="ui-link" onClick={onBack}>
        <Icon name="back" size={18} />
        {tp.back}
      </button>
      {message && <Message tone="ok">{message}</Message>}
      <div className="fin-box">
        <section className="ui-card fin-balance" aria-label={person.name}>
          <h2 style={{ marginBottom: 2 }}>{person.name}</h2>
          <span className="fin-sub">{[person.relation, phoneLabel(person.phone)].filter(Boolean).join(" · ")}</span>
          <p className="fin-balance__label" style={{ marginTop: 14 }}>
            {b.label}
          </p>
          <p className={`fin-balance__total ${b.tone}`} style={{ color: "inherit" }}>
            <span className={b.tone}>
              {grouped(Math.abs(person.balance))} <small>FCFA</small>
            </span>
          </p>
          <p className="fin-note" style={{ paddingBottom: 14 }}>
            {person.due_date && person.due_in !== null ? tp.dueOn(formatDate(person.due_date), person.due_in) : " "}
          </p>
        </section>
        {writable && (
          <div className="cli-side">
            <div className="fin-actions">
              {actions.map((a) => (
                <button
                  key={a.op}
                  type="button"
                  className={`fin-action ${a.out ? "fin-action--ghost-out" : "fin-action--ghost-in"}`}
                  disabled={a.disabled}
                  onClick={() => onOp(person, a.op)}
                >
                  <Icon name={a.out ? "arrow_out" : "arrow_in"} size={26} />
                  {a.label}
                </button>
              ))}
            </div>
            <p className="fin-note">{tp.throughBox}</p>
          </div>
        )}
      </div>
      {cancelling && (
        <ReasonForm
          title={t.finance.clients.cancelOpTitle}
          help={t.finance.clients.cancelOpHelp}
          confirmLabel={t.finance.cash.confirmCancel}
          danger
          busy={busy}
          onCancel={() => setCancelling(null)}
          onSubmit={async (reason) => {
            setBusy(true);
            try {
              setPerson(await api.post<PersonDetail>(`/particuliers/operations/${cancelling}/annuler`, { reason }));
              setCancelling(null);
              setMessage(t.finance.clients.opCancelled);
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
      <section className="ui-card ui-card--pad" aria-labelledby="per-ops">
        <h2 id="per-ops">{tp.history}</h2>
        {person.operations.length === 0 ? (
          <p className="fin-note">{t.finance.clients.noOperation}</p>
        ) : (
          <ul className="fin-list">
            {person.operations.map((op) => {
              const out = op.kind !== "cancel" && OUT[op.kind];
              const tone = op.kind === "cancel" ? "neutral" : out ? "out" : "in";
              return (
                <li key={op.id} className={op.cancelled ? "is-cancelled" : undefined}>
                  <span className={`fin-dot amt--${tone}`}>
                    <Icon name={op.kind === "cancel" ? "history" : out ? "arrow_out" : "arrow_in"} size={18} />
                  </span>
                  <span className="fin-list__main">
                    <strong>
                      {op.kind === "cancel" ? t.finance.clients.opCancel : tp[op.kind]}
                      {op.mode ? ` · ${op.mode}` : ""}
                    </strong>
                    <span className="fin-sub">
                      {[formatShort(op.created_at), op.created_by, op.due_date ? t.finance.clients.due(formatDate(op.due_date)) : "", op.note ?? ""]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  <span className="fin-list__amount">
                    <span className={`amt amt--${tone}`}>{grouped(op.amount)}</span>
                    {op.cancelled && <span className="ui-badge ui-badge--off ui-badge--sm">{t.finance.cash.cancelled}</span>}
                  </span>
                  {can(me, "credits", "supprimer") && op.kind !== "cancel" && !op.cancelled && (
                    <button type="button" className="ui-btn ui-btn--danger" onClick={() => setCancelling(op.id)}>
                      {t.finance.clients.cancelOp}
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

function PersonForm({ box, onCancel, onSaved }: { box: BoxReference | null; onCancel: () => void; onSaved: (p: PersonDetail, m: string) => void }) {
  const t = useT();
  const tp = t.finance.persons;
  const f = useFieldErrors();
  const [form, setForm] = useState({ name: "", phone: "", relation: "", note: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const person = await api.post<PersonDetail>("/particuliers", {
        name: form.name.trim(),
        phone: form.phone.trim() || undefined,
        relation: form.relation.trim() || undefined,
        note: form.note.trim() || undefined,
        entity_code: box?.code,
      });
      onSaved(person, tp.form.created(person.name));
    } catch (err) {
      setBusy(false);
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    }
  }

  const field = (key: keyof typeof form, label: string, props: Record<string, unknown>, hint?: ReactNode, optional = true) => (
    <div className="ui-field">
      <label className="ui-field__label">
        <span>
          {label} {optional && <span className="ui-optional">{t.common.optional}</span>}
        </span>
        <input className="ui-input" {...props} {...f.field(key)} value={form[key]} onChange={(e) => setForm((c) => ({ ...c, [key]: e.target.value }))} />
      </label>
      {f.error(key)}
      {hint && <span className="ui-hint">{hint}</span>}
    </div>
  );

  return (
    <form className="ui-card ui-card--pad fin-flow ui-enter" noValidate onSubmit={f.submit(() => void save())} aria-label={tp.newPerson}>
      <FlowHead title={tp.newPerson} onBack={onCancel} />
      {error && <Message tone="error">{error}</Message>}
      {field("name", tp.form.name, { required: true, minLength: 2, maxLength: 120, autoComplete: "off" }, undefined, false)}
      {field("phone", tp.form.phone, { maxLength: 32, inputMode: "tel", autoComplete: "off" })}
      {field("relation", tp.form.relation, { maxLength: 60 }, tp.form.relationHint)}
      {field("note", tp.form.note, { maxLength: 500 })}
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy}>
        {busy ? t.common.saving : tp.form.create}
      </button>
    </form>
  );
}

function PersonOpFlow({
  person,
  op,
  box,
  onCancel,
  onDone,
}: {
  person: PersonDetail;
  op: Op;
  box: BoxReference;
  onCancel: () => void;
  onDone: (message: string) => void;
}) {
  const t = useT();
  const tp = t.finance.persons;
  const tf = t.finance.flow;
  const f = useFieldErrors();
  const [digits, setDigits] = useState("");
  const [mode, setMode] = useState(box.modes[0]?.code ?? "");
  const [due, setDue] = useState("");
  const [note, setNote] = useState("");
  const [step, setStep] = useState<"form" | "confirm">("form");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const amount = Number(digits || "0");
  const out = OUT[op];
  const modeInfo = box.modes.find((m) => m.code === mode);
  const balance = modeInfo?.balance ?? 0;
  const limit = op === "receive" ? person.balance : op === "repay" ? -person.balance : null;
  const newBalance = person.balance + (op === "lend" || op === "repay" ? amount : -amount);

  function next() {
    if (amount <= 0) {
      f.set("amount", tf.amountRequired);
      return;
    }
    if (limit !== null && amount > limit) {
      f.set("amount", op === "receive" ? t.finance.clients.tooMuch(fcfa(limit)) : tf.notEnough(fcfa(limit)));
      return;
    }
    if (out && amount > balance) {
      f.set("amount", tf.notEnough(fcfa(Math.max(balance, 0))));
      return;
    }
    setStep("confirm");
  }

  async function validate() {
    setBusy(true);
    setError(null);
    try {
      await api.post<PersonResult>(`/particuliers/${person.id}/operations`, {
        kind: op,
        entity_code: box.code,
        amount,
        mode,
        due_date: due || undefined,
        note: note.trim() || undefined,
      });
      onDone(tp.opSaved);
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
    const b = balanceText(t, newBalance);
    const lines: [string, ReactNode][] = [
      [tp.colName, person.name],
      [tf.paidWith, modeInfo?.name ?? mode],
    ];
    if (due) {
      lines.push([tp.dueLabel, formatDate(due)]);
    }
    if (note.trim()) {
      lines.push([tf.note, note.trim()]);
    }
    lines.push([b.label, <span key="b" className={`amt ${b.tone}`}>{fcfa(Math.abs(newBalance))}</span>]);
    return (
      <Confirm
        tone={out ? "out" : "in"}
        kind={
          <>
            <Icon name={out ? "arrow_out" : "arrow_in"} size={22} />
            {tp[op]}
          </>
        }
        amount={amount}
        lines={lines}
        after={{ label: tf.boxAfter(modeInfo?.name ?? mode), before: balance, after: out ? balance - amount : balance + amount }}
        busy={busy}
        error={error}
        onValidate={() => void validate()}
        onBack={() => setStep("form")}
      />
    );
  }

  return (
    <form className="fin-flow ui-enter" noValidate aria-label={tp[op]} onSubmit={f.submit(next)}>
      <FlowHead title={`${tp[op]} · ${person.name}`} onBack={onCancel} />
      <AmountPad
        label={tf.amount}
        value={digits}
        onChange={(value) => {
          setDigits(value);
          f.clear("amount");
        }}
        tone={out ? "out" : "in"}
        fieldProps={f.field("amount")}
        error={f.error("amount")}
        hint={out ? <span className="ui-hint">{tf.available(fcfa(Math.max(balance, 0)))}</span> : undefined}
      />
      <Chips legend={tf.paidWith} options={box.modes.map((m) => ({ value: m.code, label: m.name }))} value={mode} onChange={setMode} />
      {(op === "lend" || op === "borrow") && (
        <label className="ui-field">
          <span className="ui-field__label">
            {tp.dueLabel} <span className="ui-optional">{t.common.optional}</span>
          </span>
          <input className="ui-input" type="date" {...f.field("due_date")} value={due} onChange={(e) => setDue(e.target.value)} />
          {f.error("due_date")}
        </label>
      )}
      <label className="ui-field">
        <span className="ui-field__label">
          {tf.note} <span className="ui-optional">{t.common.optional}</span>
        </span>
        <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block">
        {tf.continue}
      </button>
    </form>
  );
}
