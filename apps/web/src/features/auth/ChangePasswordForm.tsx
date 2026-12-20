import { useState, type FormEvent } from "react";
import { Logo } from "../../components/Logo";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { useAuth } from "./AuthContext";
import type { Me } from "./types";
import "./auth.css";

/** Changement de mot de passe. `first` : remplacement du mot de passe provisoire. */
export function ChangePasswordForm({ first = false, onDone }: { first?: boolean; onDone?: () => void }) {
  const t = useT();
  const { update } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    if (next !== confirm) {
      setError(t.password.mismatch);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await api.post<Me>("/auth/mot-de-passe", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
      update(me);
      onDone?.();
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit} aria-label={first ? t.password.firstTitle : t.password.changeTitle}>
      {error && (
        <p role="alert" className="auth-msg auth-msg--error">
          {error}
        </p>
      )}
      {done && <output className="auth-msg auth-msg--ok">{t.password.done}</output>}
      <div className="auth-field">
        <label htmlFor="pw-current">{first ? t.password.temporary : t.password.current}</label>
        <input
          id="pw-current"
          className="auth-input auth-input--plain"
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
      </div>
      <div className="auth-field">
        <label htmlFor="pw-next">{t.password.next}</label>
        <input
          id="pw-next"
          className="auth-input auth-input--plain"
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          maxLength={128}
          aria-describedby="pw-rules"
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
        <p id="pw-rules" className="auth-help">
          {t.password.rules}
        </p>
      </div>
      <div className="auth-field">
        <label htmlFor="pw-confirm">{t.password.confirm}</label>
        <input
          id="pw-confirm"
          className="auth-input auth-input--plain"
          type="password"
          autoComplete="new-password"
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />
      </div>
      <button type="submit" className="auth-btn auth-btn--primary" disabled={busy}>
        {busy ? t.common.saving : t.password.submit}
      </button>
    </form>
  );
}

/** Écran imposé tant que le mot de passe provisoire n'a pas été remplacé. */
export function FirstPasswordPage({ firstName }: { firstName: string }) {
  const t = useT();
  const { signOut } = useAuth();
  return (
    <main className="auth">
      <div className="auth-panel">
        <div className="auth-brand">
          <Logo size={48} />
          <p>
            <strong>HG</strong>Mubarak
          </p>
        </div>
        <div className="auth-intro">
          <h1>{t.password.firstTitle}</h1>
          <p>{t.password.firstIntro(firstName)}</p>
        </div>
        <ChangePasswordForm first />
        <button type="button" className="auth-link" onClick={() => void signOut()}>
          {t.shell.logout}
        </button>
      </div>
    </main>
  );
}
