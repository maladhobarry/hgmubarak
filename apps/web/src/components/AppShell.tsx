import type { ReactNode } from "react";
import { useAuth } from "../features/auth/AuthContext";
import { useT } from "../i18n";
import { Logo } from "./Logo";
import "./AppShell.css";

export type Page = "organisation" | "account";

type NavItem = { key: Page | "users" | "settings" | "audit"; soon?: boolean };

const NAV: NavItem[] = [
  { key: "organisation" },
  { key: "account" },
  { key: "users", soon: true },
  { key: "settings", soon: true },
  { key: "audit", soon: true },
];

type Props = { page: Page; onNavigate: (page: Page) => void; children: ReactNode };

export function AppShell({ page, onNavigate, children }: Props) {
  const t = useT();
  const { me, signOut } = useAuth();
  return (
    <div className="shell">
      <header className="shell__top">
        <div className="shell__brand">
          <Logo size={30} inverted />
          <p className="shell__name">
            <strong>HG</strong>Mubarak
          </p>
        </div>
        {me && (
          <div className="shell__user">
            <p className="shell__hello">
              {t.shell.hello(me.first_name)}
              <small>{t.roles[me.role]}</small>
            </p>
            <button type="button" className="shell__logout" onClick={() => void signOut()}>
              {t.shell.logout}
            </button>
          </div>
        )}
      </header>
      <div className="shell__body">
        <nav aria-label={t.shell.menu} className="shell__nav">
          {NAV.map((item) =>
            item.soon ? (
              <span key={item.key} className="shell__link shell__link--soon" aria-disabled="true">
                {t.shell.nav[item.key]}
                <small>{t.shell.soon}</small>
              </span>
            ) : (
              <button
                key={item.key}
                type="button"
                className={item.key === page ? "shell__link shell__link--current" : "shell__link"}
                aria-current={item.key === page ? "page" : undefined}
                onClick={() => onNavigate(item.key as Page)}
              >
                {t.shell.nav[item.key]}
              </button>
            ),
          )}
        </nav>
        <main className="shell__main">{children}</main>
      </div>
    </div>
  );
}
