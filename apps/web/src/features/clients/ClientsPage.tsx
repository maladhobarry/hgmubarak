import { useCallback, useEffect, useState } from "react";
import { EntityPicker } from "../../components/EntityPicker";
import { Icon } from "../../components/Icon";
import { PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api } from "../../lib/api";
import { formatPhone } from "../../lib/format";
import { can } from "../../lib/rights";
import type { Me } from "../auth/types";
import { asEntities, Tabs, useBoxes } from "../cash/parts";
import type { BoxReference } from "../cash/types";
import { ClientsTab } from "./ClientsTab";
import { PersonsTab } from "./PersonsTab";
import "./clients.css";

type Tab = "clients" | "persons";

/** Clients et crédits (CRE), particuliers (PAR). Les opérations passent par la caisse choisie. */
export function ClientsPage({ me }: { me: Me }) {
  const t = useT();
  const tc = t.finance.clients;
  const [tab, setTab] = useState<Tab>("clients");
  const { boxes, fallback } = useBoxes(me.entity?.code ?? null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [reference, setReference] = useState<BoxReference | null>(null);
  const code = chosen ?? fallback?.code ?? null;

  const load = useCallback(async () => {
    if (!code || !can(me, "caisses", "lire")) {
      return;
    }
    try {
      setReference(await api.get<BoxReference>(`/caisses/${encodeURIComponent(code)}/reference`));
    } catch {
      setReference(null);
    }
  }, [code, me]);

  // Synchronisation avec le serveur : modes et soldes de la caisse utilisée pour les opérations.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  const touched = useCallback(() => void load(), [load]);

  return (
    <div className="ui-page fin">
      <PageHeader
        icon="clients"
        title={tc.title}
        subtitle={tab === "clients" ? tc.subtitle : t.finance.persons.intro}
        aside={
          boxes.length > 1 && code ? (
            <div className="fin-box-picker">
              <EntityPicker
                label={t.finance.cash.boxLabel}
                entities={asEntities(boxes)}
                value={code}
                allowAll={false}
                onChange={setChosen}
              />
            </div>
          ) : undefined
        }
      />
      <Tabs
        label={tc.title}
        tabs={[
          { key: "clients", label: tc.tabClients },
          { key: "persons", label: tc.tabPersons },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "clients" ? (
        <ClientsTab me={me} box={reference} onTouched={touched} />
      ) : (
        <PersonsTab me={me} box={reference} onTouched={touched} />
      )}
    </div>
  );
}

/** Lien d'appel et de rappel WhatsApp : rien n'est envoyé sans l'action de la personne. */
export function ContactButtons({ phone, text }: { phone: string; text: string }) {
  const tc = useT().finance.clients;
  const digits = phone.replace(/\D/g, "");
  return (
    <div className="cli-contact">
      <a className="ui-btn" href={`tel:${phone}`}>
        <Icon name="phone" size={18} />
        {tc.call}
      </a>
      <a className="ui-btn" href={`https://wa.me/${digits}?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer noopener">
        <Icon name="message" size={18} />
        {tc.whatsapp}
      </a>
    </div>
  );
}

export function phoneLabel(phone: string | null): string {
  return phone ? formatPhone(phone) : "";
}

