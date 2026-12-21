import { useCallback, useEffect, useMemo, useState } from "react";
import { Icon } from "../../components/Icon";
import { Message, PageHeader } from "../../components/ui";
import { useT } from "../../i18n";
import { api, ApiError, errorMessage } from "../../lib/api";
import { AddEntityForm, EditEntityForm, ReasonForm, type CreateValues, type UpdateValues } from "./EntityForms";
import { treeGuides } from "./tree";
import type { Entity, EntityDetail } from "./types";
import "./organisation.css";

type Panel = "view" | "add" | "addRoot" | "edit" | "deactivate" | "reactivate";

/** Niveaux proposés pour replier l'arbre : on n'affiche que jusqu'à ce niveau. */
const LEVELS = [
  { depth: 0, key: "societe_mere" },
  { depth: 1, key: "pays" },
  { depth: 2, key: "boutique_mere" },
  { depth: 3, key: "branche" },
] as const;

const ancestors = (code: string) => {
  const parts = code.split("-");
  return parts.slice(1).map((_, i) => parts.slice(0, i + 1).join("-"));
};

export type OrgRights = { create: boolean; edit: boolean; disable: boolean; root: boolean };

/** `rights` : cases cochées dans la grille des droits (module « organisation »). */
export function OrganisationPage({ rights }: { rights: OrgRights }) {
  const canEdit = rights.create || rights.edit || rights.disable;
  const t = useT();
  const errorText = useCallback((error: unknown) => errorMessage(t, error), [t]);
  const [entities, setEntities] = useState<Entity[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<EntityDetail | null>(null);
  const [query, setQuery] = useState("");
  const [panel, setPanel] = useState<Panel>("view");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const loadList = useCallback(async () => {
    try {
      const list = await api.get<Entity[]>("/entites");
      setEntities(list);
      return list;
    } catch (err) {
      setError(errorText(err));
      setEntities([]);
      return [];
    }
  }, [errorText]);

  const loadDetail = useCallback(async (code: string) => {
    try {
      setDetail(await api.get<EntityDetail>(`/entites/${encodeURIComponent(code)}`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [errorText]);

  // Sans choix de l'utilisateur, la fiche affichée est celle de la première entité de l'arbre.
  const current = selected ?? entities?.[0]?.code ?? null;

  // Ces deux effets synchronisent l'écran avec le serveur (système externe) : usage prévu des effets.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (current) {
      // oxlint-disable-next-line react/set-state-in-effect
      void loadDetail(current);
    }
  }, [current, loadDetail]);

  const guides = useMemo(() => treeGuides(entities ?? []), [entities]);
  const filtering = query.trim() !== "";

  // Nombre de descendants de chaque entité (pour « 5 masquées » quand on replie).
  const descendants = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entity of entities ?? []) {
      for (const code of ancestors(entity.code)) {
        counts.set(code, (counts.get(code) ?? 0) + 1);
      }
    }
    return counts;
  }, [entities]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!entities) {
      return [];
    }
    if (needle !== "") {
      return entities.filter((e) => e.code.toLowerCase().includes(needle) || e.name.toLowerCase().includes(needle));
    }
    return entities.filter((e) => !ancestors(e.code).some((code) => collapsed.has(code)));
  }, [entities, query, collapsed]);

  const toggle = (code: string) =>
    setCollapsed((previous) => {
      const next = new Set(previous);
      if (next.has(code)) {
        next.delete(code);
      } else {
        next.add(code);
      }
      return next;
    });

  /** Replie tout ce qui est au niveau choisi ou plus bas ; `null` = tout déplier. */
  const showUpTo = (depth: number | null) =>
    setCollapsed(
      new Set(
        depth === null
          ? []
          : (entities ?? []).filter((e) => e.depth >= depth && descendants.has(e.code)).map((e) => e.code),
      ),
    );

  const levels = LEVELS.filter((level) => (entities ?? []).some((e) => e.depth > level.depth));

  function choose(code: string) {
    setSelected(code);
    setPanel("view");
    setError(null);
    setNotice(null);
  }

  /** Renvoie l'erreur éventuelle : le formulaire place sous ses champs celles qui en nomment un. */
  async function run(action: () => Promise<Entity>, success: (entity: Entity) => string): Promise<unknown> {
    setBusy(true);
    setError(null);
    try {
      const entity = await action();
      await loadList();
      setPanel("view");
      setNotice(success(entity));
      if (entity.code === current) {
        await loadDetail(entity.code);
      } else {
        setSelected(entity.code);
      }
      return null;
    } catch (err) {
      if (!(err instanceof ApiError && Object.keys(err.fields).length > 0)) {
        setError(errorText(err));
      }
      return err;
    } finally {
      setBusy(false);
    }
  }

  const create = (values: CreateValues) =>
    run(
      () =>
        api.post<Entity>("/entites", {
          parent_code: detail?.code ?? null,
          type: detail?.next_child_type ?? "societe_mere",
          ...values,
        }),
      (e) => t.org.created(e.name, e.code),
    );

  const createRoot = (values: CreateValues) =>
    run(
      () => api.post<Entity>("/entites", { parent_code: null, type: "societe_mere", ...values }),
      (e) => t.org.created(e.name, e.code),
    );

  const update = (values: UpdateValues) =>
    run(
      () => api.patch<Entity>(`/entites/${encodeURIComponent(detail?.code ?? "")}`, values),
      () => t.org.updated,
    );

  const setActive = (active: boolean) => (reason: string) =>
    run(
      () =>
        api.post<Entity>(`/entites/${encodeURIComponent(detail?.code ?? "")}/${active ? "reactiver" : "desactiver"}`, {
          reason,
        }),
      () => (active ? t.org.reactivated : t.org.deactivated),
    );

  if (entities === null) {
    return <output className="ui-hint">{t.org.loading}</output>;
  }

  return (
    <div className="ui-page org">
      <PageHeader
        icon="organisation"
        title={t.org.title}
        subtitle={t.org.subtitle}
        aside={
          entities.length > 0 && (
            <div className="org-tools">
              <label className="ui-field org-search">
                {t.org.search}
                <span className="ui-input-group">
                  <span className="ui-input-icon ui-input-icon--lead">
                    <Icon name="search" size={20} />
                  </span>
                  <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
                </span>
              </label>
              {rights.root && rights.create && (
                <button type="button" className="ui-btn" onClick={() => setPanel("addRoot")}>
                  <Icon name="plus" size={20} />
                  {t.org.newRoot}
                </button>
              )}
            </div>
          )
        }
      />

      {panel === "addRoot" && rights.root && rights.create && (
        <section className="ui-card ui-card--pad org-root-form">
          <p className="ui-hint">{t.org.newRootHelp}</p>
          <AddEntityForm
            childType="societe_mere"
            nextCode={null}
            busy={busy}
            onSubmit={createRoot}
            onCancel={() => setPanel("view")}
          />
        </section>
      )}

      {error && <Message tone="error">{error}</Message>}
      {notice && <Message tone="ok">{notice}</Message>}

      {entities.length === 0 ? (
        <section className="ui-card ui-card--pad org-empty">
          <span className="org-empty__icon">
            <Icon name="societe_mere" size={32} />
          </span>
          <h2>{t.org.emptyTitle}</h2>
          <p>{rights.create ? t.org.emptyText : t.org.emptyReadOnly}</p>
          {!rights.create ? null : panel === "add" ? (
            <AddEntityForm
              childType="societe_mere"
              nextCode="SM01"
              busy={busy}
              onSubmit={create}
              onCancel={() => setPanel("view")}
            />
          ) : (
            <button type="button" className="ui-btn ui-btn--primary" onClick={() => setPanel("add")}>
              <Icon name="plus" size={20} />
              {t.org.add.societe_mere}
            </button>
          )}
        </section>
      ) : (
        <div className="org-columns">
          <section aria-label={t.org.tree} className="ui-card org-tree">
            {!filtering && levels.length > 0 && (
              <div className="org-levels">
                <span className="ui-hint">{t.org.showUpTo}</span>
                {levels.map((level) => (
                  <button key={level.key} type="button" className="org-level" onClick={() => showUpTo(level.depth + 1)}>
                    {t.org.levels[level.key]}
                  </button>
                ))}
                <button type="button" className="org-level" onClick={() => showUpTo(null)}>
                  {t.org.levelAll}
                </button>
              </div>
            )}
            {visible.length === 0 && <p className="ui-hint org-tree__empty">{t.org.noMatch(query)}</p>}
            <ul>
              {visible.map((entity) => {
                const isCurrent = entity.code === current;
                return (
                  <li key={entity.code} className="org-row">
                    {!filtering &&
                      guides.get(entity.code)?.map((guide, index) => (
                        <span key={index} className={`org-guide org-guide--${guide}`} aria-hidden="true" />
                      ))}
                    {!filtering &&
                      (descendants.has(entity.code) ? (
                        <button
                          type="button"
                          className={collapsed.has(entity.code) ? "org-fold org-fold--closed" : "org-fold"}
                          aria-expanded={!collapsed.has(entity.code)}
                          aria-label={collapsed.has(entity.code) ? t.org.expand(entity.name) : t.org.collapse(entity.name)}
                          onClick={() => toggle(entity.code)}
                        >
                          <Icon name="chevron" size={18} />
                        </button>
                      ) : (
                        <span className="org-fold org-fold--leaf" aria-hidden="true" />
                      ))}
                    <button
                      type="button"
                      onClick={() => choose(entity.code)}
                      aria-current={isCurrent ? "true" : undefined}
                      className={isCurrent ? "org-node org-node--selected" : "org-node"}
                    >
                      <span className={`org-node__icon org-node__icon--${entity.type}`}>
                        <Icon name={entity.type} size={20} />
                      </span>
                      <span className="org-node__text">
                        <span className="org-node__name">
                          {entity.name}
                          {!entity.is_active && (
                            <span className="ui-badge ui-badge--off ui-badge--sm">{t.org.inactiveBadge}</span>
                          )}
                        </span>
                        <span className="montant org-node__code">
                          {entity.code}
                          {!filtering && collapsed.has(entity.code) && (
                            <span className="org-hidden"> · {t.org.hiddenCount(descendants.get(entity.code) ?? 0)}</span>
                          )}
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>

          {detail && (
            <section aria-label={detail.name} className="ui-card org-detail" key={detail.code}>
              <div className="org-detail__head">
                <span className={`org-detail__icon org-node__icon--${detail.type}`}>
                  <Icon name={detail.type} size={28} />
                </span>
                <div className="org-detail__title">
                  <p className="org-kind">{t.org.types[detail.type]}</p>
                  <h2>{detail.name}</h2>
                  <p className="montant org-code">{detail.code}</p>
                </div>
                <span className={detail.is_active ? "ui-badge ui-badge--ok" : "ui-badge ui-badge--off"}>
                  {detail.is_active ? t.org.active : t.org.inactive}
                </span>
              </div>

              {detail.lineage.length > 1 && (
                <nav className="org-lineage" aria-label={t.org.attachedTo.trim()}>
                  <span className="org-kind">{t.org.attachedTo}</span>
                  {detail.lineage.slice(0, -1).map((ref, index) => (
                    <span key={ref.code} className="org-lineage__step">
                      {index > 0 && (
                        <span className="org-lineage__sep" aria-hidden="true">
                          ›
                        </span>
                      )}
                      <button type="button" className="ui-link ui-link--inline" onClick={() => choose(ref.code)}>
                        {ref.name}
                      </button>
                    </span>
                  ))}
                </nav>
              )}

              {panel === "view" && (
                <div className="org-view ui-enter">
                  <dl className="org-facts">
                    <div>
                      <dt>{t.org.manager}</dt>
                      <dd className={detail.manager_name ? undefined : "org-empty-value"}>
                        {detail.manager_name ?? t.common.notProvided}
                      </dd>
                    </div>
                    <div>
                      <dt>{t.org.phone}</dt>
                      <dd className={detail.phone ? "montant" : "org-empty-value"}>{detail.phone ?? t.common.notProvided}</dd>
                    </div>
                    <div>
                      <dt>{t.org.address}</dt>
                      <dd className={detail.address ? undefined : "org-empty-value"}>
                        {detail.address ?? t.common.notProvidedF}
                      </dd>
                    </div>
                    <div>
                      <dt>{t.org.directChildren}</dt>
                      <dd className="montant">{detail.children.length}</dd>
                    </div>
                  </dl>
                  {canEdit ? (
                    <div className="ui-actions">
                      {rights.create && detail.is_active && (
                        <button type="button" className="ui-btn ui-btn--primary" onClick={() => setPanel("add")}>
                          <Icon name="plus" size={20} />
                          {t.org.add[detail.next_child_type]}
                        </button>
                      )}
                      {rights.edit && (
                        <button type="button" className="ui-btn" onClick={() => setPanel("edit")}>
                          <Icon name="edit" size={20} />
                          {t.org.edit}
                        </button>
                      )}
                      {detail.is_active && rights.disable && (
                        <button type="button" className="ui-btn ui-btn--danger" onClick={() => setPanel("deactivate")}>
                          <Icon name="power" size={20} />
                          {t.org.deactivate}
                        </button>
                      )}
                      {!detail.is_active && rights.edit && (
                        <button type="button" className="ui-btn" onClick={() => setPanel("reactivate")}>
                          <Icon name="power" size={20} />
                          {t.org.reactivate}
                        </button>
                      )}
                    </div>
                  ) : (
                    <p className="ui-box org-readonly">
                      <Icon name="lock" size={18} />
                      {t.org.readOnly}
                    </p>
                  )}
                  {rights.create && detail.next_child_code && (
                    <p className="ui-box">
                      {t.org.nextCode}
                      <span className="montant org-code">{detail.next_child_code}</span>
                    </p>
                  )}
                </div>
              )}

              {rights.create && panel === "add" && (
                <AddEntityForm
                  childType={detail.next_child_type}
                  nextCode={detail.next_child_code}
                  busy={busy}
                  onSubmit={create}
                  onCancel={() => setPanel("view")}
                />
              )}
              {rights.edit && panel === "edit" && (
                <EditEntityForm entity={detail} busy={busy} onSubmit={update} onCancel={() => setPanel("view")} />
              )}
              {rights.disable && panel === "deactivate" && (
                <ReasonForm
                  title={t.org.deactivate}
                  help={t.org.deactivateHelp}
                  confirmLabel={t.org.deactivate}
                  busy={busy}
                  onSubmit={setActive(false)}
                  onCancel={() => setPanel("view")}
                />
              )}
              {rights.edit && panel === "reactivate" && (
                <ReasonForm
                  title={t.org.reactivate}
                  help={t.org.reactivateHelp}
                  confirmLabel={t.org.reactivate}
                  busy={busy}
                  onSubmit={setActive(true)}
                  onCancel={() => setPanel("view")}
                />
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
