import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, formatPhone } from "../../lib/format";
import { useAuth } from "../auth/AuthContext";
import { ChangePasswordForm } from "../auth/ChangePasswordForm";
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

  async function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    if (pin !== confirm) {
      setError(t.account.pinMismatch);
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
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="acc-card" aria-labelledby="pin-title">
      <h2 id="pin-title">{t.account.pinTitle}</h2>
      <p className="acc-muted">{t.account.pinHelp}</p>
      {status?.pin_available && !done && <p className="acc-state">{t.account.pinActive}</p>}
      {done && <output className="auth-msg auth-msg--ok">{t.account.pinDone}</output>}
      {error && (
        <p role="alert" className="auth-msg auth-msg--error">
          {error}
        </p>
      )}
      {me.method === "pin" ? (
        <p className="acc-muted">{t.account.pinNeedsPassword}</p>
      ) : (
        <form className="auth-form" onSubmit={submit} aria-label={t.account.pinTitle}>
          <div className="acc-pin-row">
            <div className="auth-field">
              <label htmlFor="pin-new">{t.account.pinNew}</label>
              <input
                id="pin-new"
                className="auth-input auth-input--plain montant acc-pin"
                type="password"
                inputMode="numeric"
                autoComplete="off"
                required
                pattern="\d{4}"
                value={pin}
                onChange={(e) => setPin(digitsOnly(e.target.value))}
              />
            </div>
            <div className="auth-field">
              <label htmlFor="pin-confirm">{t.account.pinConfirm}</label>
              <input
                id="pin-confirm"
                className="auth-input auth-input--plain montant acc-pin"
                type="password"
                inputMode="numeric"
                autoComplete="off"
                required
                pattern="\d{4}"
                value={confirm}
                onChange={(e) => setConfirm(digitsOnly(e.target.value))}
              />
            </div>
          </div>
          <button type="submit" className="auth-btn auth-btn--primary acc-btn" disabled={busy}>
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
    <section className="acc-card" aria-labelledby="history-title">
      <h2 id="history-title">{t.account.historyTitle}</h2>
      {events === null ? (
        <output className="acc-muted">{t.common.loading}</output>
      ) : events.length === 0 ? (
        <p className="acc-muted">{t.account.historyEmpty}</p>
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
                  <span className={event.success ? "acc-badge acc-badge--ok" : "acc-badge acc-badge--ko"}>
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
    <div className="acc">
      <div>
        <h1>{t.account.title}</h1>
        <p className="acc-muted acc-lead">{me.full_name}</p>
      </div>
      <dl className="acc-facts">
        <div>
          <dt>{t.account.phone}</dt>
          <dd className="montant">{formatPhone(me.phone)}</dd>
        </div>
        <div>
          <dt>{t.account.role}</dt>
          <dd>{t.roles[me.role]}</dd>
        </div>
        <div>
          <dt>{t.account.scope}</dt>
          <dd>{me.entity ? me.entity.name : t.account.wholeOrganisation}</dd>
        </div>
      </dl>
      {me.role === "caissier" && <PinCard me={me} />}
      <section className="acc-card" aria-labelledby="password-title">
        <h2 id="password-title">{t.password.changeTitle}</h2>
        <ChangePasswordForm />
      </section>
      <History />
    </div>
  );
}
