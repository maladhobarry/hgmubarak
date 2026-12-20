import { useCallback, useEffect, useMemo, useState } from "react";
import { useT } from "../../i18n";
import { api, errorMessage } from "../../lib/api";
import { AddEntityForm, EditEntityForm, ReasonForm, type CreateValues, type UpdateValues } from "./EntityForms";
import type { Entity, EntityDetail } from "./types";
import "./organisation.css";

type Panel = "view" | "add" | "edit" | "deactivate" | "reactivate";

/** `canEdit` : provisoire, l'administrateur seul (la grille des droits arrive avec DRT). */
export function OrganisationPage({ canEdit }: { canEdit: boolean }) {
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

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!entities || needle === "") {
      return entities ?? [];
    }
    return entities.filter((e) => e.code.toLowerCase().includes(needle) || e.name.toLowerCase().includes(needle));
  }, [entities, query]);

  function choose(code: string) {
    setSelected(code);
    setPanel("view");
    setError(null);
    setNotice(null);
  }

  async function run(action: () => Promise<Entity>, success: (entity: Entity) => string) {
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
    } catch (err) {
      setError(errorText(err));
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

  const update = (values: UpdateValues) =>
    detail &&
    run(
      () => api.patch<Entity>(`/entites/${encodeURIComponent(detail.code)}`, values),
      () => t.org.updated,
    );

  const setActive = (active: boolean) => (reason: string) =>
    detail &&
    run(
      () => api.post<Entity>(`/entites/${encodeURIComponent(detail.code)}/${active ? "reactiver" : "desactiver"}`, { reason }),
      () => (active ? t.org.reactivated : t.org.deactivated),
    );

  if (entities === null) {
    return <output>{t.org.loading}</output>;
  }

  return (
    <div className="org">
      <div className="org-head">
        <div>
          <h1>{t.org.title}</h1>
          <p className="org-sub">{t.org.subtitle}</p>
        </div>
        {entities.length > 0 && (
          <label className="org-search">
            {t.org.search}
            <input type="search" className="montant" value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
        )}
      </div>

      {error && (
        <p role="alert" className="org-msg org-msg--error">
          {error}
        </p>
      )}
      {notice && (
        <output className="org-msg org-msg--ok">{notice}</output>
      )}

      {entities.length === 0 ? (
        <section className="org-card org-empty">
          <h2>{t.org.emptyTitle}</h2>
          <p>{canEdit ? t.org.emptyText : t.org.emptyReadOnly}</p>
          {!canEdit ? null : panel === "add" ? (
            <AddEntityForm
              childType="societe_mere"
              nextCode="SM01"
              busy={busy}
              onSubmit={create}
              onCancel={() => setPanel("view")}
            />
          ) : (
            <button type="button" className="org-btn org-btn--primary" onClick={() => setPanel("add")}>
              {t.org.add.societe_mere}
            </button>
          )}
        </section>
      ) : (
        <div className="org-columns">
          <section aria-label={t.org.tree} className="org-card org-tree">
            {visible.length === 0 && <p className="org-note">{t.org.noMatch(query)}</p>}
            <ul>
              {visible.map((entity) => (
                <li key={entity.code}>
                  <button
                    type="button"
                    onClick={() => choose(entity.code)}
                    aria-current={entity.code === current ? "true" : undefined}
                    className={entity.code === current ? "org-node org-node--selected" : "org-node"}
                    style={{ paddingLeft: `${12 + entity.depth * 22}px` }}
                  >
                    <span className="org-node__name">
                      {entity.name}
                      {!entity.is_active && <span className="org-badge org-badge--off">{t.org.inactiveBadge}</span>}
                    </span>
                    <span className="montant org-node__code">{entity.code}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>

          {detail && (
            <section aria-label={detail.name} className="org-card org-detail">
              <div className="org-detail__head">
                <div>
                  <p className="org-kind">{t.org.types[detail.type]}</p>
                  <h2>{detail.name}</h2>
                  <p className="montant org-code">{detail.code}</p>
                </div>
                <span className={detail.is_active ? "org-badge org-badge--on" : "org-badge org-badge--off"}>
                  {detail.is_active ? t.org.active : t.org.inactive}
                </span>
              </div>

              {detail.lineage.length > 1 && (
                <p className="org-lineage">
                  <span className="org-kind">{t.org.attachedTo}</span>
                  {detail.lineage.slice(0, -1).map((ref, index) => (
                    <span key={ref.code}>
                      {index > 0 && " › "}
                      <button type="button" className="org-link" onClick={() => choose(ref.code)}>
                        {ref.name}
                      </button>
                    </span>
                  ))}
                </p>
              )}

              {panel === "view" && (
                <>
                  <dl className="org-facts">
                    <div>
                      <dt>{t.org.manager}</dt>
                      <dd>{detail.manager_name ?? t.common.notProvided}</dd>
                    </div>
                    <div>
                      <dt>{t.org.phone}</dt>
                      <dd className={detail.phone ? "montant" : undefined}>{detail.phone ?? t.common.notProvided}</dd>
                    </div>
                    <div>
                      <dt>{t.org.address}</dt>
                      <dd>{detail.address ?? t.common.notProvidedF}</dd>
                    </div>
                    <div>
                      <dt>{t.org.directChildren}</dt>
                      <dd>{detail.children.length}</dd>
                    </div>
                  </dl>
                  {canEdit ? (
                  <div className="org-actions">
                    {detail.is_active && (
                      <button type="button" className="org-btn org-btn--primary" onClick={() => setPanel("add")}>
                        {t.org.add[detail.next_child_type]}
                      </button>
                    )}
                    <button type="button" className="org-btn" onClick={() => setPanel("edit")}>
                      {t.org.edit}
                    </button>
                    {detail.is_active ? (
                      <button type="button" className="org-btn" onClick={() => setPanel("deactivate")}>
                        {t.org.deactivate}
                      </button>
                    ) : (
                      <button type="button" className="org-btn" onClick={() => setPanel("reactivate")}>
                        {t.org.reactivate}
                      </button>
                    )}
                  </div>
                  ) : (
                    <p className="org-note org-note--box">{t.org.readOnly}</p>
                  )}
                  {canEdit && detail.next_child_code && (
                    <p className="org-note org-note--box">
                      {t.org.nextCode}
                      <span className="montant org-code">{detail.next_child_code}</span>
                    </p>
                  )}
                </>
              )}

              {canEdit && panel === "add" && (
                <AddEntityForm
                  childType={detail.next_child_type}
                  nextCode={detail.next_child_code}
                  busy={busy}
                  onSubmit={create}
                  onCancel={() => setPanel("view")}
                />
              )}
              {canEdit && panel === "edit" && (
                <EditEntityForm entity={detail} busy={busy} onSubmit={update} onCancel={() => setPanel("view")} />
              )}
              {canEdit && panel === "deactivate" && (
                <ReasonForm
                  title={t.org.deactivate}
                  help={t.org.deactivateHelp}
                  confirmLabel={t.org.deactivate}
                  busy={busy}
                  onSubmit={setActive(false)}
                  onCancel={() => setPanel("view")}
                />
              )}
              {canEdit && panel === "reactivate" && (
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
