import { useState } from "react";
import { PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import type { Me } from "../auth/types";
import { PeopleTab } from "./PeopleTab";
import { RolesTab } from "./RolesTab";
import "./users.css";

type Tab = "people" | "roles";

export function UsersPage({ me }: { me: Me }) {
  const t = useT();
  const [tab, setTab] = useState<Tab>("people");
  const tabs: { key: Tab; label: string }[] = [
    { key: "people", label: t.users.tabPeople },
    { key: "roles", label: t.users.tabRoles },
  ];
  return (
    <div className="ui-page">
      <PageHeader icon="users" title={t.users.title} subtitle={t.users.subtitle} />
      <div className="usr-tabs" role="tablist" aria-label={t.users.title}>
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            id={`tab-${item.key}`}
            aria-selected={tab === item.key}
            aria-controls={`panel-${item.key}`}
            className={tab === item.key ? "usr-tab usr-tab--on" : "usr-tab"}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "people" ? <PeopleTab me={me} /> : <RolesTab me={me} />}
      </div>
    </div>
  );
}
