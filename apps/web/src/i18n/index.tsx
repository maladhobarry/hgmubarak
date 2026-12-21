import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { setApiLanguage } from "../lib/api";
import { en } from "./en";
import { fr, type Messages } from "./fr";

export type Language = "fr" | "en";

export const LANGUAGES: Language[] = ["fr", "en"];

const CATALOGS: Record<Language, Messages> = { fr, en };
const STORAGE_KEY = "hgm.lang";

/** Langue de départ : celle choisie la dernière fois sur cet appareil, sinon le français. */
function initialLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "fr" || saved === "en") {
      return saved;
    }
  } catch {
    // Stockage indisponible (navigation privée) : on continue sans.
  }
  return "fr";
}

type LanguageState = { language: Language; setLanguage: (language: Language) => void };

const I18nContext = createContext<Messages>(fr);
const LanguageContext = createContext<LanguageState>({ language: "fr", setLanguage: () => undefined });

/** Fournit les textes de la langue choisie à toute l'interface. */
export function I18nProvider({ language: forced, children }: { language?: Language; children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(() => forced ?? initialLanguage());
  // Avant toute requête des composants enfants : les messages du serveur suivent la langue.
  setApiLanguage(language);

  // Le navigateur et les lecteurs d'écran connaissent la langue de la page.
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const setLanguage = useCallback((next: Language) => {
    setLanguageState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Pas grave : la langue vaut pour cette visite.
    }
  }, []);

  const value = useMemo(() => ({ language, setLanguage }), [language, setLanguage]);
  return (
    <LanguageContext.Provider value={value}>
      <I18nContext.Provider value={CATALOGS[language]}>{children}</I18nContext.Provider>
    </LanguageContext.Provider>
  );
}

/** Textes de l'interface : `const t = useT(); t.login.title`. */
export function useT(): Messages {
  return useContext(I18nContext);
}

export function useLanguage(): LanguageState {
  return useContext(LanguageContext);
}

export type { Messages };
