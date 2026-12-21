import { useState } from "react";
import { AppShell, visiblePages, type Page } from "./components/AppShell";
import { AccountPage } from "./features/account/AccountPage";
import { CashPage } from "./features/cash/CashPage";
import { ClientsPage } from "./features/clients/ClientsPage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { FirstPasswordPage } from "./features/auth/ChangePasswordForm";
import { MfaEnrollPage, MfaVerifyPage } from "./features/auth/Mfa";
import { LoginPage } from "./features/auth/LoginPage";
import type { Me } from "./features/auth/types";
import { OrganisationPage } from "./features/organisation/OrganisationPage";
import { PlatformPage } from "./features/platform/PlatformPage";
import { UsersPage } from "./features/users/UsersPage";
import { I18nProvider, useT } from "./i18n";
import { can } from "./lib/rights";

/** Espace de travail d'une personne connectée : repart de l'accueil à chaque connexion. */
function Workspace({ me }: { me: Me }) {
  const [page, setPage] = useState<Page>(() => visiblePages(me)[0] ?? "account");
  return (
    <AppShell page={page} onNavigate={setPage}>
      {page === "organisation" && (
        <OrganisationPage
          rights={{
            create: can(me, "organisation", "creer"),
            edit: can(me, "organisation", "modifier"),
            disable: can(me, "organisation", "supprimer"),
            root: me.entity === null,
          }}
        />
      )}
      {page === "cash" && <CashPage me={me} />}
      {page === "clients" && <ClientsPage me={me} />}
      {page === "settings" && <SettingsPage me={me} />}
      {page === "users" && <UsersPage me={me} />}
      {page === "platform" && <PlatformPage />}
      {page === "account" && <AccountPage />}
    </AppShell>
  );
}

function Gate() {
  const t = useT();
  const { me } = useAuth();

  if (me === undefined) {
    return <output className="app-loading">{t.common.loading}</output>;
  }
  if (me === null) {
    return <LoginPage />;
  }
  if (me.mfa_step === "verify") {
    return <MfaVerifyPage />;
  }
  if (me.mfa_step === "enroll") {
    return <MfaEnrollPage />;
  }
  if (me.must_change_password) {
    return <FirstPasswordPage firstName={me.first_name} />;
  }
  return <Workspace key={me.id} me={me} />;
}

export function App() {
  return (
    <I18nProvider>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </I18nProvider>
  );
}
