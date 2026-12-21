"""Droits sur la vraie base (exigences DRT) : grille, périmètre, garde-fous."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.user import UserRole
from tests.conftest import MakeClient, MakeUser, login

pytestmark = pytest.mark.db

GERANT = "+221770000031"
RESPONSABLE = "+221770000032"
AUDITEUR = "+221770000033"


def create(api: TestClient, **body: Any) -> str:
    response = api.post("/entites", json=body)
    assert response.status_code == 201, response.text
    code: str = response.json()["code"]
    return code


@pytest.fixture
def org(api: TestClient) -> dict[str, str]:
    """Deux pays, une boutique mère par pays, deux branches au Sénégal, une sous-branche."""
    root = create(api, type="societe_mere", name="Groupe")
    sn = create(api, parent_code=root, type="pays", name="Sénégal", country_code="SN")
    gn = create(api, parent_code=root, type="pays", name="Guinée", country_code="GN")
    bm = create(api, parent_code=sn, type="boutique_mere", name="BM Dakar")
    bm_gn = create(api, parent_code=gn, type="boutique_mere", name="BM Conakry")
    b1 = create(api, parent_code=bm, type="branche", name="Branche 1")
    b2 = create(api, parent_code=bm, type="branche", name="Branche 2")
    s1 = create(api, parent_code=b1, type="sous_branche", name="Sous-branche 1")
    return {"root": root, "sn": sn, "bm": bm, "bm_gn": bm_gn, "b1": b1, "b2": b2, "s1": s1}


def role_id(api: TestClient, code: str) -> str:
    """Identifiant d'un rôle de l'organisation de l'administrateur connecté."""
    role_id: str = next(r["id"] for r in api.get("/roles").json() if r["code"] == code)
    return role_id


def actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


# ---------- profil ----------


def test_admin_profile_has_every_right(api: TestClient) -> None:
    me = api.get("/auth/moi").json()
    assert me["role"]["is_admin"] is True
    assert me["permissions"]["utilisateurs"] == [
        "lire",
        "creer",
        "modifier",
        "supprimer",
        "valider",
        "exporter",
    ]
    assert len(me["permissions"]) == 9


def test_catalogue_lists_modules_and_actions(api: TestClient) -> None:
    body = api.get("/roles/catalogue").json()
    assert body["modules"][0] == "organisation"
    assert body["actions"] == ["lire", "creer", "modifier", "supprimer", "valider", "exporter"]
    assert set(body["read_only_actions"]) == {"lire", "exporter"}


def test_default_roles_follow_the_validated_mockup(api: TestClient) -> None:
    roles = {r["code"]: r for r in api.get("/roles").json()}
    assert {"admin", "responsable_bm", "gerant", "caissier", "auditeur"} <= roles.keys()
    assert roles["gerant"]["permissions"]["caisses"] == [
        "lire",
        "creer",
        "modifier",
        "valider",
        "exporter",
    ]
    assert roles["gerant"]["permissions"]["organisation"] == ["lire"]
    assert "audit" not in roles["gerant"]["permissions"]
    assert roles["caissier"]["pin_allowed"] is True
    assert roles["caissier"]["include_children"] is False
    assert roles["auditeur"]["read_only"] is True


# ---------- périmètre ----------


