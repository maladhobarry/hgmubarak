import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, formatPhone } from "../../lib/format";
import { can } from "../../lib/rights";
import type { Me } from "../auth/types";
import { ReasonForm } from "../organisation/EntityForms";
import type { Entity } from "../organisation/types";
import type { Device, RoleRow, UserRow, UserWithPassword } from "./types";

type Panel = "view" | "add" | "edit" | "unlock" | "reset" | "deactivate" | "reactivate" | `revoke:${string}`;

type FormValues = { full_name: string; phone: string; role: string; entity_code: string };

function UserForm({
  title,
  initial,
  roles,
  entities,
  withPhone,
  busy,
  onSubmit,
  onCancel,
}: {
  title: string;
  initial: FormValues;
  roles: RoleRow[];
  entities: Entity[];
  withPhone: boolean;
  busy: boolean;
  onSubmit: (values: FormValues) => void;
  onCancel: () => void;
}) {
  const t = useT();
  const [values, setValues] = useState(initial);
  const set = (field: keyof FormValues) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <form className="ui-form ui-enter" onSubmit={submit} aria-label={title}>
      <h3>{title}</h3>
      <label className="ui-field">
        {t.users.fullName}
        <input className="ui-input" required minLength={2} maxLength={120} value={values.full_name} onChange={set("full_name")} />
      </label>
      {withPhone && (
        <label className="ui-field">
          {t.users.phone}
          <input className="ui-input montant" type="tel" required maxLength={32} value={values.phone} onChange={set("phone")} />
        </label>
      )}
      <label className="ui-field">
        {t.users.role}
        <select className="ui-input" required value={values.role} onChange={set("role")}>
          <option value="" disabled>
            {t.users.chooseRole}
          </option>
          {roles.map((role) => (
            <option key={role.code} value={role.code}>
              {role.name}
            </option>
          ))}
        </select>
      </label>
      <label className="ui-field">
        {t.users.entity}
        <select className="ui-input" value={values.entity_code} onChange={set("entity_code")}>
          <option value="">{t.users.wholeOrganisation}</option>
          {entities.map((entity) => (
            <option key={entity.code} value={entity.code}>
              {"\u2003".repeat(entity.depth)}
              {entity.name} · {entity.code}
            </option>
          ))}
        </select>
      </label>
      <div className="ui-actions">
        <button type="submit" className="ui-btn ui-btn--primary" disabled={busy}>
          {busy ? t.common.saving : t.common.save}
        </button>
        <button type="button" className="ui-btn" onClick={onCancel} disabled={busy}>
          {t.common.cancel}
        </button>
      </div>
    </form>
  );
}

function TemporaryPassword({ user, onClose }: { user: UserWithPassword; onClose: () => void }) {
  const t = useT();
  return (
    <section className="usr-temp ui-enter" aria-labelledby="temp-title">
      <h3 id="temp-title">
        <Icon name="key" />
        {t.users.tempTitle}
      </h3>
      <p className="usr-temp__value montant">{user.temporary_password}</p>
      <p className="ui-hint">{t.users.tempHelp(user.full_name)}</p>
      <button type="button" className="ui-btn ui-btn--primary" onClick={onClose}>
        <Icon name="check" size={20} />
        {t.users.tempDone}
      </button>
    </section>
  );
}

function StatusBadges({ user }: { user: UserRow }) {
  const t = useT();
  return (
    <span className="usr-badges">
      {user.is_active ? (
        <span className="ui-badge ui-badge--ok ui-badge--sm">{t.users.active}</span>
      ) : (
        <span className="ui-badge ui-badge--off ui-badge--sm">{t.users.inactive}</span>
      )}
      {user.locked && <span className="ui-badge ui-badge--ko ui-badge--sm">{t.users.locked}</span>}
      {user.must_change_password && <span className="ui-badge ui-badge--warn ui-badge--sm">{t.users.mustChange}</span>}
    </span>
  );
}

