import { useState, type ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { fcfa, formatRate, formatShort, grouped, parseForeign, toReference } from "../../lib/money";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { Me } from "../auth/types";
import { AmountPad, Chips, Line } from "./parts";
import type { BoxReference, Direction, MovementResult, Transfer } from "./types";

/** En-tête d'un parcours : bouton retour et titre. */
export function FlowHead({ title, onBack }: { title: string; onBack: () => void }) {
  const t = useT();
  return (
    <div className="fin-flow__head">
      <button type="button" className="fin-back" aria-label={t.finance.flow.back} onClick={onBack}>
        <Icon name="back" size={24} />
      </button>
      <h2>{title}</h2>
    </div>
  );
}

/** Écran de confirmation (ERG-06) : qui, combien, comment, solde après. */
export function Confirm({
  tone,
  kind,
  amount,
  lines,
  after,
  alert,
  extra,
  busy,
  error,
  validateLabel,
  onValidate,
  onBack,
}: {
  tone: "in" | "out" | "neutral";
  kind: ReactNode;
  amount: number;
  lines: [string, ReactNode][];
  after?: { label: string; before: number; after: number; note?: ReactNode; tone?: "in" | "out" };
  alert?: ReactNode;
  extra?: ReactNode;
  busy: boolean;
  error: string | null;
  validateLabel?: string;
  onValidate: () => void;
  onBack: () => void;
}) {
  const tf = useT().finance.flow;
  const color = tone === "in" ? "amt--in" : tone === "out" ? "amt--out" : "amt--brand";
  return (
    <div className="fin-flow ui-enter">
      <FlowHead title={tf.checkTitle} onBack={onBack} />
      {error && <Message tone="error">{error}</Message>}
      {alert}
      <section className="ui-card fin-confirm">
        <div className={`fin-confirm__kind ${color}`}>{kind}</div>
        <p className={`fin-confirm__amount ${color}`}>
          {grouped(amount)} <small style={{ fontSize: "1.25rem" }}>FCFA</small>
        </p>
        {lines.map(([label, value]) => (
          <Line key={label} label={label}>
            {value}
          </Line>
        ))}
      </section>
      {extra}
      {after && (
        <section className="fin-after" aria-label={after.label}>
          <span className="fin-note">{after.label}</span>
          <div className="fin-after__row">
            <s>{grouped(after.before)}</s>
            <span aria-hidden="true">→</span>
            <strong className={after.tone ? `amt--${after.tone}` : undefined}>{fcfa(after.after)}</strong>
          </div>
          {after.note}
        </section>
      )}
      <button type="button" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy} onClick={onValidate}>
        <Icon name="check" size={22} />
        {busy ? tf.validating : (validateLabel ?? tf.validate)}
      </button>
      <button type="button" className="ui-btn ui-btn--block" disabled={busy} onClick={onBack}>
        {tf.correct}
      </button>
      <p className="fin-note" style={{ textAlign: "center" }}>
        {tf.afterNote}
      </p>
    </div>
  );
}

