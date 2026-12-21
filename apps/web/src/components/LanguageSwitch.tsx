import { LANGUAGES, useLanguage, useT } from "../i18n";
import "./LanguageSwitch.css";

/** Choix de la langue (FR / EN), mémorisé sur cet appareil. */
export function LanguageSwitch({ tone = "light" }: { tone?: "light" | "dark" }) {
  const t = useT();
  const { language, setLanguage } = useLanguage();
  return (
    <fieldset className={`lang lang--${tone}`}>
      <legend className="sr-only">{t.language.label}</legend>
      {LANGUAGES.map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={language === code}
          aria-label={t.language[code]}
          className={language === code ? "lang__btn lang__btn--on" : "lang__btn"}
          onClick={() => setLanguage(code)}
        >
          {code.toUpperCase()}
        </button>
      ))}
    </fieldset>
  );
}
