import { useCallback, useId, useState, type FormEvent } from "react";
import { Icon } from "../components/Icon";
import { useT, type Messages } from "../i18n";
import { ApiError, type FieldProblem } from "./api";

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

/** Message d'un champ refusé par le navigateur (obligatoire, trop court, format…). */
function browserMessage(t: Messages, el: Control): string {
  const v = el.validity;
  if (v.valueMissing) {
    return el instanceof HTMLSelectElement ? t.forms.choose : t.forms.required;
  }
  if (v.tooShort && "minLength" in el) {
    return t.forms.tooShort(el.minLength);
  }
  if (v.tooLong && "maxLength" in el) {
    return t.forms.tooLong(el.maxLength);
  }
  // Message propre au champ (ex. « Le code a 6 chiffres. »), sinon message général.
  return el.dataset.error ?? t.forms.invalid;
}

/** Message d'un champ refusé par le serveur. */
function serverMessage(t: Messages, problem: FieldProblem): string {
  if (problem.message) {
    return problem.message;
  }
  switch (problem.type) {
    case "missing":
      return t.forms.required;
    case "string_too_short":
      return problem.limit ? t.forms.tooShort(problem.limit) : t.forms.invalid;
    case "string_too_long":
      return problem.limit ? t.forms.tooLong(problem.limit) : t.forms.invalid;
    default:
      return t.forms.invalid;
  }
}

/**
 * Erreurs affichées SOUS chaque champ, au lieu des bulles du navigateur.
 *
 *   const f = useFieldErrors();
 *   <form noValidate onSubmit={f.submit(send)}>
 *     <input {...f.field("phone")} required />
 *     {f.error("phone")}
 *
 * À l'envoi, chaque champ invalide reçoit son message et le premier prend le focus.
 * Les erreurs du serveur qui nomment un champ (ApiError.fields) s'y affichent aussi.
 */
export function useFieldErrors() {
  const t = useT();
  const prefix = useId();
  const [errors, setErrors] = useState<Record<string, string>>({});

  const idOf = useCallback((name: string) => `${prefix}-${name}-error`, [prefix]);

  const validate = useCallback(
    (form: HTMLFormElement): boolean => {
      const found: Record<string, string> = {};
      let first: Control | null = null;
      for (const element of Array.from(form.elements)) {
        const el = element as Control;
        if (!el.name || !("validity" in el) || el.validity.valid) {
          continue;
        }
        found[el.name] ??= browserMessage(t, el);
        first ??= el;
      }
      setErrors(found);
      first?.focus();
      return first === null;
    },
    [t],
  );

  /** Après une réponse du serveur : vrai si l'erreur a pu être placée sous des champs. */
  const fromApi = useCallback(
    (err: unknown): boolean => {
      if (!(err instanceof ApiError) || Object.keys(err.fields).length === 0) {
        return false;
      }
      setErrors(Object.fromEntries(Object.entries(err.fields).map(([name, p]) => [name, serverMessage(t, p)])));
      return true;
    },
    [t],
  );

  const set = useCallback((name: string, message: string) => setErrors((current) => ({ ...current, [name]: message })), []);

  const clear = useCallback(
    (name: string) =>
      setErrors((current) => {
        if (!(name in current)) {
          return current;
        }
        const next = { ...current };
        delete next[name];
        return next;
      }),
    [],
  );

  /** Attributs à poser sur le champ : nom, état invalide, lien vers le message. */
  const field = (name: string) => ({
    name,
    "aria-invalid": errors[name] ? (true as const) : undefined,
    "aria-describedby": errors[name] ? idOf(name) : undefined,
    onInput: () => clear(name),
  });

  /** Message sous le champ (rien s'il est correct). */
  const error = (name: string) =>
    errors[name] ? (
      <span id={idOf(name)} className="ui-field-error">
        <Icon name="alert" size={16} />
        {errors[name]}
      </span>
    ) : null;

  /** Gestionnaire d'envoi : valide d'abord, n'appelle `action` que si tout est correct. */
  const submit = (action: (form: HTMLFormElement) => void) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (validate(event.currentTarget)) {
      action(event.currentTarget);
    }
  };

  return { errors, field, error, submit, fromApi, set, clear, reset: () => setErrors({}) };
}
