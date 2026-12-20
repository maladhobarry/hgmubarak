import type { ReactNode } from "react";
import { Logo } from "./Logo";
import "./AppShell.css";

type NavItem = { label: string; current?: boolean; soon?: boolean };

const NAV: NavItem[] = [
  { label: "Organisation", current: true },
  { label: "Utilisateurs et droits", soon: true },
  { label: "Paramètres", soon: true },
  { label: "Journal d'audit", soon: true },
];

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="shell">
      <header className="shell__top">
        <div className="shell__brand">
          <Logo size={30} inverted />
          <p className="shell__name">
            <strong>HG</strong>Mubarak
          </p>
        </div>
      </header>
      <div className="shell__body">
        <nav aria-label="Menu" className="shell__nav">
          {NAV.map((item) =>
            item.soon ? (
              <span key={item.label} className="shell__link shell__link--soon" aria-disabled="true">
                {item.label}
                <small>bientôt</small>
              </span>
            ) : (
              <a
                key={item.label}
                href="/"
                className="shell__link shell__link--current"
                aria-current={item.current ? "page" : undefined}
              >
                {item.label}
              </a>
            ),
          )}
        </nav>
        <main className="shell__main">{children}</main>
      </div>
    </div>
  );
}
