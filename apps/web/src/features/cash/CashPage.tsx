import { useCallback, useEffect, useState } from "react";
import { EntityPicker } from "../../components/EntityPicker";
import { Icon, type IconName } from "../../components/Icon";
import { Message, PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api, API_URL, errorMessage } from "../../lib/api";
import { fcfa, formatShort, grouped } from "../../lib/money";
import { can } from "../../lib/rights";
import type { Me } from "../auth/types";
import { ReasonForm } from "../organisation/EntityForms";
import { MovementFlow, TransferFlow } from "./Flows";
import { asEntities, useBoxes } from "./parts";
import type { Balances, BoxReference, ModeKind, Movement, MovementPage, MovementType, Transfer } from "./types";

export const MODE_ICON: Record<ModeKind, IconName> = {
  cash: "cash",
  mobile: "phone",
  bank: "societe_mere",
  cheque: "edit",
  other: "cash",
};

type Flow = { type: "move"; direction: "in" | "out" } | { type: "send"; mode: boolean } | null;

/** Caisses (CAI) : ma caisse et ses gros boutons, la vue d'ensemble, le transit, l'historique. */
export function CashPage({ me }: { me: Me }) {
  const t = useT();
  const tc = t.finance.cash;
  const { balances, boxes, fallback, reload } = useBoxes(me.entity?.code ?? null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [reference, setReference] = useState<BoxReference | null>(null);
  const [flow, setFlow] = useState<Flow>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const code = chosen ?? fallback?.code ?? null;
  const canCreate = can(me, "caisses", "creer");

  const loadReference = useCallback(async () => {
    if (!code) {
      return;
    }
    try {
      setReference(await api.get<BoxReference>(`/caisses/${encodeURIComponent(code)}/reference`));
    } catch (err) {
      setError(errorMessage(t, err));
    }
  }, [code, t]);

  // Synchronisation avec le serveur quand la caisse choisie change.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void loadReference();
  }, [loadReference]);

  const refresh = useCallback(
    (message: string | null) => {
      setFlow(null);
      setNotice(message);
      setError(null);
      setVersion((v) => v + 1);
      void reload();
      void loadReference();
    },
    [reload, loadReference],
  );

  if (!balances) {
    return <p className="ui-hint">{tc.loading}</p>;
  }
  if (!code || !reference) {
    return (
      <div className="ui-page fin">
        <PageHeader icon="cash" title={tc.title} subtitle={tc.subtitle} />
        {error ? <Message tone="error">{error}</Message> : <Message tone="info">{boxes.length ? tc.loading : tc.noBox}</Message>}
      </div>
    );
  }

  if (flow?.type === "move") {
    return (
      <MovementFlow
        me={me}
        reference={reference}
        initialDirection={flow.direction}
        onCancel={() => setFlow(null)}
        onDone={(message) => refresh(message)}
      />
    );
  }
  if (flow?.type === "send") {
    return (
      <TransferFlow
        reference={reference}
        modeOnly={flow.mode}
        onCancel={() => setFlow(null)}
        onDone={(message) => refresh(message)}
      />
    );
  }

  const several = boxes.length > 1;
  const writable = canCreate && reference.is_active;
  const mine = me.entity?.code === reference.code;

  return (
    <div className="ui-page fin">
      <PageHeader
        icon="cash"
        title={tc.title}
        subtitle={tc.subtitle}
        aside={
          several ? (
            <div className="fin-box-picker">
              <EntityPicker
                label={tc.boxLabel}
                entities={asEntities(boxes)}
                value={code}
                allowAll={false}
                onChange={(value) => {
                  setChosen(value);
                  setNotice(null);
                }}
              />
            </div>
          ) : undefined
        }
      />
      {notice && <Message tone="ok">{notice}</Message>}
      {error && <Message tone="error">{error}</Message>}

      <section className="fin-box" aria-label={mine ? tc.myBox : reference.name}>
        <div className="ui-card fin-balance">
          <p className="fin-balance__label">{mine ? tc.myBox : `${tc.boxLabel} · ${reference.name}`}</p>
          <p className="fin-balance__total">
            {grouped(reference.total)} <small>FCFA</small>
          </p>
          {reference.modes.some((m) => m.balance !== 0) ? (
            <>
              <p className="fin-note">{tc.detail}</p>
              <ul className="fin-modes">
                {reference.modes
                  .filter((m) => m.balance !== 0)
                  .map((m) => (
                    <li key={m.code}>
                      <span className="fin-mode-icon">
                        <Icon name={MODE_ICON[m.kind]} size={20} />
                      </span>
                      <span>{m.name}</span>
                      <span className="amt">{grouped(m.balance)}</span>
                    </li>
                  ))}
              </ul>
            </>
          ) : (
            <p className="fin-note" style={{ paddingBottom: 14 }}>
              {tc.empty}
            </p>
          )}
        </div>
        {writable && (
          <div className="fin-actions">
            <button type="button" className="fin-action fin-action--in" onClick={() => setFlow({ type: "move", direction: "in" })}>
              <Icon name="arrow_in" size={30} />
              {tc.entry}
            </button>
            <button type="button" className="fin-action fin-action--out" onClick={() => setFlow({ type: "move", direction: "out" })}>
              <Icon name="arrow_out" size={30} />
              {tc.exit}
            </button>
            {reference.destinations.length > 0 && (
              <button type="button" className="fin-action" onClick={() => setFlow({ type: "send", mode: false })}>
                <Icon name="send" size={30} />
                {tc.send}
              </button>
            )}
            {reference.modes.length > 1 && (
              <button type="button" className="fin-action fin-action--ghost" onClick={() => setFlow({ type: "send", mode: true })}>
                <Icon name="swap" size={30} />
                {tc.changeMode}
                <small>{tc.changeModeHint}</small>
              </button>
            )}
          </div>
        )}
      </section>

      {several && <Overview balances={balances} />}
      <Pending key={`p-${version}`} onChange={refresh} />
      <History key={`h-${version}`} me={me} balances={balances} onChange={refresh} />
    </div>
  );
}

