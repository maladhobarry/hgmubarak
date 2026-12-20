import { useEffect, useState, type FormEvent } from "react";
import { Logo } from "../../components/Logo";
import { useT } from "../../i18n";
import { api, ApiError, errorMessage } from "../../lib/api";
import { useAuth } from "./AuthContext";
import type { DeviceStatus, Me } from "./types";
import "./auth.css";

const PIN_LENGTH = 4;
const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];

function EyeIcon({ crossed }: { crossed: boolean }) {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" stroke="currentColor" strokeWidth="2" />
      <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="2" />
      {crossed && <path d="M4 20 20 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />}
    </svg>
  );
}

function LockIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="5" y="10" width="14" height="11" rx="2" stroke="currentColor" strokeWidth="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3" stroke="currentColor" strokeWidth="2" />
      <circle cx="12" cy="15.5" r="1.6" fill="currentColor" />
    </svg>
  );
}

function EraseIcon() {
  return (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M9 5h11a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H9l-6-7 6-7z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="m12 9 6 6m0-6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function PasswordForm({ onPin, device }: { onPin: (() => void) | null; device: DeviceStatus | null }) {
  const t = useT();
  const { signIn, reason } = useAuth();
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [forgot, setForgot] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      signIn(await api.post<Me>("/auth/connexion", { phone, password }));
    } catch (err) {
      setError(errorMessage(t, err));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="auth-intro">
        <h1>{t.login.title}</h1>
        <p>{t.login.intro}</p>
      </div>

      {reason && !error && (
        <output className="auth-msg auth-msg--info">
          {reason === "expired" ? t.login.sessionExpired : t.login.loggedOut}
        </output>
      )}
      {error && (
        <p role="alert" className="auth-msg auth-msg--error">
          {error}
        </p>
      )}

      <form className="auth-form" onSubmit={submit}>
        <div className="auth-field">
          <label htmlFor="login-phone">{t.login.phone}</label>
          <div className="auth-input">
            <span className="auth-prefix montant" aria-hidden="true">
              {t.login.countryPrefix}
            </span>
            <input
              id="login-phone"
              type="tel"
              inputMode="tel"
              autoComplete="tel-national"
              className="montant"
              required
              maxLength={32}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </div>
        </div>

        <div className="auth-field">
          <label htmlFor="login-password">{t.login.password}</label>
          <div className="auth-input">
            <input
              id="login-password"
              type={visible ? "text" : "password"}
              autoComplete="current-password"
              required
              maxLength={256}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button
              type="button"
              className="auth-eye"
              aria-label={visible ? t.login.hidePassword : t.login.showPassword}
              aria-pressed={visible}
              onClick={() => setVisible((v) => !v)}
            >
              <EyeIcon crossed={visible} />
            </button>
          </div>
        </div>

        <button type="submit" className="auth-btn auth-btn--primary" disabled={busy}>
          {busy ? t.login.submitting : t.login.submit}
        </button>
        <button type="button" className="auth-link" aria-expanded={forgot} onClick={() => setForgot((v) => !v)}>
          {t.login.forgot}
        </button>
        {forgot && <p className="auth-help">{t.login.forgotHelp}</p>}
      </form>

      {onPin && device?.pin_available && (
        <>
          <div className="auth-or" aria-hidden="true">
            <span />
            {t.login.or}
            <span />
          </div>
          <button type="button" className="auth-btn auth-btn--outline" onClick={onPin}>
            <LockIcon />
            {t.login.usePin}
          </button>
        </>
      )}

      <p className="auth-note">{t.login.lockNote}</p>
    </>
  );
}

function PinForm({ firstName, onPassword }: { firstName: string; onPassword: () => void }) {
  const t = useT();
  const { signIn } = useAuth();
  const [digits, setDigits] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);

  async function send(pin: string) {
    setBusy(true);
    setError(null);
    try {
      signIn(await api.post<Me>("/auth/pin", { pin }));
    } catch (err) {
      setError(errorMessage(t, err));
      setLocked(err instanceof ApiError && (err.status === 423 || err.status === 403));
      setDigits("");
    } finally {
      setBusy(false);
    }
  }

  function press(key: string) {
    if (busy || locked || digits.length >= PIN_LENGTH) {
      return;
    }
    const next = digits + key;
    setDigits(next);
    if (next.length === PIN_LENGTH) {
      void send(next);
    }
  }

  const erase = () => setDigits((value) => value.slice(0, -1));

  // Le clavier physique marche aussi (ordinateur de caisse).
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (/^\d$/.test(event.key)) {
        press(event.key);
      } else if (event.key === "Backspace") {
        erase();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <>
      <div className="auth-intro">
        <h1>{t.pin.title(firstName)}</h1>
        <p>{t.pin.intro}</p>
      </div>

      {error && (
        <p role="alert" className="auth-msg auth-msg--error">
          {error}
        </p>
      )}

      <div className="pin-dots" aria-hidden="true">
        {Array.from({ length: PIN_LENGTH }, (_, i) => (
          <span key={i} className={i < digits.length ? "pin-dot pin-dot--on" : "pin-dot"} />
        ))}
      </div>
      <output className={busy ? "auth-help" : "sr-only"}>{busy ? t.pin.checking : t.pin.progress(digits.length)}</output>

      {!locked && (
        <fieldset className="pin-pad">
          <legend className="sr-only">{t.pin.digits}</legend>
          {KEYS.map((key) => (
            <button key={key} type="button" className="pin-key montant" onClick={() => press(key)} disabled={busy}>
              {key}
            </button>
          ))}
          <span />
          <button type="button" className="pin-key montant" onClick={() => press("0")} disabled={busy}>
            0
          </button>
          <button
            type="button"
            className="pin-key pin-key--erase"
            aria-label={t.pin.erase}
            onClick={erase}
            disabled={busy || digits.length === 0}
          >
            <EraseIcon />
          </button>
        </fieldset>
      )}

      <button type="button" className={locked ? "auth-btn auth-btn--primary" : "auth-link"} onClick={onPassword}>
        {t.pin.usePassword}
      </button>
      <p className="auth-note">{t.pin.lockNote}</p>
    </>
  );
}

export function LoginPage() {
  const [device, setDevice] = useState<DeviceStatus | null>(null);
  const [mode, setMode] = useState<"password" | "pin">("password");

  // Cet appareil a-t-il un code PIN actif ? Si oui, on le propose d'abord (synchro serveur).
  useEffect(() => {
    let cancelled = false;
    api
      .get<DeviceStatus>("/auth/appareil")
      .then((status) => {
        if (!cancelled) {
          setDevice(status);
          if (status.pin_available) {
            setMode("pin");
          }
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="auth">
      <div className="auth-panel">
        <div className="auth-brand">
          <Logo size={48} />
          <p>
            <strong>HG</strong>Mubarak
          </p>
        </div>
        {mode === "pin" && device?.first_name ? (
          <PinForm firstName={device.first_name} onPassword={() => setMode("password")} />
        ) : (
          <PasswordForm device={device} onPin={device?.pin_available ? () => setMode("pin") : null} />
        )}
      </div>
    </main>
  );
}
