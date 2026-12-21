import type { ReactNode } from "react";
import { Icon } from "../../components/Icon";
import { LanguageSwitch } from "../../components/LanguageSwitch";
import { Logo } from "../../components/Logo";
import { useT } from "../../i18n";
import "./auth.css";

/** Mise en page des écrans de connexion : marque à gauche sur ordinateur, formulaire seul sur téléphone. */
export function AuthLayout({ children }: { children: ReactNode }) {
  const t = useT();
  return (
    <main className="auth">
      <aside className="auth-aside" aria-hidden="true">
        <div className="auth-aside__brand">
          <Logo size={56} inverted />
          <p>
            <strong>HG</strong>Mubarak
          </p>
        </div>
        <p className="auth-aside__tagline">{t.brand.tagline}</p>
        <ul className="auth-aside__points">
          {t.brand.points.map((point) => (
            <li key={point}>
              <span className="auth-aside__check">
                <Icon name="check" size={18} />
              </span>
              {point}
            </li>
          ))}
        </ul>
        <svg className="auth-aside__art" viewBox="0 0 64 64" fill="none">
          <path d="M6 16c9-3 18-2 26 3v34c-8-5-17-6-26-3z" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
          <path d="M58 16c-9-3-18-2-26 3v34c8-5 17-6 26-3z" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
          <path d="M38 34l5 5 9-11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </aside>
      <div className="auth-main">
        <div className="auth-lang">
          <LanguageSwitch />
        </div>
        <div className="auth-panel">
          <div className="auth-brand">
            <Logo size={44} />
            <p>
              <strong>HG</strong>Mubarak
            </p>
          </div>
          {children}
        </div>
      </div>
    </main>
  );
}
