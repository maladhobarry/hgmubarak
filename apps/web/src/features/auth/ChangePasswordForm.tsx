import { useState } from "react";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { useFieldErrors } from "../../lib/useFieldErrors";
import { useAuth } from "./AuthContext";
import { AuthLayout } from "./AuthLayout";
import type { Me } from "./types";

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
  const f = useFieldErrors();

  async function send() {
    setDone(false);
    if (next !== confirm) {
      f.set("confirm", t.password.mismatch);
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
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="ui-form" noValidate onSubmit={f.submit(() => void send())} aria-label={first ? t.password.firstTitle : t.password.changeTitle}>
      {error && <Message tone="error">{error}</Message>}
      {done && <Message tone="ok">{t.password.done}</Message>}
      <div className="ui-field">
        <label htmlFor="pw-current">{first ? t.password.temporary : t.password.current}</label>
        <input
          id="pw-current"
          className="ui-input"
          type="password"
          autoComplete="current-password"
          required
          {...f.field("current_password")}
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
        {f.error("current_password")}
      </div>
      <div className="ui-field">
        <label htmlFor="pw-next">{t.password.next}</label>
        <input
          id="pw-next"
          className="ui-input"
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          maxLength={128}
          {...f.field("new_password")}
          aria-describedby={f.errors.new_password ? f.field("new_password")["aria-describedby"] : "pw-rules"}
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
        {f.error("new_password")}
        <p id="pw-rules" className="ui-hint">
          {t.password.rules}
        </p>
      </div>
      <div className="ui-field">
        <label htmlFor="pw-confirm">{t.password.confirm}</label>
        <input
          id="pw-confirm"
          className="ui-input"
          type="password"
          autoComplete="new-password"
          required
          {...f.field("confirm")}
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />
        {f.error("confirm")}
      </div>
      <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy}>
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
    <AuthLayout>
      <div className="auth-intro">
        <h1>{t.password.firstTitle}</h1>
        <p>{t.password.firstIntro(firstName)}</p>
      </div>
      <ChangePasswordForm first />
      <button type="button" className="ui-link auth-center" onClick={() => void signOut()}>
        {t.shell.logout}
      </button>
    </AuthLayout>
  );
}
