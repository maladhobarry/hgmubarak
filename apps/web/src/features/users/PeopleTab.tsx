import { useCallback, useEffect, useMemo, useState } from "react";
import { EntityPicker } from "../../components/EntityPicker";
import { Icon } from "../../components/Icon";
import { Message } from "../../components/ui";
import { useT } from "../../i18n";
import { api, ApiError, errorMessage } from "../../lib/api";
import { formatDateTime, formatPhone } from "../../lib/format";
import { can } from "../../lib/rights";
import { roleName } from "../../lib/roleName";
import { useFieldErrors } from "../../lib/useFieldErrors";
import type { Me } from "../auth/types";
import { ReasonForm } from "../organisation/EntityForms";
import type { Entity } from "../organisation/types";
import type { Device, RoleRow, UserRow, UserWithPassword } from "./types";

type Panel =
  | "view"
  | "add"
  | "edit"
  | "unlock"
  | "reset"
  | "deactivate"
  | "reactivate"
  | "resetMfa"
  | "requestDeletion"
  | "approveDeletion"
  | "refuseDeletion"
  | "cancelDeletion"
  | "purge"
  | `revoke:${string}`;

type FormValues = { full_name: string; phone: string; role: string; entity_code: string };

function UserForm({
  title,
  initial,
  roles,
  entities,
  withPhone,
  allowAll,
  busy,
  onSubmit,
  onCancel,
}: {
  title: string;
  initial: FormValues;
  roles: RoleRow[];
  entities: Entity[];
  withPhone: boolean;
  allowAll: boolean;
  busy: boolean;
  onSubmit: (values: FormValues) => Promise<unknown>;
  onCancel: () => void;
}) {
  const t = useT();
  const f = useFieldErrors();
  const [values, setValues] = useState(initial);
  const set = (field: keyof FormValues) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  async function send() {
    f.fromApi(await onSubmit(values));
  }

  return (
    <form className="ui-form ui-enter" noValidate onSubmit={f.submit(() => void send())} aria-label={title}>
      <h3>{title}</h3>
      <div className="ui-field">
        <label className="ui-field__label">
        {t.users.fullName}
        <input className="ui-input" required minLength={2} maxLength={120} {...f.field("full_name")} value={values.full_name} onChange={set("full_name")} />
        </label>
        {f.error("full_name")}
      </div>
      {withPhone && (
        <div className="ui-field">
          <label className="ui-field__label">
          {t.users.phone}
          <input className="ui-input montant" type="tel" required maxLength={32} {...f.field("phone")} value={values.phone} onChange={set("phone")} />
          </label>
          {f.error("phone")}
        </div>
      )}
      <div className="ui-field">
        <label className="ui-field__label">
        {t.users.role}
        <select className="ui-input" required {...f.field("role")} value={values.role} onChange={set("role")}>
          <option value="" disabled>
            {t.users.chooseRole}
          </option>
          {roles.map((role) => (
            <option key={role.code} value={role.code}>
              {roleName(t, role)}
            </option>
          ))}
        </select>
        </label>
        {f.error("role")}
      </div>
      <EntityPicker
        label={t.users.entity}
        entities={entities}
        value={values.entity_code}
        allowAll={allowAll}
        fieldProps={f.field("entity_code")}
        errorNode={f.error("entity_code")}
        onChange={(code) => {
          f.clear("entity_code");
          setValues((current) => ({ ...current, entity_code: code }));
        }}
      />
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

/** Nom à afficher : un compte supprimé n'a plus de nom. */
function useDisplayName() {
  const t = useT();
  return (user: UserRow) => (user.deleted ? t.users.deletedName : user.full_name);
}

function StatusBadges({ user }: { user: UserRow }) {
  const t = useT();
  if (user.deleted) {
    return (
      <span className="usr-badges">
        <span className="ui-badge ui-badge--off ui-badge--sm">{t.users.deletedBadge}</span>
      </span>
    );
  }
  return (
    <span className="usr-badges">
      {user.deletion_requested && (
        <span className="ui-badge ui-badge--ko ui-badge--sm">{t.users.deletionRequestedBadge}</span>
      )}
      {user.mfa_enabled && <span className="ui-badge ui-badge--ok ui-badge--sm">{t.users.mfaBadge}</span>}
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
  const nameOf = useDisplayName();
  const isAdmin = me.role?.is_admin ?? false;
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
  // Heure d'ouverture de l'écran : sert à savoir si la purge est déjà permise.
  const [openedAt] = useState(() => Date.now());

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
    if (me.role?.is_admin) {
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

  async function run(action: () => Promise<UserRow | UserWithPassword | null>, success: string | null): Promise<unknown> {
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
      return null;
    } catch (err) {
      if (!(err instanceof ApiError && Object.keys(err.fields).length > 0)) {
        setError(errorMessage(t, err));
      }
      return err;
    } finally {
      setBusy(false);
    }
  }

  const reason = (path: string, success: string) => (text: string) =>
    run(() => api.post<UserRow | UserWithPassword>(`/utilisateurs/${current?.id ?? ""}/${path}`, { reason: text }), success);

  if (users === null) {
    return <output className="ui-hint">{t.common.loading}</output>;
  }

  const isSelf = current?.id === me.id;
  const pending = users.filter((u) => u.deletion_requested && !u.deleted).length;
  const live = current !== null && !current.deleted;
  const purgeReady = current?.purge_from ? new Date(current.purge_from).getTime() <= openedAt : false;
  const emptyForm: FormValues = { full_name: "", phone: "", role: "", entity_code: me.entity?.code ?? "" };

  return (
    <div className="usr">
      {error && <Message tone="error">{error}</Message>}
      {notice && <Message tone="ok">{notice}</Message>}

      {isAdmin && pending > 0 && (
        <p className="ui-box ui-box--danger usr-pending">
          <Icon name="alert" size={18} />
          {t.users.pendingDeletions(pending)}
        </p>
      )}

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
                    {nameOf(user)
                      .split(/\s+/)
                      .slice(0, 2)
                      .map((part) => part[0]?.toUpperCase())
                      .join("")}
                  </span>
                  <span className="usr-row__text">
                    <span className="usr-row__name">{nameOf(user)}</span>
                    <span className="usr-row__meta">
                      {roleName(t, user.role)} · {user.entity_name ?? t.users.wholeOrganisation}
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
                allowAll={me.entity === null}
                busy={busy}
                onCancel={() => setPanel("view")}
                onSubmit={(values) =>
                  run(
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
            <section className="ui-card ui-card--pad usr-detail" aria-label={nameOf(current)} key={current.id}>
              <div className="usr-detail__head">
                <span className={current.is_active ? "usr-avatar usr-avatar--lg" : "usr-avatar usr-avatar--lg usr-avatar--off"} aria-hidden="true">
                  {nameOf(current)
                    .split(/\s+/)
                    .slice(0, 2)
                    .map((part) => part[0]?.toUpperCase())
                    .join("")}
                </span>
                <div>
                  <h2>{nameOf(current)}</h2>
                  {!current.deleted && <p className="montant usr-phone">{formatPhone(current.phone)}</p>}
                  <StatusBadges user={current} />
                </div>
              </div>

              <dl className="usr-facts">
                <div>
                  <dt>{t.users.role}</dt>
                  <dd>{roleName(t, current.role)}</dd>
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

              {current.deletion_requested && !current.deleted && current.deletion_reason && (
                <p className="ui-box ui-box--danger">{t.users.deletionPending(current.deletion_reason)}</p>
              )}
              {current.deleted && (
                <p className="ui-box">
                  {current.purged
                    ? t.users.purgedNote
                    : `${t.users.deletedNote} ${current.purge_from ? t.users.purgeFrom(formatDateTime(current.purge_from)) : ""}`}
                </p>
              )}

              {panel === "view" && live && (rights.edit || rights.disable) && (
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
                  {rights.edit && !isSelf && current.mfa_enabled && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("resetMfa")}>
                      <Icon name="phone" size={20} />
                      {t.users.resetMfa}
                    </button>
                  )}
                  {rights.disable && !isSelf && current.is_active && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("deactivate")}>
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
                  {rights.disable && !isSelf && !current.deletion_requested && (
                    <button type="button" className="ui-btn ui-btn--danger" onClick={() => setPanel("requestDeletion")}>
                      <Icon name="alert" size={20} />
                      {t.users.requestDeletion}
                    </button>
                  )}
                  {isAdmin && !isSelf && current.deletion_requested && (
                    <button type="button" className="ui-btn ui-btn--danger-solid" onClick={() => setPanel("approveDeletion")}>
                      <Icon name="check" size={20} />
                      {t.users.approveDeletion}
                    </button>
                  )}
                  {isAdmin && current.deletion_requested && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("refuseDeletion")}>
                      {t.users.refuseDeletion}
                    </button>
                  )}
                  {rights.edit && !isAdmin && current.deletion_requested && (
                    <button type="button" className="ui-btn" onClick={() => setPanel("cancelDeletion")}>
                      {t.users.cancelDeletion}
                    </button>
                  )}
                </div>
              )}
              {panel === "view" && isAdmin && current.deleted && !current.purged && (
                <div className="ui-actions">
                  <button type="button" className="ui-btn ui-btn--danger" disabled={!purgeReady} onClick={() => setPanel("purge")}>
                    {t.users.purge}
                  </button>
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
                  allowAll={me.entity === null}
                  busy={busy}
                  onCancel={() => setPanel("view")}
                  onSubmit={(values) =>
                    run(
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
              {panel === "resetMfa" && (
                <ReasonForm title={t.users.resetMfa} help={t.users.resetMfaHelp} confirmLabel={t.users.resetMfa} busy={busy} onSubmit={reason("reinitialiser-2fa", t.users.mfaReset)} onCancel={() => setPanel("view")} />
              )}
              {panel === "requestDeletion" && (
                <ReasonForm title={t.users.requestDeletion} help={t.users.requestDeletionHelp} confirmLabel={t.users.requestDeletion} busy={busy} onSubmit={reason("suppression/demander", t.users.deletionRequested)} onCancel={() => setPanel("view")} />
              )}
              {panel === "approveDeletion" && (
                <ReasonForm danger title={t.users.approveDeletion} help={t.users.approveDeletionHelp} confirmLabel={t.users.approveDeletion} busy={busy} onSubmit={reason("suppression/valider", t.users.approved)} onCancel={() => setPanel("view")} />
              )}
              {panel === "refuseDeletion" && (
                <ReasonForm title={t.users.refuseDeletion} help={t.users.refuseDeletionHelp} confirmLabel={t.users.refuseDeletion} busy={busy} onSubmit={reason("suppression/refuser", t.users.refused)} onCancel={() => setPanel("view")} />
              )}
              {panel === "cancelDeletion" && (
                <ReasonForm title={t.users.cancelDeletion} help={t.users.cancelDeletionHelp} confirmLabel={t.users.cancelDeletion} busy={busy} onSubmit={reason("suppression/annuler", t.users.cancelled)} onCancel={() => setPanel("view")} />
              )}
              {panel === "purge" && (
                <ReasonForm danger title={t.users.purge} help={t.users.purgeHelp} confirmLabel={t.users.purge} busy={busy} onSubmit={reason("purger", t.users.purged)} onCancel={() => setPanel("view")} />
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
