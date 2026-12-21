import { useCallback, useEffect, useMemo, useState } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { roleName } from "../../lib/roleName";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { ActionCode, Me, ModuleCode, Permissions } from "../auth/types";
import type { Catalogue, RoleRow } from "./types";

const key = (module: ModuleCode, action: ActionCode) => `${module}:${action}`;

function toSet(permissions: Permissions): Set<string> {
  const set = new Set<string>();
  for (const [module, actions] of Object.entries(permissions)) {
    for (const action of actions) {
      set.add(key(module as ModuleCode, action));
    }
  }
  return set;
}

/** Grille des droits d'un rôle, selon la maquette validée du lot 0. */
export function RolesTab({ me }: { me: Me }) {
  const t = useT();
  const editable = me.role?.is_admin ?? false;
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [grid, setGrid] = useState<Set<string>>(new Set());
  const [children, setChildren] = useState(true);
  const [copyName, setCopyName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const f = useFieldErrors();

  const load = useCallback(
    async (focus?: string) => {
      try {
        const [cat, list] = await Promise.all([api.get<Catalogue>("/roles/catalogue"), api.get<RoleRow[]>("/roles")]);
        setCatalogue(cat);
        setRoles(list);
        const role = list.find((r) => r.id === focus) ?? list.find((r) => !r.is_admin) ?? list[0];
        if (role) {
          setSelected(role.id);
          setGrid(toSet(role.permissions));
          setChildren(role.include_children);
        }
      } catch (err) {
        setError(errorMessage(t, err));
      }
    },
    [t],
  );

  // Synchronisation avec le serveur à l'ouverture de l'onglet.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  const role = roles.find((r) => r.id === selected) ?? null;
  const dirty = useMemo(() => {
    if (!role) {
      return false;
    }
    const saved = toSet(role.permissions);
    return saved.size !== grid.size || [...grid].some((k) => !saved.has(k)) || children !== role.include_children;
  }, [role, grid, children]);

  function pick(target: RoleRow) {
    setSelected(target.id);
    setGrid(toSet(target.permissions));
    setChildren(target.include_children);
    setCopyName(null);
    setError(null);
    setNotice(null);
  }

  function toggle(module: ModuleCode, action: ActionCode) {
    setGrid((current) => {
      const next = new Set(current);
      const k = key(module, action);
      if (next.has(k)) {
        next.delete(k);
      } else {
        next.add(k);
      }
      return next;
    });
  }

  async function save() {
    if (!role) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const permissions = [...grid].map((k) => {
        const [module, action] = k.split(":");
        return { module, action };
      });
      await api.patch(`/roles/${role.id}`, { permissions, include_children: children });
      await load(role.id);
      setNotice(t.roles.saved);
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    if (!role || !copyName) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<RoleRow>("/roles", { name: copyName, copy_from: role.code });
      await load(created.id);
      setCopyName(null);
      setNotice(t.roles.copied(created.name));
    } catch (err) {
      if (!f.fromApi(err)) {
        setError(errorMessage(t, err));
      }
    } finally {
      setBusy(false);
    }
  }

  if (!catalogue || !role) {
    return error ? <Message tone="error">{error}</Message> : <output className="ui-hint">{t.common.loading}</output>;
  }

  const locked = !editable || role.is_admin;
  const allowedAction = (action: ActionCode) => !role.read_only || catalogue.read_only_actions.includes(action);

  return (
    <div className="rol">
      <fieldset className="rol-chips">
        <legend className="sr-only">{t.roles.pick}</legend>
        {roles.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={item.id === role.id}
            className={item.id === role.id ? "rol-chip rol-chip--on" : "rol-chip"}
            onClick={() => pick(item)}
          >
            {roleName(t, item)}
          </button>
        ))}
      </fieldset>

      {error && <Message tone="error">{error}</Message>}
      {notice && <Message tone="ok">{notice}</Message>}

      <section className="ui-card ui-card--pad rol-card" aria-label={roleName(t, role)}>
        <div className="rol-head">
          <div>
            <h2>{roleName(t, role)}</h2>
            <p className="ui-hint">{t.roles.intro}</p>
            <p className="rol-tags">
              {role.read_only && <span className="ui-badge ui-badge--off ui-badge--sm">{t.roles.readOnlyBadge}</span>}
              {role.pin_allowed && <span className="ui-badge ui-badge--off ui-badge--sm">{t.roles.pinBadge}</span>}
            </p>
          </div>
          {editable && !copyName && (
            <button type="button" className="ui-btn" onClick={() => setCopyName("")}>
              <Icon name="plus" size={20} />
              {t.roles.copy}
            </button>
          )}
        </div>

        {copyName !== null && (
          <form className="rol-copy ui-enter" noValidate onSubmit={f.submit(() => void copy())}>
            <div className="ui-field">
              <label className="ui-field__label">
              {t.roles.copyName}
              <input className="ui-input" required minLength={2} maxLength={80} {...f.field("name")} value={copyName} onChange={(e) => setCopyName(e.target.value)} />
              </label>
              {f.error("name")}
            </div>
            <div className="ui-actions">
              <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
                {t.roles.copyCreate}
              </button>
              <button type="button" className="ui-btn" onClick={() => setCopyName(null)}>
                {t.common.cancel}
              </button>
            </div>
          </form>
        )}

        {role.is_admin && <p className="ui-box">{t.roles.adminNote}</p>}
        {!role.is_admin && role.read_only && <p className="ui-box">{t.roles.readOnlyNote}</p>}
        {!editable && <p className="ui-box">{t.roles.viewOnly}</p>}

        <div className="rol-scroll">
          <table className="rol-grid">
            <thead>
              <tr>
                <th scope="col">{t.roles.part}</th>
                {catalogue.actions.map((action) => (
                  <th scope="col" key={action}>
                    {t.rights.actions[action]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {catalogue.modules.map((module) => (
                <tr key={module}>
                  <th scope="row">{t.rights.modules[module]}</th>
                  {catalogue.actions.map((action) => {
                    const on = role.is_admin || grid.has(key(module, action));
                    const disabled = locked || !allowedAction(action);
                    return (
                      <td key={action}>
                        <label className={disabled ? "rol-check rol-check--off" : "rol-check"}>
                          <input
                            type="checkbox"
                            checked={on}
                            disabled={disabled}
                            aria-label={t.roles.cell(t.rights.modules[module], t.rights.actions[action])}
                            onChange={() => toggle(module, action)}
                          />
                          <span aria-hidden="true">
                            <Icon name="check" size={18} />
                          </span>
                        </label>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="ui-hint">{t.roles.note}</p>

        <div className="rol-bottom">
          <fieldset className="rol-scope" disabled={locked}>
            <legend>{t.roles.scope}</legend>
            <label>
              <input type="radio" name="scope" checked={!children} onChange={() => setChildren(false)} />
              {t.roles.scopeOwn}
            </label>
            <label>
              <input type="radio" name="scope" checked={children} onChange={() => setChildren(true)} />
              {t.roles.scopeChildren}
            </label>
          </fieldset>

          <div className="rol-holders">
            <h3>{t.roles.holders}</h3>
            {role.holders.length === 0 ? (
              <p className="ui-hint">{t.roles.noHolders}</p>
            ) : (
              <ul>
                {role.holders.map((holder) => (
                  <li key={holder.id}>
                    <span>{holder.full_name}</span>
                    <span className="montant ui-hint">{holder.entity_code ?? t.roles.holderEverywhere}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {!locked && (
          <div className="rol-save">
            <button type="button" className="ui-btn ui-btn--primary ui-btn--lg" disabled={busy || !dirty} onClick={() => void save()}>
              {busy ? t.common.saving : t.roles.save}
            </button>
            <p className="ui-hint">{t.roles.auditNote}</p>
          </div>
        )}
      </section>
    </div>
  );
}
