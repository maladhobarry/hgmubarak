import { AppShell } from "./components/AppShell";
import { OrganisationPage } from "./features/organisation/OrganisationPage";

export function App() {
  return (
    <AppShell>
      <OrganisationPage />
    </AppShell>
  );
}
