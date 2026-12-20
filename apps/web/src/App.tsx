import { useState } from "react";
import { AppShell, type Page } from "./components/AppShell";
import { AccountPage } from "./features/account/AccountPage";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { FirstPasswordPage } from "./features/auth/ChangePasswordForm";
import { LoginPage } from "./features/auth/LoginPage";
import { OrganisationPage } from "./features/organisation/OrganisationPage";
import { I18nProvider, useT } from "./i18n";

/** Espace de travail d'une personne connectée : repart de l'accueil à chaque connexion. */
function Workspace({ isAdmin }: { isAdmin: boolean }) {
  const [page, setPage] = useState<Page>("organisation");
  return (
    <AppShell page={page} onNavigate={setPage}>
      {page === "organisation" ? <OrganisationPage canEdit={isAdmin} /> : <AccountPage />}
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
  if (me.must_change_password) {
    return <FirstPasswordPage firstName={me.first_name} />;
  }
  return <Workspace key={me.id} isAdmin={me.role === "admin"} />;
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
