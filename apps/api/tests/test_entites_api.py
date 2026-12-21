"""Module Organisation sur la vraie base (exigences ORG et COD)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from hgmubarak_api.audit import audit_payload
from hgmubarak_api.db import use_tenant
from hgmubarak_api.models.audit import AuditLog, verify_chain
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.seed import demo_tenant_id, seed

pytestmark = pytest.mark.db


def create(api: TestClient, **body: Any) -> dict[str, Any]:
    response = api.post("/entites", json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


@pytest.fixture
def tree(api: TestClient) -> dict[str, str]:
    """Une organisation complète, avec des codes attribués par le serveur."""
    root = create(api, type="societe_mere", name="Groupe test")["code"]
    country = create(api, parent_code=root, type="pays", name="Sénégal", country_code="sn")["code"]
    shop = create(api, parent_code=country, type="boutique_mere", name="Boutique mère")["code"]
    b1 = create(api, parent_code=shop, type="branche", name="Branche 1")["code"]
    b2 = create(api, parent_code=shop, type="branche", name="Branche 2")["code"]
    return {"root": root, "country": country, "shop": shop, "b1": b1, "b2": b2}


def test_codes_are_derived_from_parent(tree: dict[str, str]) -> None:
    root = tree["root"]
    assert tree["country"] == f"{root}-SN"
    assert tree["shop"] == f"{root}-SN-BM01"
    assert tree["b1"] == f"{root}-SN-BM01-B01"
    assert tree["b2"] == f"{root}-SN-BM01-B02"


def test_sub_branches_have_unlimited_depth(api: TestClient, tree: dict[str, str]) -> None:
    s1 = create(api, parent_code=tree["b1"], type="sous_branche", name="S1")["code"]
    s11 = create(api, parent_code=s1, type="sous_branche", name="S1.1")["code"]
    assert s11 == f"{tree['b1']}-S01-S01"


def test_wrong_type_is_refused_with_clear_message(api: TestClient, tree: dict[str, str]) -> None:
    response = api.post(
        "/entites", json={"parent_code": tree["country"], "type": "branche", "name": "X"}
    )
    assert response.status_code == 422
    assert "Impossible de créer une branche sous un pays" in response.json()["detail"]


def test_country_needs_two_letters_and_is_unique(api: TestClient, tree: dict[str, str]) -> None:
    bad = api.post(
        "/entites",
        json={"parent_code": tree["root"], "type": "pays", "name": "X", "country_code": "SEN"},
    )
    assert bad.status_code == 422
    twice = api.post(
        "/entites",
        json={"parent_code": tree["root"], "type": "pays", "name": "X", "country_code": "SN"},
    )
    assert twice.status_code == 409


def test_unknown_parent_is_404(api: TestClient) -> None:
    response = api.post("/entites", json={"parent_code": "SM99-ZZ", "type": "pays", "name": "X"})
    assert response.status_code == 404
    assert "Entité introuvable" in response.json()["detail"]


def test_list_under_a_code_and_search(api: TestClient, tree: dict[str, str]) -> None:
    under_shop = api.get("/entites", params={"sous": tree["shop"]}).json()
    assert [e["code"] for e in under_shop] == [tree["shop"], tree["b1"], tree["b2"]]
    assert [e["depth"] for e in under_shop] == [2, 3, 3]
    found = api.get("/entites", params={"sous": tree["root"], "q": "branche 2"}).json()
    assert [e["code"] for e in found] == [tree["b2"]]


def test_detail_shows_lineage_children_and_next_code(api: TestClient, tree: dict[str, str]) -> None:
    detail = api.get(f"/entites/{tree['shop'].lower()}").json()
    assert [e["code"] for e in detail["lineage"]] == [tree["root"], tree["country"], tree["shop"]]
    assert [c["code"] for c in detail["children"]] == [tree["b1"], tree["b2"]]
    assert detail["next_child_type"] == "branche"
    assert detail["next_child_code"] == f"{tree['shop']}-B03"
    country = api.get(f"/entites/{tree['country']}").json()
    assert country["next_child_code"] == f"{tree['country']}-BM02"
    root = api.get(f"/entites/{tree['root']}").json()
    assert root["next_child_type"] == "pays"
    assert root["next_child_code"] is None  # dépend des lettres du pays


def test_update_keeps_code_and_is_audited(
    api: TestClient, tree: dict[str, str], db_session: Session
) -> None:
    response = api.patch(
        f"/entites/{tree['b2']}", json={"name": "  Branche Liberté ", "phone": "+221770000002"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Branche Liberté"
    assert response.json()["code"] == tree["b2"]
    assert api.patch(f"/entites/{tree['b2']}", json={}).status_code == 200
    row = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "entite.modifier").order_by(AuditLog.id.desc())
    ).first()
    assert row is not None
    assert row.before is not None
    assert row.before["name"] == "Branche 2"
    assert row.after is not None
    assert row.after["name"] == "Branche Liberté"


def test_deactivated_entity_stays_readable_but_frozen(
    api: TestClient, tree: dict[str, str]
) -> None:
    short = api.post(f"/entites/{tree['b1']}/desactiver", json={"reason": "x"})
    assert short.status_code == 422  # motif trop court
    off = api.post(f"/entites/{tree['b1']}/desactiver", json={"reason": "Boutique fermée"})
    assert off.json()["is_active"] is False
    again = api.post(f"/entites/{tree['b1']}/desactiver", json={"reason": "Boutique fermée"})
    assert again.status_code == 200
    detail = api.get(f"/entites/{tree['b1']}").json()
    assert detail["is_active"] is False
    assert detail["next_child_code"] is None
    refused = api.post(
        "/entites", json={"parent_code": tree["b1"], "type": "sous_branche", "name": "X"}
    )
    assert refused.status_code == 409
    back = api.post(f"/entites/{tree['b1']}/reactiver", json={"reason": "Réouverture"})
    assert back.json()["is_active"] is True


def test_database_forbids_code_change_and_delete(tree: dict[str, str], db_session: Session) -> None:
    for statement in (
        "UPDATE entity SET code = 'SM98' WHERE code = :code",
        "UPDATE entity SET path = 'SM98' WHERE code = :code",
        "DELETE FROM entity WHERE code = :code",
    ):
        with pytest.raises(DBAPIError, match="entity"), db_session.begin_nested():
            db_session.execute(text(statement), {"code": tree["b2"]})


def test_every_action_extends_a_valid_audit_chain(
    api: TestClient, tree: dict[str, str], db_session: Session, tenant: Tenant
) -> None:
    api.patch(f"/entites/{tree['b1']}", json={"manager_name": "Awa"})
    rows = list(
        db_session.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_code.like(f"{tree['root']}%"),
                AuditLog.tenant_id == str(tenant.id),
            )
            .order_by(AuditLog.id)
        )
    )
    assert [r.action for r in rows].count("entite.creer") == 5
    chain = [(r.prev_hash, r.row_hash, audit_payload(r)) for r in rows]
    assert verify_chain(chain, start_hash=rows[0].prev_hash) is None


def test_seed_is_idempotent(db_session: Session) -> None:
    seed(db_session)
    assert seed(db_session) == []
    use_tenant(db_session, demo_tenant_id(db_session))
    assert db_session.scalar(text("SELECT count(*) FROM entity WHERE code LIKE 'SM01%'")) >= 7