def test_scoped_user_sees_only_its_branch(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    make_user(GERANT, UserRole.GERANT, entity_code=org["b1"])
    gerant = login(client_factory(), GERANT)
    codes = [e["code"] for e in gerant.get("/entites").json()]
    assert codes == [org["b1"], org["s1"]]
    assert gerant.get(f"/entites/{org['b2']}").status_code == 404
    detail = gerant.get(f"/entites/{org['b1']}").json()
    assert [r["code"] for r in detail["lineage"]] == [org["b1"]]
    assert [c["code"] for c in detail["children"]] == [org["s1"]]


def test_cashier_scope_excludes_sub_branches(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    make_user("+221770000034", UserRole.CAISSIER, entity_code=org["b1"])
    cashier = login(client_factory(), "+221770000034")
    assert [e["code"] for e in cashier.get("/entites").json()] == [org["b1"]]


def test_rights_grid_controls_writes(
    api: TestClient,
    org: dict[str, str],
    client_factory: MakeClient,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    make_user(GERANT, UserRole.GERANT, entity_code=org["b1"])
    gerant = login(client_factory(), GERANT)
    body = {"parent_code": org["b1"], "type": "sous_branche", "name": "Nouvelle"}
    assert gerant.post("/entites", json=body).status_code == 403

    # L'administrateur coche « Organisation : Créer » pour les gérants : effet immédiat.
    grid = api.get("/roles").json()
    gerant_role = next(r for r in grid if r["code"] == "gerant")
    permissions = [
        {"module": m, "action": a} for m, acts in gerant_role["permissions"].items() for a in acts
    ]
    permissions.append({"module": "organisation", "action": "creer"})
    response = api.patch(f"/roles/{gerant_role['id']}", json={"permissions": permissions})
    assert response.status_code == 200
    assert response.json()["permissions"]["organisation"] == ["lire", "creer"]
    assert actions(db_session)[-1] == "role.modifier"

    assert gerant.post("/entites", json=body).status_code == 201
    outside = {"parent_code": org["b2"], "type": "sous_branche", "name": "Ailleurs"}
    assert gerant.post("/entites", json=outside).status_code == 404
    root = {"type": "societe_mere", "name": "Autre groupe"}
    assert gerant.post("/entites", json=root).status_code == 403


def test_responsable_manages_its_boutique_mere_only(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    make_user(RESPONSABLE, UserRole.RESPONSABLE, entity_code=org["bm"])
    resp = login(client_factory(), RESPONSABLE)
    created = resp.post(
        "/entites", json={"parent_code": org["bm"], "type": "branche", "name": "B3"}
    )
    assert created.status_code == 201
    other = {"parent_code": org["bm_gn"], "type": "branche", "name": "Conakry 1"}
    assert resp.post("/entites", json=other).status_code == 404


# ---------- rôles ----------


def test_only_super_admin_edits_roles(
    api: TestClient,
    org: dict[str, str],
    client_factory: MakeClient,
    make_user: MakeUser,
    db_session: Session,
) -> None:
    make_user(RESPONSABLE, UserRole.RESPONSABLE, entity_code=org["bm"])
    resp = login(client_factory(), RESPONSABLE)
    assert resp.get("/roles").status_code == 200
    gerant_id = role_id(api, "gerant")
    assert resp.patch(f"/roles/{gerant_id}", json={"name": "Chef"}).status_code == 403
    admin_id = role_id(api, "admin")
    locked = api.patch(f"/roles/{admin_id}", json={"permissions": []})
    assert locked.status_code == 403
    assert "tous les droits" in locked.json()["detail"]


def test_read_only_role_refuses_write_actions(api: TestClient, db_session: Session) -> None:
    auditor_id = role_id(api, "auditeur")
    refused = api.patch(
        f"/roles/{auditor_id}", json={"permissions": [{"module": "caisses", "action": "creer"}]}
    )
    assert refused.status_code == 422
    assert "lecture seule" in refused.json()["detail"]
    ok = api.patch(
        f"/roles/{auditor_id}", json={"permissions": [{"module": "caisses", "action": "lire"}]}
    )
    assert ok.json()["permissions"] == {"caisses": ["lire"]}


def test_copy_role_and_rename(api: TestClient, db_session: Session) -> None:
    copy = api.post("/roles", json={"name": "Gérant adjoint", "copy_from": "gerant"})
    assert copy.status_code == 201
    body = copy.json()
    assert body["code"] == "gerant_adjoint"
    assert body["is_system"] is False
    gerant = next(r for r in api.get("/roles").json() if r["code"] == "gerant")
    assert body["permissions"] == gerant["permissions"]
    assert (
        api.post("/roles", json={"name": "gérant ADJOINT", "copy_from": "gerant"}).status_code
        == 409
    )
    assert api.post("/roles", json={"name": "Nouveau", "copy_from": "inconnu"}).status_code == 404
    renamed = api.patch(f"/roles/{body['id']}", json={"name": "Adjoint", "include_children": False})
    assert renamed.json()["name"] == "Adjoint"
    assert renamed.json()["include_children"] is False
    assert api.patch(f"/roles/{body['id']}", json={"name": "Caissier"}).status_code == 409
    ghost = "00000000-0000-0000-0000-000000000000"
    assert api.patch(f"/roles/{ghost}", json={"name": "X Y"}).status_code == 404
    assert "role.creer" in actions(db_session)


def test_roles_list_their_holders(
    api: TestClient, org: dict[str, str], make_user: MakeUser
) -> None:
    make_user(GERANT, UserRole.GERANT, entity_code=org["b1"], full_name="Moussa Fall")
    gerant = next(r for r in api.get("/roles").json() if r["code"] == "gerant")
    assert any(
        h["full_name"] == "Moussa Fall" and h["entity_code"] == org["b1"] for h in gerant["holders"]
    )


# ---------- garde-fous sur les comptes ----------


def test_no_privilege_escalation(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    me = make_user(RESPONSABLE, UserRole.RESPONSABLE, entity_code=org["bm"])
    resp = login(client_factory(), RESPONSABLE)

    def new_user(phone: str, role: str, entity: str | None) -> int:
        body = {"phone": phone, "full_name": "Test Test", "role": role, "entity_code": entity}
        return resp.post("/utilisateurs", json=body).status_code

    assert new_user("770000041", "caissier", org["b1"]) == 201
    assert new_user("770000042", "admin", org["b1"]) == 403
    assert new_user("770000043", "auditeur", org["b1"]) == 403  # droits d'audit qu'il n'a pas
    assert new_user("770000044", "caissier", org["bm_gn"]) == 403  # hors périmètre
    assert new_user("770000045", "caissier", None) == 403
    assert resp.patch(f"/utilisateurs/{me.id}", json={"role": "gerant"}).status_code == 403
    assert (
        resp.post(f"/utilisateurs/{me.id}/desactiver", json={"reason": "Test"}).status_code == 403
    )
    admin_id = next(
        u["id"] for u in api.get("/utilisateurs").json() if u["role"]["code"] == "admin"
    )
    assert resp.post(
        f"/utilisateurs/{admin_id}/debloquer", json={"reason": "Test"}
    ).status_code in {403, 404}


def test_scoped_user_list(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    make_user(RESPONSABLE, UserRole.RESPONSABLE, entity_code=org["bm"])
    make_user("+221770000051", UserRole.CAISSIER, entity_code=org["b2"])
    make_user("+221770000052", UserRole.CAISSIER, entity_code=org["bm_gn"])
    resp = login(client_factory(), RESPONSABLE)
    phones = {u["phone"] for u in resp.get("/utilisateurs").json()}
    assert phones == {RESPONSABLE, "+221770000051"}


def test_role_change_applies_at_next_login(
    api: TestClient, org: dict[str, str], client_factory: MakeClient, make_user: MakeUser
) -> None:
    user = make_user(GERANT, UserRole.CAISSIER, entity_code=org["b1"])
    person = login(client_factory(), GERANT)
    response = api.patch(
        f"/utilisateurs/{user.id}",
        json={"role": "gerant", "entity_code": org["bm"], "full_name": "Moussa Fall"},
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["role"]["code"], body["entity_code"], body["full_name"]) == (
        "gerant",
        org["bm"],
        "Moussa Fall",
    )
    assert person.get("/auth/moi").status_code == 401
    login(person, GERANT)
    assert person.get("/auth/moi").json()["role"]["code"] == "gerant"
    assert api.patch(f"/utilisateurs/{user.id}", json={}).status_code == 200
    assert api.patch(f"/utilisateurs/{user.id}", json={"role": "inconnu"}).status_code == 404


def test_deactivated_user_cannot_log_in(
    api: TestClient, client_factory: MakeClient, make_user: MakeUser, db_session: Session
) -> None:
    user = make_user(GERANT, UserRole.CAISSIER)
    person = login(client_factory(), GERANT)
    off = api.post(f"/utilisateurs/{user.id}/desactiver", json={"reason": "Départ"})
    assert off.json()["is_active"] is False
    assert person.get("/auth/moi").status_code == 401
    assert (
        client_factory()
        .post("/auth/connexion", json={"phone": GERANT, "password": "un-mot-de-passe-solide"})
        .status_code
        == 403
    )
    on = api.post(f"/utilisateurs/{user.id}/reactiver", json={"reason": "Retour"})
    assert on.json()["is_active"] is True
    assert {"utilisateur.desactiver", "utilisateur.reactiver"} <= set(actions(db_session))
