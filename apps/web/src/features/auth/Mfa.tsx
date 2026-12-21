import { useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { useFieldErrors } from "../../lib/useFieldErrors";
import { useAuth } from "./AuthContext";
import { AuthLayout } from "./AuthLayout";
import type { Me } from "./types";
import "./mfa.css";

type Enrollment = { secret: string; uri: string; qr: string };
type Activated = { recovery_codes: string[]; me: Me };

/** Champ du code à 6 chiffres (ou d'un code de secours). */
function CodeField({
  f,
  recovery,
  value,
  onChange,
}: {
  f: ReturnType<typeof useFieldErrors>;
  recovery: boolean;
  value: string;
  onChange: (value: string) => void;
}) {
  const t = useT();
  return (
    <div className="ui-field">
      <label className="ui-field__label">
      {recovery ? t.mfa.recovery : t.mfa.code}
      {recovery ? (
        <input
          className="ui-input montant"
          required
          minLength={9}
          maxLength={9}
          autoComplete="off"
          {...f.field("code")}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <input
          className="ui-input montant mfa-code"
          required
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
          maxLength={6}
          data-error={t.mfa.codePattern}
          {...f.field("code")}
          value={value}
          onChange={(e) => onChange(e.target.value.replace(/\D/g, ""))}
        />
      )}
      </label>
      {f.error("code")}
      {recovery && <span className="ui-hint">{t.mfa.recoveryHint}</span>}
    </div>
  );
}

/** Deuxième étape de la connexion : le code de l'application d'authentification. */
export function MfaVerifyPage() {
  const t = useT();
  const { update, signOut } = useAuth();
  const f = useFieldErrors();
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      update(await api.post<Me>("/auth/2fa", { code }));
    } catch (err) {
      setCode("");
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      <div className="auth-intro">
        <h1>{t.mfa.verifyTitle}</h1>
        <p>{t.mfa.verifyIntro}</p>
      </div>
      {error && <Message tone="error">{error}</Message>}
      <form className="ui-form" noValidate onSubmit={f.submit(() => void send())}>
        <CodeField key={recovery ? "r" : "a"} f={f} recovery={recovery} value={code} onChange={setCode} />
        <button type="submit" className="ui-btn ui-btn--primary ui-btn--lg ui-btn--block" disabled={busy}>
          {busy ? t.mfa.verifying : t.mfa.verify}
        </button>
      </form>
      <button
        type="button"
        className="ui-link auth-center"
        onClick={() => {
          setRecovery((v) => !v);
          setCode("");
          f.reset();
        }}
      >
        {recovery ? t.mfa.useApp : t.mfa.useRecovery}
      </button>
      <button type="button" className="ui-link auth-center" onClick={() => void signOut()}>
        {t.shell.logout}
      </button>
    </AuthLayout>
  );
}

/** Les 8 codes de secours, affichés une seule fois. */
function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const t = useT();
  return (
    <section className="mfa-recovery ui-enter" aria-labelledby="mfa-recovery-title">
      <h2 id="mfa-recovery-title">
        <Icon name="key" />
        {t.mfa.recoveryTitle}
      </h2>
      <p className="ui-hint">{t.mfa.recoveryIntro}</p>
      <ol className="mfa-recovery__list montant">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ol>
      <button type="button" className="ui-btn ui-btn--primary ui-btn--block" onClick={onDone}>
        <Icon name="check" size={20} />
        {t.mfa.recoveryDone}
      </button>
    </section>
  );
}

