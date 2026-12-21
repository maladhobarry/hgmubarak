import type { ReactNode } from "react";
import { useAuth } from "../features/auth/AuthContext";
import { useT } from "../i18n";
import { can } from "../lib/rights";
import { roleName } from "../lib/roleName";
import { Icon, type IconName } from "./Icon";
import { LanguageSwitch } from "./LanguageSwitch";
import { Logo } from "./Logo";
import "./AppShell.css";

export type Page = "cash" | "clients" | "organisation" | "account" | "users" | "settings" | "platform";

type NavKey = Page | "audit";
type NavItem = { key: NavKey; icon: IconName; soon?: boolean };

const NAV: NavItem[] = [
  { key: "platform", icon: "societe_mere" },
  { key: "cash", icon: "cash" },
  { key: "clients", icon: "clients" },
  { key: "organisation", icon: "organisation" },
  { key: "users", icon: "users" },
  { key: "settings", icon: "settings" },
  { key: "account", icon: "account" },
  { key: "audit", icon: "audit", soon: true },
];

/** Pages visibles selon la grille des droits ; « Mon compte » est toujours là. */
export function visiblePages(me: NonNullable<ReturnType<typeof useAuth>["me"]>): Page[] {
  if (me.is_platform) {
    return ["platform", "account"];
  }
  const pages: Page[] = [];
  if (can(me, "caisses", "lire")) {
    pages.push("cash");
  }
  if (can(me, "credits", "lire")) {
    pages.push("clients");
  }
  if (can(me, "organisation", "lire")) {
    pages.push("organisation");
  }
  if (can(me, "utilisateurs", "lire")) {
    pages.push("users");
  }
  if (can(me, "parametres", "lire")) {
    pages.push("settings");
  }
  pages.push("account");
  return pages;
}

const initials = (fullName: string) =>
  fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");

type Props = { page: Page; onNavigate: (page: Page) => void; children: ReactNode };

export function AppShell({ page, onNavigate, children }: Props) {
  const t = useT();
  const { me, signOut } = useAuth();
  const allowed = me ? visiblePages(me) : [];
  return (
    <div className="shell">
      <header className="shell__top">
        <div className="shell__brand">
          <Logo size={32} inverted />
          <p className="shell__name">
            <strong>HG</strong>Mubarak
          </p>
          {me?.tenant && <span className="shell__tenant">{me.tenant.name}</span>}
        </div>
        {me && (
          <div className="shell__user">
            <LanguageSwitch tone="dark" />
            <span className="shell__avatar" aria-hidden="true">
              {initials(me.full_name)}
            </span>
            <p className="shell__hello">
              {t.shell.hello(me.first_name)}
              <small>{me.is_platform ? t.shell.platformRole : (me.role ? roleName(t, me.role) : "")}</small>
            </p>
            <button type="button" className="shell__logout" aria-label={t.shell.logout} onClick={() => void signOut()}>
              <Icon name="logout" size={20} />
              <span>{t.shell.logout}</span>
            </button>
          </div>
        )}
      </header>
      <div className="shell__body">
        <nav aria-label={t.shell.menu} className="shell__nav">
          {NAV.filter((item) => (item.soon && !me?.is_platform) || allowed.includes(item.key as Page)).map((item) =>
            item.soon ? (
              <span key={item.key} className="shell__link shell__link--soon" aria-disabled="true">
                <Icon name={item.icon} />
                <span className="shell__label">{t.shell.nav[item.key]}</span>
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
                <Icon name={item.icon} />
                <span className="shell__label">{t.shell.nav[item.key]}</span>
              </button>
            ),
          )}
        </nav>
        <main className="shell__main">{children}</main>
      </div>
    </div>
  );
}
