import { useCallback, useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { Message, PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, formatPhone } from "../../lib/format";
import { roleName } from "../../lib/roleName";
import { useFieldErrors } from "../../lib/useFieldErrors";
import { useAuth } from "../auth/AuthContext";
import { ChangePasswordForm } from "../auth/ChangePasswordForm";
import { MfaCard } from "../auth/Mfa";
import type { DeviceStatus, LoginEvent, Me } from "../auth/types";
import "./account.css";

const digitsOnly = (value: string) => value.replace(/\D/g, "").slice(0, 4);

function PinCard({ me }: { me: Me }) {
  const t = useT();
  const [status, setStatus] = useState<DeviceStatus | null>(null);
  const [pin, setPin] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await api.get<DeviceStatus>("/auth/appareil"));
    } catch {
      setStatus(null);
    }
  }, []);

  // État du PIN sur cet appareil (synchronisation avec le serveur).
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void loadStatus();
  }, [loadStatus]);

  const f = useFieldErrors();

  async function send() {
    setDone(false);
    if (pin !== confirm) {
      f.set("pin_confirm", t.account.pinMismatch);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/appareil/pin", { pin, device_name: t.account.deviceName });
      setPin("");
      setConfirm("");
      setDone(true);
      await loadStatus();
    } catch (err) {
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="pin-title">
      <h2 id="pin-title" className="acc-title">
        <Icon name="lock" />
        {t.account.pinTitle}
      </h2>
      <p className="ui-hint">{t.account.pinHelp}</p>
      {status?.pin_available && !done && (
        <p className="ui-badge ui-badge--ok acc-state">{t.account.pinActive}</p>
      )}
      {done && <Message tone="ok">{t.account.pinDone}</Message>}
      {error && <Message tone="error">{error}</Message>}
      {me.method === "pin" ? (
        <p className="ui-hint">{t.account.pinNeedsPassword}</p>
      ) : (
        <form className="ui-form" noValidate onSubmit={f.submit(() => void send())} aria-label={t.account.pinTitle}>
          <div className="acc-pin-row">
            <div className="ui-field">
              <label htmlFor="pin-new">{t.account.pinNew}</label>
              <input
                id="pin-new"
                className="ui-input montant acc-pin"
                type="password"
                inputMode="numeric"
                autoComplete="off"
                required
                pattern="\d{4}"
                data-error={t.account.pinRule}
                {...f.field("pin")}
                value={pin}
                onChange={(e) => setPin(digitsOnly(e.target.value))}
              />
              {f.error("pin")}
            </div>
            <div className="ui-field">
              <label htmlFor="pin-confirm">{t.account.pinConfirm}</label>
              <input
                id="pin-confirm"
                className="ui-input montant acc-pin"
                type="password"
                inputMode="numeric"
                autoComplete="off"
                required
                pattern="\d{4}"
                data-error={t.account.pinRule}
                {...f.field("pin_confirm")}
                value={confirm}
                onChange={(e) => setConfirm(digitsOnly(e.target.value))}
              />
              {f.error("pin_confirm")}
            </div>
          </div>
          <p className="ui-hint">{t.account.pinRule}</p>
          <button type="submit" className="ui-btn ui-btn--primary acc-btn" disabled={busy}>
            {busy ? t.common.saving : status?.pin_available ? t.account.pinChange : t.account.pinActivate}
          </button>
        </form>
      )}
    </section>
  );
}

function History() {
  const t = useT();
  const [events, setEvents] = useState<LoginEvent[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .get<LoginEvent[]>("/auth/historique")
      .then((value) => !cancelled && setEvents(value))
      .catch(() => !cancelled && setEvents([]));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="history-title">
      <h2 id="history-title" className="acc-title">
        <Icon name="history" />
        {t.account.historyTitle}
      </h2>
      {events === null ? (
        <output className="ui-hint">{t.common.loading}</output>
      ) : events.length === 0 ? (
        <p className="ui-hint">{t.account.historyEmpty}</p>
      ) : (
        <table className="acc-table">
          <thead>
            <tr>
              <th scope="col">{t.account.historyWhen}</th>
              <th scope="col">{t.account.historyHow}</th>
              <th scope="col">{t.account.historyResult}</th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.occurred_at}>
                <td className="montant">{formatDateTime(event.occurred_at)}</td>
                <td>{event.method === "pin" ? t.account.viaPin : t.account.viaPassword}</td>
                <td>
                  <span className={event.success ? "ui-badge ui-badge--ok" : "ui-badge ui-badge--ko"}>
                    {event.success ? t.account.success : t.account.failure}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function AccountPage() {
  const t = useT();
  const { me } = useAuth();
  if (!me) {
    return null;
  }
  return (
    <div className="ui-page acc">
      <PageHeader icon="account" title={t.account.title} subtitle={me.full_name} />
      <dl className="ui-card acc-facts">
        <div>
          <dt>{t.account.phone}</dt>
          <dd className="montant">{formatPhone(me.phone)}</dd>
        </div>
        <div>
          <dt>{t.account.role}</dt>
          <dd>{me.role ? roleName(t, me.role) : t.shell.platformRole}</dd>
        </div>
        <div>
          <dt>{t.account.scope}</dt>
          <dd>{me.entity ? me.entity.name : t.account.wholeOrganisation}</dd>
        </div>
      </dl>
      {me.role?.pin_allowed && <PinCard me={me} />}
      {me.method === "mot_de_passe" && <MfaCard me={me} />}
      <section className="ui-card ui-card--pad" aria-labelledby="password-title">
        <h2 id="password-title" className="acc-title">
          <Icon name="key" />
          {t.password.changeTitle}
        </h2>
        <ChangePasswordForm />
      </section>
      <History />
    </div>
  );
}
