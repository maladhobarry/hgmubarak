import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../../lib/api";
import { AddEntityForm, EditEntityForm, ReasonForm, type CreateValues, type UpdateValues } from "./EntityForms";
import { ADD_LABEL, TYPE_LABEL, type Entity, type EntityDetail } from "./types";
import "./organisation.css";

type Panel = "view" | "add" | "edit" | "deactivate" | "reactivate";

const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "Une erreur inattendue est survenue. Réessayez.";

export function OrganisationPage() {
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
  }, []);

  const loadDetail = useCallback(async (code: string) => {
    try {
      setDetail(await api.get<EntityDetail>(`/entites/${encodeURIComponent(code)}`));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);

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
      (e) => `C'est fait : « ${e.name} » a le code ${e.code}.`,
    );

  const update = (values: UpdateValues) =>
    detail &&
    run(
      () => api.patch<Entity>(`/entites/${encodeURIComponent(detail.code)}`, values),
      () => "Modifications enregistrées.",
    );

  const setActive = (active: boolean) => (reason: string) =>
    detail &&
    run(
      () => api.post<Entity>(`/entites/${encodeURIComponent(detail.code)}/${active ? "reactiver" : "desactiver"}`, { reason }),
      () => (active ? "Entité réactivée." : "Entité désactivée. Elle reste consultable."),
    );

  if (entities === null) {
    return <output>Chargement de l'organisation…</output>;
  }

  return (
    <div className="org">
      <div className="org-head">
        <div>
          <h1>Organisation</h1>
          <p className="org-sub">Chaque code naît du code de son parent. Il ne change jamais.</p>
        </div>
        {entities.length > 0 && (
          <label className="org-search">
            Chercher un code ou un nom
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
          <h2>Aucune organisation pour l'instant</h2>
          <p>Commencez par créer la société mère. Son code sera SM01.</p>
          {panel === "add" ? (
            <AddEntityForm
              childType="societe_mere"
              nextCode="SM01"
              busy={busy}
              onSubmit={create}
              onCancel={() => setPanel("view")}
            />
          ) : (
            <button type="button" className="org-btn org-btn--primary" onClick={() => setPanel("add")}>
              {ADD_LABEL.societe_mere}
            </button>
          )}
        </section>
      ) : (
        <div className="org-columns">
          <section aria-label="Arbre des entités" className="org-card org-tree">
            {visible.length === 0 && <p className="org-note">Aucune entité ne correspond à « {query} ».</p>}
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
                      {!entity.is_active && <span className="org-badge org-badge--off">désactivée</span>}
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
                  <p className="org-kind">{TYPE_LABEL[detail.type]}</p>
                  <h2>{detail.name}</h2>
                  <p className="montant org-code">{detail.code}</p>
                </div>
                <span className={detail.is_active ? "org-badge org-badge--on" : "org-badge org-badge--off"}>
                  {detail.is_active ? "Active" : "Désactivée"}
                </span>
              </div>

              {detail.lineage.length > 1 && (
                <p className="org-lineage">
                  <span className="org-kind">Rattachée à </span>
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
                      <dt>Responsable</dt>
                      <dd>{detail.manager_name ?? "Non renseigné"}</dd>
                    </div>
                    <div>
                      <dt>Téléphone</dt>
                      <dd className={detail.phone ? "montant" : undefined}>{detail.phone ?? "Non renseigné"}</dd>
                    </div>
                    <div>
                      <dt>Adresse</dt>
                      <dd>{detail.address ?? "Non renseignée"}</dd>
                    </div>
                    <div>
                      <dt>Rattachements directs</dt>
                      <dd>{detail.children.length}</dd>
                    </div>
                  </dl>
                  <div className="org-actions">
                    {detail.is_active && (
                      <button type="button" className="org-btn org-btn--primary" onClick={() => setPanel("add")}>
                        {ADD_LABEL[detail.next_child_type]}
                      </button>
                    )}
                    <button type="button" className="org-btn" onClick={() => setPanel("edit")}>
                      Modifier
                    </button>
                    {detail.is_active ? (
                      <button type="button" className="org-btn" onClick={() => setPanel("deactivate")}>
                        Désactiver
                      </button>
                    ) : (
                      <button type="button" className="org-btn" onClick={() => setPanel("reactivate")}>
                        Réactiver
                      </button>
                    )}
                  </div>
                  {detail.next_child_code && (
                    <p className="org-note org-note--box">
                      Prochain code sous cette entité : <span className="montant org-code">{detail.next_child_code}</span>
                    </p>
                  )}
                </>
              )}

              {panel === "add" && (
                <AddEntityForm
                  childType={detail.next_child_type}
                  nextCode={detail.next_child_code}
                  busy={busy}
                  onSubmit={create}
                  onCancel={() => setPanel("view")}
                />
              )}
              {panel === "edit" && (
                <EditEntityForm entity={detail} busy={busy} onSubmit={update} onCancel={() => setPanel("view")} />
              )}
              {panel === "deactivate" && (
                <ReasonForm
                  title="Désactiver"
                  help="L'entité reste consultable avec tout son historique, mais on ne peut plus rien y ajouter."
                  confirmLabel="Désactiver"
                  busy={busy}
                  onSubmit={setActive(false)}
                  onCancel={() => setPanel("view")}
                />
              )}
              {panel === "reactivate" && (
                <ReasonForm
                  title="Réactiver"
                  help="L'entité redevient utilisable."
                  confirmLabel="Réactiver"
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
