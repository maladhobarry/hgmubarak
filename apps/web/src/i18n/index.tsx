import { createContext, useContext, type ReactNode } from "react";
import { fr, type Messages } from "./fr";

export type Language = "fr";

const CATALOGS: Record<Language, Messages> = { fr };

const I18nContext = createContext<Messages>(fr);

/** Fournit les textes de la langue choisie à toute l'interface. */
export function I18nProvider({ language = "fr", children }: { language?: Language; children: ReactNode }) {
  return <I18nContext.Provider value={CATALOGS[language]}>{children}</I18nContext.Provider>;
}

/** Textes de l'interface : `const t = useT(); t.login.title`. */
export function useT(): Messages {
  return useContext(I18nContext);
}

export type { Messages };