function Overview({ balances }: { balances: Balances }) {
  const tc = useT().finance.cash;
  const { totals, modes } = balances;
  return (
    <>
      <div className="fin-kpis">
        <div className="fin-kpi">
          <span>{tc.inBoxes}</span>
          <span className="amt amt--brand">{fcfa(totals.boxes)}</span>
          <small>{tc.boxesCount(balances.entities.length)}</small>
        </div>
        <div className="fin-kpi">
          <span>{tc.inTransit}</span>
          <span className="amt amt--transit">{fcfa(totals.transit)}</span>
          <small>{tc.transitCount(balances.pending)}</small>
        </div>
        <div className="fin-kpi">
          <span>{tc.consolidated}</span>
          <span className="amt amt--brand">{fcfa(totals.consolidated)}</span>
          <small>{tc.consolidatedHint}</small>
        </div>
      </div>
      <section className="ui-card ui-card--pad" aria-labelledby="fin-soldes">
        <h2 id="fin-soldes">{tc.tableTitle}</h2>
        <div className="fin-scroll">
          <table className="fin-table" style={{ minWidth: 400 + modes.length * 95 }}>
            <thead>
              <tr>
                <th scope="col">{tc.entity}</th>
                {modes.map((m) => (
                  <th key={m.code} scope="col" className="num">
                    {m.name}
                  </th>
                ))}
                <th scope="col" className="num">
                  {tc.total}
                </th>
                <th scope="col">{tc.transit}</th>
              </tr>
            </thead>
            <tbody>
              {balances.entities.map((e) => (
                <tr key={e.code}>
                  <th scope="row">
                    {e.name}
                    <span className="fin-sub fin-mono" style={{ display: "block" }}>
                      {e.code}
                    </span>
                  </th>
                  {modes.map((m) => (
                    <td key={m.code} className="num amt">
                      {e.by_mode[m.code] ? grouped(e.by_mode[m.code] ?? 0) : "—"}
                    </td>
                  ))}
                  <td className="num amt amt--brand" style={{ fontWeight: 700 }}>
                    {grouped(e.total)}
                  </td>
                  <td>
                    {e.transit_in || e.transit_out ? (
                      <span className="amt--transit" style={{ fontWeight: 700 }}>
                        {[e.transit_in ? tc.toReceive(grouped(e.transit_in)) : "", e.transit_out ? tc.sent(grouped(e.transit_out)) : ""]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    ) : (
                      <span className="amt--neutral">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">{tc.total}</th>
                {modes.map((m) => (
                  <td key={m.code} className="num amt">
                    {grouped(totals.by_mode[m.code] ?? 0)}
                  </td>
                ))}
                <td className="num amt">{grouped(totals.boxes)}</td>
                <td className="amt--transit">{grouped(totals.transit)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="fin-note">{tc.computedNote}</p>
      </section>
    </>
  );
}

function Pending({ onChange }: { onChange: (message: string | null) => void }) {
  const t = useT();
  const tc = t.finance.cash;
  const [items, setItems] = useState<Transfer[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState<Transfer | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .get<Transfer[]>("/caisses/transferts")
      .then((rows) => alive && setItems(rows))
      .catch(() => alive && setItems([]));
    return () => {
      alive = false;
    };
  }, []);

  async function receive(transfer: Transfer) {
    setBusy(transfer.id);
    try {
      await api.post(`/caisses/transferts/${transfer.id}/recevoir`);
      onChange(tc.received);
    } catch (err) {
      setError(errorMessage(t, err));
      setBusy(null);
    }
  }

  if (!items || items.length === 0) {
    return null;
  }
  return (
    <section className="ui-card ui-card--pad" aria-labelledby="fin-transit">
      <h2 id="fin-transit">{tc.pendingTitle}</h2>
      {error && <Message tone="error">{error}</Message>}
      {cancelling && (
        <ReasonForm
          title={tc.cancelSendTitle}
          help={tc.cancelSendHelp}
          confirmLabel={tc.cancelSend}
          danger
          busy={busy === cancelling.id}
          onCancel={() => setCancelling(null)}
          onSubmit={async (reason) => {
            setBusy(cancelling.id);
            try {
              await api.post(`/caisses/transferts/${cancelling.id}/annuler`, { reason });
              onChange(tc.sendCancelled);
              return null;
            } catch (err) {
              setBusy(null);
              return err;
            }
          }}
        />
      )}
      <ul className="fin-list">
        {items.map((item) => (
          <li key={item.id}>
            <span className="fin-dot fin-dot--transit">
              <Icon name="truck" size={22} />
            </span>
            <span className="fin-list__main">
              <strong>
                {item.from_name} → {item.to_name}
              </strong>
              <span className="fin-sub">{tc.sentBy(item.sent_by, formatShort(item.sent_at))}</span>
            </span>
            <span className="amt amt--transit" style={{ fontSize: "1.25rem", fontWeight: 600 }}>
              {fcfa(item.amount)}
            </span>
            {item.can_receive ? (
              <button type="button" className="ui-btn ui-btn--primary" disabled={busy !== null} onClick={() => void receive(item)}>
                <Icon name="check" size={20} />
                {tc.confirmReceipt}
              </button>
            ) : (
              <span className="fin-sub">{tc.waitingFor(item.to_name)}</span>
            )}
            {item.can_cancel && (
              <button type="button" className="ui-btn" disabled={busy !== null} onClick={() => setCancelling(item)}>
                {tc.cancelSend}
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

const TYPES: MovementType[] = ["entry", "exit", "internal", "credit", "person", "cancel"];
type Filters = { du: string; au: string; sous: string; inclure_sous: boolean; mode: string; type: string; q: string };
const EMPTY: Filters = { du: "", au: "", sous: "", inclure_sous: true, mode: "", type: "", q: "" };

function query(filters: Filters, limit: number): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (key === "inclure_sous") {
      if (!value) {
        params.set(key, "false");
      }
    } else if (value) {
      params.set(key, String(value));
    }
  }
  if (limit) {
    params.set("limit", String(limit));
  }
  return params.toString();
}

function amountClass(m: Movement): string {
  if (m.kind === "transfer_out" || m.kind === "transfer_in") {
    return "amt amt--transit";
  }
  if (m.kind === "mode_out" || m.kind === "mode_in") {
    return "amt amt--neutral";
  }
  return m.direction === "in" ? "amt amt--in" : "amt amt--out";
}

function History({ me, balances, onChange }: { me: Me; balances: Balances; onChange: (message: string | null) => void }) {
  const t = useT();
  const tc = t.finance.cash;
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [limit, setLimit] = useState(50);
  const [page, setPage] = useState<MovementPage | null>(null);
  const [cancelling, setCancelling] = useState<Movement | null>(null);
  const [busy, setBusy] = useState(false);
  const canCancel = can(me, "caisses", "supprimer");
  const canExport = can(me, "caisses", "exporter");
  const many = balances.entities.length > 1;

  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      api
        .get<MovementPage>(`/caisses/mouvements?${query(filters, limit)}`)
        .then((result) => alive && setPage(result))
        .catch(() => alive && setPage({ items: [], count: 0, total_in: 0, total_out: 0 }));
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [filters, limit]);

  const set = <K extends keyof Filters>(key: K, value: Filters[K]) => setFilters((f) => ({ ...f, [key]: value }));
  const operation = (m: Movement) => {
    const label = t.finance.kinds[m.kind];
    const detail = [m.category, m.party, m.note].filter(Boolean).join(" · ");
    return detail ? `${label} · ${detail}` : label;
  };

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="fin-hist">
      <div className="fin-head">
        <h2 id="fin-hist">{tc.historyTitle}</h2>
        {canExport && (
          <a className="ui-btn" href={`${API_URL}/caisses/mouvements.csv?${query(filters, 0)}`} download>
            <Icon name="download" size={20} />
            {tc.export}
          </a>
        )}
      </div>
      <details className="fin-filter-box" open={balances.entities.length > 1}>
        <summary>{tc.filters}</summary>
      <div className="fin-filters">
        <label className="ui-field">
          <span className="ui-field__label">{tc.from}</span>
          <input className="ui-input" type="date" value={filters.du} onChange={(e) => set("du", e.target.value)} />
        </label>
        <label className="ui-field">
          <span className="ui-field__label">{tc.to}</span>
          <input className="ui-input" type="date" value={filters.au} onChange={(e) => set("au", e.target.value)} />
        </label>
        {balances.entities.length > 1 && (
          <label className="ui-field">
            <span className="ui-field__label">{tc.branch}</span>
            <select className="ui-input" value={filters.sous} onChange={(e) => set("sous", e.target.value)}>
              <option value="">{tc.allBranches}</option>
              {balances.entities.map((e) => (
                <option key={e.code} value={e.code}>
                  {e.name} · {e.code}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="ui-field">
          <span className="ui-field__label">{tc.mode}</span>
          <select className="ui-input" value={filters.mode} onChange={(e) => set("mode", e.target.value)}>
            <option value="">{tc.all}</option>
            {balances.modes.map((m) => (
              <option key={m.code} value={m.code}>
                {m.name}
              </option>
            ))}
          </select>
        </label>
        <label className="ui-field">
          <span className="ui-field__label">{tc.type}</span>
          <select className="ui-input" value={filters.type} onChange={(e) => set("type", e.target.value)}>
            <option value="">{tc.all}</option>
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {t.finance.types[type]}
              </option>
            ))}
          </select>
        </label>
        <label className="ui-field">
          <span className="ui-field__label">{tc.search}</span>
          <input className="ui-input" type="search" value={filters.q} maxLength={120} onChange={(e) => set("q", e.target.value)} />
        </label>
        {balances.entities.length > 1 && (
          <label className="fin-check">
            <input type="checkbox" checked={filters.inclure_sous} onChange={(e) => set("inclure_sous", e.target.checked)} />
            {tc.includeSub}
          </label>
        )}
        {JSON.stringify(filters) !== JSON.stringify(EMPTY) && (
          <button type="button" className="ui-btn" onClick={() => setFilters(EMPTY)}>
            {tc.resetFilters}
          </button>
        )}
      </div>
      </details>
      {cancelling && (
        <ReasonForm
          title={tc.cancelTitle}
          help={tc.cancelHelp}
          confirmLabel={tc.confirmCancel}
          danger
          busy={busy}
          onCancel={() => setCancelling(null)}
          onSubmit={async (reason) => {
            setBusy(true);
            try {
              await api.post(`/caisses/mouvements/${cancelling.id}/annuler`, { reason });
              setBusy(false);
              onChange(tc.movementCancelled);
              return null;
            } catch (err) {
              setBusy(false);
              return err;
            }
          }}
        />
      )}
      {page && (
        <>
          <p className="fin-note" aria-live="polite">
            {tc.count(page.count, fcfa(page.total_in), fcfa(page.total_out))}
          </p>
          {page.items.length === 0 ? (
            <Message tone="info">{tc.noMovement}</Message>
          ) : (
            <div className="fin-scroll">
              <table className="fin-table" style={{ minWidth: many ? 860 : 640 }}>
                <thead>
                  <tr>
                    <th scope="col">{tc.colDate}</th>
                    {many && <th scope="col">{tc.colEntity}</th>}
                    <th scope="col">{tc.colOperation}</th>
                    <th scope="col" className="num">
                      {tc.colAmount}
                    </th>
                    <th scope="col">{tc.colMode}</th>
                    <th scope="col">{tc.colAuthor}</th>
                    {canCancel && <th scope="col">{tc.cancel}</th>}
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((m) => (
                    <tr key={m.id} className={m.cancelled ? "is-cancelled" : undefined}>
                      <td className="fin-mono amt--neutral">{formatShort(m.created_at)}</td>
                      {many && <td>{m.entity_name}</td>}
                      <td>
                        {operation(m)}
                        {m.cancelled && <span className="ui-badge ui-badge--off ui-badge--sm" style={{ marginLeft: 8 }}>{tc.cancelled}</span>}
                      </td>
                      <td className={`num ${amountClass(m)}`} style={{ fontWeight: 600 }}>
                        {m.direction === "in" ? "+ " : "− "}
                        {grouped(m.amount)}
                      </td>
                      <td>{m.mode.name}</td>
                      <td>{m.created_by}</td>
                      {canCancel && (
                        <td>
                          {(m.kind === "entry" || m.kind === "exit") && !m.cancelled && (
                            <button type="button" className="ui-btn ui-btn--danger" onClick={() => setCancelling(m)}>
                              {tc.cancel}
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {page.count > page.items.length && (
            <button type="button" className="ui-btn" style={{ alignSelf: "center" }} onClick={() => setLimit((l) => Math.min(l + 100, 500))}>
              {tc.more}
            </button>
          )}
          <p className="fin-note">{tc.legend}</p>
        </>
      )}
    </section>
  );
}