export function PeopleTab({ me }: { me: Me }) {
  const t = useT();
  const rights = {
    create: can(me, "utilisateurs", "creer"),
    edit: can(me, "utilisateurs", "modifier"),
    disable: can(me, "utilisateurs", "supprimer"),
  };
  const [users, setUsers] = useState<UserRow[] | null>(null);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [entities, setEntities] = useState<Entity[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [devices, setDevices] = useState<Device[]>([]);
  const [panel, setPanel] = useState<Panel>("view");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [temporary, setTemporary] = useState<UserWithPassword | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, roleList, entityList] = await Promise.all([
        api.get<UserRow[]>("/utilisateurs"),
        api.get<RoleRow[]>("/roles"),
        can(me, "organisation", "lire") ? api.get<Entity[]>("/entites") : Promise.resolve([]),
      ]);
      setUsers(list);
      setRoles(roleList);
      setEntities(entityList);
    } catch (err) {
      setError(errorMessage(t, err));
      setUsers([]);
    }
  }, [me, t]);

  // Synchronisation avec le serveur à l'ouverture de l'onglet.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  const current = users?.find((u) => u.id === selected) ?? null;

  useEffect(() => {
    if (!current) {
      return undefined;
    }
    let cancelled = false;
    api
      .get<Device[]>(`/utilisateurs/${current.id}/appareils`)
      .then((list) => !cancelled && setDevices(list))
      .catch(() => !cancelled && setDevices([]));
    return () => {
      cancelled = true;
    };
  }, [current]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const digits = needle.replace(/\D/g, "");
    const list = users ?? [];
    return needle === ""
      ? list
      : list.filter((u) => u.full_name.toLowerCase().includes(needle) || (digits !== "" && u.phone.includes(digits)));
  }, [users, query]);

  // On ne propose que les rôles qu'on peut attribuer (le serveur vérifie de toute façon).
  const assignable = useMemo(() => {
    if (me.role.is_admin) {
      return roles;
    }
    const mine = me.permissions;
    return roles.filter(
      (role) =>
        !role.is_admin &&
        Object.entries(role.permissions).every(([module, actions]) =>
          actions.every((action) => mine[module as keyof typeof mine]?.includes(action)),
        ),
    );
  }, [roles, me]);

  function choose(id: string) {
    setSelected(id);
    setPanel("view");
    setError(null);
    setNotice(null);
    setTemporary(null);
  }

  async function run(action: () => Promise<UserRow | UserWithPassword | null>, success: string | null) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await action();
      await load();
      setPanel("view");
      if (result && "temporary_password" in result) {
        setTemporary(result);
      }
      if (result) {
        setSelected(result.id);
      }
      setNotice(success);
      if (current) {
        setDevices(await api.get<Device[]>(`/utilisateurs/${current.id}/appareils`).catch(() => []));
      }
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  }

  const reason = (path: string, success: string) => (text: string) =>
    current && run(() => api.post<UserRow | UserWithPassword>(`/utilisateurs/${current.id}/${path}`, { reason: text }), success);

  if (users === null) {
    return <output className="ui-hint">{t.common.loading}</output>;
  }

  const isSelf = current?.id === me.id;
  const emptyForm: FormValues = { full_name: "", phone: "", role: "", entity_code: me.entity?.code ?? "" };

  return (
    <div className="usr">
      {error && <Message tone="error">{error}</Message>}
      {notice && <Message tone="ok">{notice}</Message>}

      <div className="usr-columns">
        <section className="ui-card usr-list" aria-label={t.users.listLabel}>
          <div className="usr-list__head">
            <label className="ui-field usr-search">
              <span className="sr-only">{t.users.search}</span>
              <span className="ui-input-group">
                <span className="ui-input-icon ui-input-icon--lead">
                  <Icon name="search" size={20} />
                </span>
                <input type="search" placeholder={t.users.search} value={query} onChange={(e) => setQuery(e.target.value)} />
              </span>
            </label>
            {rights.create && (
              <button
                type="button"
                className="ui-btn ui-btn--primary"
                onClick={() => {
                  setSelected(null);
                  setPanel("add");
                  setTemporary(null);
                  setNotice(null);
                }}
              >
                <Icon name="plus" size={20} />
                {t.users.add}
              </button>
            )}
          </div>
          {users.length === 0 && <p className="ui-hint usr-pad">{t.users.empty}</p>}
          {users.length > 0 && visible.length === 0 && <p className="ui-hint usr-pad">{t.users.noMatch(query)}</p>}
          <ul>
            {visible.map((user) => (
              <li key={user.id}>
                <button
                  type="button"
                  className={user.id === selected ? "usr-row usr-row--on" : "usr-row"}
                  aria-current={user.id === selected ? "true" : undefined}
                  onClick={() => choose(user.id)}
                >
                  <span className={user.is_active ? "usr-avatar" : "usr-avatar usr-avatar--off"} aria-hidden="true">
                    {user.full_name
                      .split(/\s+/)
                      .slice(0, 2)
                      .map((part) => part[0]?.toUpperCase())
                      .join("")}
                  </span>
                  <span className="usr-row__text">
                    <span className="usr-row__name">{user.full_name}</span>
                    <span className="usr-row__meta">
                      {user.role.name} · {user.entity_name ?? t.users.wholeOrganisation}
                    </span>
                  </span>
                  <StatusBadges user={user} />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <div className="usr-side">
          {temporary && <TemporaryPassword user={temporary} onClose={() => setTemporary(null)} />}

          {panel === "add" && rights.create && (
            <section className="ui-card ui-card--pad">
              <UserForm
                title={t.users.addTitle}
                initial={emptyForm}
                roles={assignable}
                entities={entities}
                withPhone
                busy={busy}
                onCancel={() => setPanel("view")}
                onSubmit={(values) =>
                  void run(
                    () =>
                      api.post<UserWithPassword>("/utilisateurs", {
                        ...values,
                        entity_code: values.entity_code || null,
                      }),
                    t.users.created(values.full_name),
                  )
                }
              />
            </section>
          )}

          {current && panel !== "add" && (
            <section className="ui-card ui-card--pad usr-detail" aria-label={current.full_name} key={current.id}>
              <div className="usr-detail__head">
                <span className={current.is_active ? "usr-avatar usr-avatar--lg" : "usr-avatar usr-avatar--lg usr-avatar--off"} aria-hidden="true">
                  {current.full_name
                    .split(/\s+/)
                    .slice(0, 2)
                    .map((part) => part[0]?.toUpperCase())
                    .join("")}
                </span>
                <div>
                  <h2>{current.full_name}</h2>
                  <p className="montant usr-phone">{formatPhone(current.phone)}</p>
                  <StatusBadges user={current} />
                </div>
              </div>

              <dl className="usr-facts">
                <div>
                  <dt>{t.users.role}</dt>
                  <dd>{current.role.name}</dd>
                </div>
                <div>
                  <dt>{t.users.entity}</dt>
                  <dd>{current.entity_name ?? t.users.wholeOrganisation}</dd>
                </div>
                <div>
                  <dt>{t.users.lastLogin}</dt>
                  <dd className={current.last_login_at ? "montant" : undefined}>
                    {current.last_login_at ? formatDateTime(current.last_login_at) : t.users.never}
                  </dd>
                </div>
              </dl>

              {isSelf && <p className="ui-box">{t.users.selfNote}</p>}

              {panel === "view" && (rights.edit || rights.disable) && (
                <div className="ui-actions">
                  {rights.edit && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("edit")}>
                      <Icon name="edit" size={20} />
                      {t.users.edit}
                    </button>
                  )}
                  {rights.edit && current.locked && (
                    <button type="button" className="ui-btn ui-btn--primary" onClick={() => setPanel("unlock")}>
                      <Icon name="lock" size={20} />
                      {t.users.unlock}
                    </button>
                  )}
                  {rights.edit && !isSelf && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("reset")}>
                      <Icon name="key" size={20} />
                      {t.users.reset}
                    </button>
                  )}
                  {rights.disable && !isSelf && current.is_active && (
                    <button type="button" className="ui-btn ui-btn--danger" onClick={() => setPanel("deactivate")}>
                      <Icon name="power" size={20} />
                      {t.users.deactivate}
                    </button>
                  )}
                  {rights.edit && !current.is_active && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("reactivate")}>
                      <Icon name="power" size={20} />
                      {t.users.reactivate}
                    </button>
                  )}
                </div>
              )}

              {panel === "edit" && (
                <UserForm
                  title={t.users.editTitle}
                  initial={{
                    full_name: current.full_name,
                    phone: current.phone,
                    role: current.role.code,
                    entity_code: current.entity_code ?? "",
                  }}
                  roles={isSelf ? roles.filter((r) => r.code === current.role.code) : assignable}
                  entities={entities}
                  withPhone={false}
                  busy={busy}
                  onCancel={() => setPanel("view")}
                  onSubmit={(values) =>
                    void run(
                      () =>
                        api.patch<UserRow>(
                          `/utilisateurs/${current.id}`,
                          isSelf
                            ? { full_name: values.full_name }
                            : { full_name: values.full_name, role: values.role, entity_code: values.entity_code || null },
                        ),
                      t.users.saved,
                    )
                  }
                />
              )}
              {panel === "unlock" && (
                <ReasonForm title={t.users.unlock} help={t.users.unlockHelp} confirmLabel={t.users.unlock} busy={busy} onSubmit={reason("debloquer", t.users.unlocked)} onCancel={() => setPanel("view")} />
              )}
              {panel === "reset" && (
                <ReasonForm title={t.users.reset} help={t.users.resetHelp} confirmLabel={t.users.reset} busy={busy} onSubmit={reason("reinitialiser", t.users.saved)} onCancel={() => setPanel("view")} />
              )}
              {panel === "deactivate" && (
                <ReasonForm title={t.users.deactivate} help={t.users.deactivateHelp} confirmLabel={t.users.deactivate} busy={busy} onSubmit={reason("desactiver", t.users.deactivated)} onCancel={() => setPanel("view")} />
              )}
              {panel === "reactivate" && (
                <ReasonForm title={t.users.reactivate} help={t.users.reactivateHelp} confirmLabel={t.users.reactivate} busy={busy} onSubmit={reason("reactiver", t.users.reactivated)} onCancel={() => setPanel("view")} />
              )}

              <div className="usr-devices">
                <h3>
                  <Icon name="phone" />
                  {t.users.devices}
                </h3>
                {devices.length === 0 ? (
                  <p className="ui-hint">{t.users.noDevices}</p>
                ) : (
                  <ul>
                    {devices.map((device) => (
                      <li key={device.id}>
                        <div className="usr-device">
                          <span>
                            <strong>{device.name}</strong>
                            <span className="ui-hint">{t.users.deviceAdded(formatDateTime(device.created_at))}</span>
                          </span>
                          {device.revoked ? (
                            <span className="ui-badge ui-badge--off ui-badge--sm">{t.users.deviceRevoked}</span>
                          ) : device.pin_locked ? (
                            <span className="ui-badge ui-badge--ko ui-badge--sm">{t.users.devicePinLocked}</span>
                          ) : null}
                          {rights.edit && !device.revoked && panel === "view" && (
                            <button type="button" className="ui-btn ui-btn--danger usr-device__btn" onClick={() => setPanel(`revoke:${device.id}`)}>
                              {t.users.revoke}
                            </button>
                          )}
                        </div>
                        {panel === `revoke:${device.id}` && (
                          <ReasonForm
                            title={t.users.revoke}
                            help={t.users.revokeHelp}
                            confirmLabel={t.users.revoke}
                            busy={busy}
                            onSubmit={(text) =>
                              void run(async () => {
                                await api.post(`/utilisateurs/appareils/${device.id}/retirer`, { reason: text });
                                return null;
                              }, t.users.revoked)
                            }
                            onCancel={() => setPanel("view")}
                          />
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