/** Activation : code QR à scanner, puis un premier code juste. Utilisée à la connexion et dans « Mon compte ». */
export function MfaSetup({ onActivated }: { onActivated: (me: Me) => void }) {
  const t = useT();
  const f = useFieldErrors();
  const [enrollment, setEnrollment] = useState<Enrollment | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Un nouveau secret est demandé au serveur à l'ouverture (synchronisation avec le serveur).
  useEffect(() => {
    let cancelled = false;
    api
      .get<Enrollment>("/auth/2fa/inscription")
      .then((value) => !cancelled && setEnrollment(value))
      .catch((err: unknown) => !cancelled && setError(errorMessage(t, err)));
    return () => {
      cancelled = true;
    };
  }, [t]);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<Activated>("/auth/2fa/inscription", { code });
      setCodes(result.recovery_codes);
      setMe(result.me);
    } catch (err) {
      setCode("");
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  if (codes && me) {
    return <RecoveryCodes codes={codes} onDone={() => onActivated(me)} />;
  }

  return (
    <div className="mfa-setup">
      {error && <Message tone="error">{error}</Message>}
      <ol className="mfa-steps">
        <li>{t.mfa.step1}</li>
        <li>
          {t.mfa.step2}
          {enrollment ? (
            <div className="mfa-qr">
              <img src={enrollment.qr} alt={t.mfa.qrAlt} width={200} height={200} />
              <p className="ui-hint">{t.mfa.manualKey}</p>
              <p className="mfa-key montant">{enrollment.secret.match(/.{1,4}/g)?.join(" ")}</p>
            </div>
          ) : (
            !error && <output className="ui-hint">{t.common.loading}</output>
          )}
        </li>
        <li>
          {t.mfa.step3}
          <form className="ui-form mfa-form" noValidate onSubmit={f.submit(() => void send())}>
            <CodeField f={f} recovery={false} value={code} onChange={setCode} />
            <button type="submit" className="ui-btn ui-btn--primary" disabled={busy || !enrollment}>
              {busy ? t.mfa.verifying : t.mfa.activate}
            </button>
          </form>
        </li>
      </ol>
    </div>
  );
}

/** Activation imposée à la connexion (administrateurs, auditeurs, plateforme). */
export function MfaEnrollPage() {
  const t = useT();
  const { update, signOut } = useAuth();
  return (
    <AuthLayout>
      <div className="auth-intro">
        <h1>{t.mfa.enrollTitle}</h1>
        <p>{t.mfa.enrollIntro}</p>
      </div>
      <MfaSetup onActivated={update} />
      <button type="button" className="ui-link auth-center" onClick={() => void signOut()}>
        {t.shell.logout}
      </button>
    </AuthLayout>
  );
}

/** Carte « Double authentification » de Mon compte. */
export function MfaCard({ me }: { me: Me }) {
  const t = useT();
  const { update } = useAuth();
  const f = useFieldErrors();
  const [setup, setSetup] = useState(false);
  const [disabling, setDisabling] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function disable() {
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/2fa/desactiver", { code });
      update(await api.get<Me>("/auth/moi"));
      setDisabling(false);
      setNotice(t.mfa.disabled);
    } catch (err) {
      setCode("");
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="ui-card ui-card--pad" aria-labelledby="mfa-title">
      <h2 id="mfa-title" className="acc-title">
        <Icon name="phone" />
        {t.mfa.cardTitle}
      </h2>
      {notice && <Message tone="ok">{notice}</Message>}
      {error && <Message tone="error">{error}</Message>}
      {me.mfa_enabled ? (
        <p className="ui-badge ui-badge--ok acc-state">{t.mfa.cardOn}</p>
      ) : (
        <p className="ui-hint">{t.mfa.cardOff}</p>
      )}
      {me.mfa_required && <p className="ui-hint">{t.mfa.cardRequired}</p>}

      {!me.mfa_enabled && !setup && (
        <button type="button" className="ui-btn ui-btn--primary acc-btn" onClick={() => setSetup(true)}>
          {t.mfa.enable}
        </button>
      )}
      {!me.mfa_enabled && setup && (
        <MfaSetup
          onActivated={(next) => {
            update(next);
            setSetup(false);
            setNotice(t.mfa.enabled);
          }}
        />
      )}
      {me.mfa_enabled && !me.mfa_required && !disabling && (
        <button type="button" className="ui-btn acc-btn" onClick={() => setDisabling(true)}>
          {t.mfa.disable}
        </button>
      )}
      {disabling && (
        <form className="ui-form" noValidate onSubmit={f.submit(() => void disable())}>
          <p className="ui-hint">{t.mfa.disableHelp}</p>
          <CodeField f={f} recovery={false} value={code} onChange={setCode} />
          <div className="ui-actions">
            <button type="submit" className="ui-btn ui-btn--danger" disabled={busy}>
              {t.mfa.disable}
            </button>
            <button type="button" className="ui-btn" onClick={() => setDisabling(false)}>
              {t.common.cancel}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