/** Entrée ou sortie en 3 gestes (ERG-01) : le sens, le montant, valider. */
export function MovementFlow({
  me,
  reference,
  initialDirection,
  onCancel,
  onDone,
}: {
  me: Me;
  reference: BoxReference;
  initialDirection: Direction;
  onCancel: () => void;
  onDone: (message: string) => void;
}) {
  const t = useT();
  const tf = t.finance.flow;
  const f = useFieldErrors();
  const [direction, setDirection] = useState<Direction>(initialDirection);
  const [digits, setDigits] = useState("");
  const [mode, setMode] = useState(reference.modes[0]?.code ?? "");
  const categories = reference.categories.filter((c) => c.direction === direction);
  const [categoryByDirection, setCategoryByDirection] = useState<Record<Direction, string>>({
    in: reference.categories.find((c) => c.direction === "in")?.id ?? "",
    out: reference.categories.find((c) => c.direction === "out")?.id ?? "",
  });
  const category = categoryByDirection[direction];
  const [details, setDetails] = useState(false);
  const [note, setNote] = useState("");
  const [party, setParty] = useState("");
  const [currency, setCurrency] = useState("");
  const [foreign, setForeign] = useState("");
  const [step, setStep] = useState<"form" | "confirm">("form");
  const [openedAt, setOpenedAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chosenCurrency = reference.currencies.find((c) => c.code === currency) ?? null;
  const foreignMinor = chosenCurrency ? parseForeign(foreign, chosenCurrency.decimals) : null;
  const amount =
    chosenCurrency && chosenCurrency.rate && foreignMinor
      ? toReference(foreignMinor, chosenCurrency.decimals, chosenCurrency.rate)
      : chosenCurrency
        ? 0
        : Number(digits || "0");
  const modeInfo = reference.modes.find((m) => m.code === mode);
  const balance = modeInfo?.balance ?? 0;
  const tone = direction === "in" ? "in" : "out";
  const categoryName = categories.find((c) => c.id === category)?.name ?? tf.noCategory;

  function next() {
    if (amount <= 0) {
      f.set(chosenCurrency ? "foreign_amount" : "amount", chosenCurrency && !chosenCurrency.rate ? tf.noRate : tf.amountRequired);
      return;
    }
    if (direction === "out" && amount > balance) {
      f.set("amount", tf.notEnough(fcfa(Math.max(balance, 0))));
      return;
    }
    setError(null);
    setOpenedAt(new Date().toISOString());
    setStep("confirm");
  }

  async function validate() {
    setBusy(true);
    setError(null);
    try {
      await api.post<MovementResult>(`/caisses/${encodeURIComponent(reference.code)}/mouvements`, {
        direction,
        mode,
        amount: chosenCurrency ? undefined : amount,
        currency_code: chosenCurrency?.code,
        foreign_amount: chosenCurrency ? foreignMinor : undefined,
        category_id: category || undefined,
        note: note.trim() || undefined,
        party: party.trim() || undefined,
      });
      onDone(tf.saved);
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
      [tf.paidWith, modeInfo?.name ?? mode],
      [tf.forWhat, categoryName],
    ];
    if (chosenCurrency && foreignMinor) {
      lines.push([tf.currency, `${foreign} ${chosenCurrency.code} · ${tf.rate(chosenCurrency.code, formatRate(chosenCurrency.rate))}`]);
    }
    if (note.trim()) {
      lines.push([tf.note, note.trim()]);
    }
    if (party.trim()) {
      lines.push([tf.party, party.trim()]);
    }
    lines.push([tf.who, tf.when(me.full_name, formatShort(openedAt))]);
    return (
      <Confirm
        tone={tone}
        kind={
          <>
            <Icon name={direction === "in" ? "arrow_in" : "arrow_out"} size={22} />
            {direction === "in" ? t.finance.cash.entry : t.finance.cash.exit}
          </>
        }
        amount={amount}
        lines={lines}
        after={{ label: tf.boxAfter(modeInfo?.name ?? mode), before: balance, after: direction === "in" ? balance + amount : balance - amount }}
        busy={busy}
        error={error}
        onValidate={() => void validate()}
        onBack={() => setStep("form")}
      />
    );
  }

  return (
    <form className="fin-flow ui-enter" noValidate onSubmit={f.submit(next)} aria-label={direction === "in" ? tf.newEntry : tf.newExit}>
      <FlowHead title={direction === "in" ? tf.newEntry : tf.newExit} onBack={onCancel} />
      <fieldset className="fin-seg fin-seg--dir">
        <legend className="sr-only">{tf.direction}</legend>
        <button type="button" aria-pressed={direction === "in"} onClick={() => setDirection("in")}>
          <Icon name="arrow_in" size={20} />
          {t.finance.cash.entry}
        </button>
        <button type="button" aria-pressed={direction === "out"} onClick={() => setDirection("out")}>
          <Icon name="arrow_out" size={20} />
          {t.finance.cash.exit}
        </button>
      </fieldset>
      {chosenCurrency ? (
        <div className="ui-field">
          <label className="ui-field__label">
            {tf.amount} ({chosenCurrency.code})
            <input
              className="ui-input fin-mono"
              inputMode="decimal"
              autoComplete="off"
              required
              {...f.field("foreign_amount")}
              value={foreign}
              onChange={(e) => setForeign(e.target.value)}
            />
          </label>
          {f.error("foreign_amount")}
          <span className="ui-hint">
            {chosenCurrency.rate
              ? `${tf.rate(chosenCurrency.code, formatRate(chosenCurrency.rate))} ${chosenCurrency.stale ? tf.staleRate : ""}`
              : tf.noRate}
            {amount > 0 && ` · ${tf.converted(fcfa(amount))}`}
          </span>
        </div>
      ) : (
        <AmountPad
          label={tf.amount}
          value={digits}
          onChange={(value) => {
            setDigits(value);
            f.clear("amount");
          }}
          tone={tone}
          fieldProps={f.field("amount")}
          error={f.error("amount")}
          hint={direction === "out" ? <span className="ui-hint">{tf.available(fcfa(Math.max(balance, 0)))}</span> : undefined}
        />
      )}
      <Chips
        legend={tf.paidWith}
        options={reference.modes.map((m) => ({ value: m.code, label: m.name }))}
        value={mode}
        onChange={(value) => {
          setMode(value);
          f.clear("amount");
          f.clear("mode");
        }}
      />
      {f.error("mode")}
      {categories.length > 0 && (
        <Chips
          legend={tf.forWhat}
          tone={tone}
          options={categories.map((c) => ({ value: c.id, label: c.name }))}
          value={category}
          onChange={(value) => setCategoryByDirection((current) => ({ ...current, [direction]: value }))}
        />
      )}
      <button type="button" className="fin-more" aria-expanded={details} onClick={() => setDetails((d) => !d)}>
        {details ? tf.less : tf.more}
      </button>
      {details && (
        <div className="ui-form" style={{ gap: 12 }}>
          <label className="ui-field">
            <span className="ui-field__label">
              {tf.note} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <label className="ui-field">
            <span className="ui-field__label">
              {tf.party} <span className="ui-optional">{t.common.optional}</span>
            </span>
            <input className="ui-input" maxLength={120} value={party} onChange={(e) => setParty(e.target.value)} />
          </label>
          {reference.currencies.length > 0 && (
            <div className="ui-field">
              <label className="ui-field__label">
                {tf.currency}
                <select
                  className="ui-input"
                  {...f.field("currency_code")}
                  value={currency}
                  onChange={(e) => {
                    setCurrency(e.target.value);
                    setForeign("");
                  }}
                >
                  <option value="">{reference.reference_currency} (FCFA)</option>
                  {reference.currencies.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </select>
              </label>
              {f.error("currency_code")}
            </div>
          )}
        </div>
      )}
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block">
        {tf.continue}
      </button>
    </form>
  );
}

type Target = "parent" | "other" | "mode";

/** Verser à la boutique mère, envoyer à une autre entité, ou changer de mode dans sa caisse. */
export function TransferFlow({
  reference,
  modeOnly,
  onCancel,
  onDone,
}: {
  reference: BoxReference;
  modeOnly: boolean;
  onCancel: () => void;
  onDone: (message: string) => void;
}) {
  const t = useT();
  const tf = t.finance.flow;
  const f = useFieldErrors();
  const parents = reference.destinations.filter((d) => d.relation === "parent");
  const parent = parents.at(-1) ?? null; // le plus proche : le dernier de la lignée
  const others = reference.destinations.filter((d) => d !== parent);
  const targets: { key: Target; label: string }[] = [
    ...(parent ? [{ key: "parent" as const, label: tf.toParent }] : []),
    ...(others.length ? [{ key: "other" as const, label: tf.toOther }] : []),
    ...(reference.modes.length > 1 ? [{ key: "mode" as const, label: tf.toMode }] : []),
  ];
  const [target, setTarget] = useState<Target>(modeOnly ? "mode" : (targets[0]?.key ?? "mode"));
  const [fromMode, setFromMode] = useState(
    reference.modes.toSorted((a, b) => b.balance - a.balance)[0]?.code ?? reference.modes[0]?.code ?? "",
  );
  const [toMode, setToMode] = useState("");
  const [other, setOther] = useState("");
  const [digits, setDigits] = useState("");
  const [note, setNote] = useState("");
  const [step, setStep] = useState<"form" | "confirm">("form");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const from = reference.modes.find((m) => m.code === fromMode);
  const balance = from?.balance ?? 0;
  const amount = Number(digits || "0");
  const toModes = reference.modes.filter((m) => m.code !== fromMode);
  const destination =
    target === "parent" ? parent : target === "other" ? (others.find((d) => d.code === other) ?? null) : null;

  function next() {
    if (target === "other" && !destination) {
      f.set("to_code", tf.chooseEntity);
      return;
    }
    if (target === "mode" && !toModes.some((m) => m.code === toMode)) {
      f.set("to_mode", t.forms.choose);
      return;
    }
    if (amount <= 0) {
      f.set("amount", tf.amountRequired);
      return;
    }
    if (amount > balance) {
      f.set("amount", tf.notEnough(fcfa(Math.max(balance, 0))));
      return;
    }
    setStep("confirm");
  }

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await api.post<Transfer>(`/caisses/${encodeURIComponent(reference.code)}/transferts`, {
        to_code: target === "mode" ? reference.code : destination?.code,
        from_mode: fromMode,
        to_mode: target === "mode" ? toMode : undefined,
        amount,
        note: note.trim() || undefined,
      });
      onDone(target === "mode" ? tf.modeChanged : tf.sentOk);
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
    const toLabel =
      target === "mode"
        ? (reference.modes.find((m) => m.code === toMode)?.name ?? toMode)
        : `${destination?.name ?? ""} · ${from?.name ?? ""}`;
    const lines: [string, ReactNode][] = [
      [tf.fromLabel, `${reference.name} · ${from?.name ?? ""}`],
      [tf.toLabel, toLabel],
    ];
    if (note.trim()) {
      lines.push([tf.note, note.trim()]);
    }
    return (
      <Confirm
        tone="neutral"
        kind={
          <>
            <Icon name={target === "mode" ? "swap" : "send"} size={22} />
            {target === "mode" ? tf.toMode : tf.sendTitle}
          </>
        }
        amount={amount}
        lines={lines}
        after={{ label: tf.boxAfter(from?.name ?? ""), before: balance, after: balance - amount }}
        alert={
          target !== "mode" ? (
            <p className="fin-alert fin-alert--warn">
              <Icon name="clock" size={22} />
              {tf.transitNote}
            </p>
          ) : undefined
        }
        busy={busy}
        error={error}
        validateLabel={target === "mode" ? undefined : tf.send}
        onValidate={() => void send()}
        onBack={() => setStep("form")}
      />
    );
  }

  return (
    <form className="fin-flow ui-enter" noValidate onSubmit={f.submit(next)} aria-label={tf.sendTitle}>
      <FlowHead title={target === "mode" ? tf.toMode : tf.sendTitle} onBack={onCancel} />
      {targets.length > 1 && (
        <fieldset className="fin-seg">
          <legend className="sr-only">{tf.toLabel}</legend>
          {targets.map((item) => (
            <button key={item.key} type="button" aria-pressed={target === item.key} onClick={() => setTarget(item.key)}>
              {item.label}
            </button>
          ))}
        </fieldset>
      )}
      <Chips
        legend={tf.fromLabel}
        options={reference.modes.map((m) => ({ value: m.code, label: `${m.name} · ${grouped(m.balance)}` }))}
        value={fromMode}
        onChange={(value) => {
          setFromMode(value);
          f.clear("amount");
          f.clear("from_mode");
        }}
      />
      {f.error("from_mode")}
      {target === "parent" && parent && (
        <div className="ui-card fin-balance" style={{ paddingBottom: 14 }}>
          <p className="fin-balance__label">{tf.toLabel}</p>
          <strong style={{ fontSize: "1.125rem" }}>
            {parent.name} · {from?.name}
          </strong>
          <span className="fin-sub fin-mono">{parent.code}</span>
        </div>
      )}
      {target === "other" && (
        <div className="ui-field">
          <label className="ui-field__label">
            {tf.toLabel}
            <select className="ui-input" required {...f.field("to_code")} value={other} onChange={(e) => setOther(e.target.value)}>
              <option value="" disabled>
                {tf.chooseEntity}
              </option>
              {others.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.name} · {d.code} ({tf.relation[d.relation]})
                </option>
              ))}
            </select>
          </label>
          {f.error("to_code")}
        </div>
      )}
      {target === "mode" && (
        <>
          <Chips
            legend={tf.toModeLabel}
            options={toModes.map((m) => ({ value: m.code, label: m.name }))}
            value={toMode}
            onChange={(value) => {
              setToMode(value);
              f.clear("to_mode");
            }}
          />
          {f.error("to_mode")}
        </>
      )}
      <AmountPad
        label={tf.amount}
        value={digits}
        onChange={(value) => {
          setDigits(value);
          f.clear("amount");
        }}
        tone="neutral"
        fieldProps={f.field("amount")}
        error={f.error("amount")}
        hint={<span className="ui-hint">{tf.available(fcfa(Math.max(balance, 0)))}</span>}
      />
      <label className="ui-field">
        <span className="ui-field__label">
          {tf.note} <span className="ui-optional">{t.common.optional}</span>
        </span>
        <input className="ui-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      {target !== "mode" && (
        <p className="fin-alert fin-alert--warn">
          <Icon name="clock" size={22} />
          {tf.transitNote}
        </p>
      )}
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block">
        {tf.continue}
      </button>
    </form>
  );
}
