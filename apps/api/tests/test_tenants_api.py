"""Organisations clientes isolées (ADR 0009) : rien ne passe d'une organisation à l'autre."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hgmubarak_api.db import use_bypass, use_tenant
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.security import hash_secret
from hgmubarak_api.utilisateurs import UserCreate, create_user
from tests.conftest import PASSWORD, MakeClient, login, new_tenant

pytestmark = pytest.mark.db

PLATFORM = "+221700000090"
ADMIN_B = "+221700000091"


def admin_of(db: Session, tenant: Tenant, phone: str) -> User:
    use_tenant(db, tenant.id)
    body = UserCreate(phone=phone, full_name="Admin Autre", role=UserRole.ADMIN)
    return create_user(
        db, body, password=PASSWORD, must_change=False, actor_id=None, ip_address=None
    )


@pytest.fixture
def other(db_session: Session, api: TestClient) -> Tenant:
    """Une deuxième organisation, avec son administrateur (ADMIN_B)."""
    tenant = new_tenant(db_session, "Boutiques Test B")
    admin_of(db_session, tenant, ADMIN_B)
    return tenant


@pytest.fixture
def platform(db_session: Session, client_factory: MakeClient) -> TestClient:
    use_bypass(db_session)
    db_session.add(
        User(
            phone=PLATFORM,
            full_name="Plateforme Test",
            is_platform=True,
            password_hash=hash_secret(PASSWORD),
            must_change_password=False,
        )
    )
    db_session.commit()
    return login(client_factory(), PLATFORM)


def test_organisations_never_see_each_other(
    api: TestClient, other: Tenant, client_factory: MakeClient
) -> None:
    b = login(client_factory(), ADMIN_B)
    a_root = api.post("/entites", json={"type": "societe_mere", "name": "Groupe A"}).json()
    b_root = b.post("/entites", json={"type": "societe_mere", "name": "Groupe B"}).json()
    # Chaque organisation a sa propre SM01.
    assert a_root["code"] == b_root["code"] == "SM01"
    assert [e["name"] for e in api.get("/entites").json()] == ["Groupe A"]
    assert [e["name"] for e in b.get("/entites").json()] == ["Groupe B"]
    assert b.get("/entites/SM01").json()["name"] == "Groupe B"

    a_users = {u["phone"] for u in api.get("/utilisateurs").json()}
    assert ADMIN_B not in a_users
    b_admin_id = next(u["id"] for u in b.get("/utilisateurs").json() if u["phone"] == ADMIN_B)
    assert api.patch(f"/utilisateurs/{b_admin_id}", json={"full_name": "Pirate"}).status_code == 404
    assert (
        api.post(f"/utilisateurs/{b_admin_id}/debloquer", json={"reason": "Test"}).status_code
        == 404
    )


def test_role_changes_stay_in_their_organisation(
    api: TestClient, other: Tenant, client_factory: MakeClient
) -> None:
    b = login(client_factory(), ADMIN_B)
    a_gerant = next(r for r in api.get("/roles").json() if r["code"] == "gerant")
    b_gerant = next(r for r in b.get("/roles").json() if r["code"] == "gerant")
    assert a_gerant["id"] != b_gerant["id"]
    api.patch(f"/roles/{a_gerant['id']}", json={"name": "Chef de branche"})
    assert (
        next(r for r in b.get("/roles").json() if r["code"] == "gerant")["name"]
        == "Gérant de branche"
    )
    assert b.patch(f"/roles/{a_gerant['id']}", json={"name": "Pirate"}).status_code == 404


def test_a_phone_number_belongs_to_one_organisation(api: TestClient, other: Tenant) -> None:
    body = {"phone": ADMIN_B, "full_name": "Doublon", "role": "caissier"}
    assert api.post("/utilisateurs", json=body).status_code == 409


def test_database_shows_nothing_without_an_organisation(
    api: TestClient, db_session: Session
) -> None:
    api.post("/entites", json={"type": "societe_mere", "name": "Groupe A"})
    use_tenant(db_session, None)
    assert db_session.scalar(select(func.count()).select_from(Entity)) == 0
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


def test_platform_creates_an_organisation_without_seeing_its_data(
    platform: TestClient, api: TestClient, client_factory: MakeClient
) -> None:
    me = platform.get("/auth/moi").json()
    assert me["is_platform"] is True
    assert me["role"] is None
    assert me["permissions"] == {}
    assert platform.get("/entites").status_code == 403
    assert platform.get("/utilisateurs").status_code == 403

    created = platform.post(
        "/plateforme/organisations",
        json={
            "name": "Quincaillerie Ndiaye",
            "admin_full_name": "Ibou Ndiaye",
            "admin_phone": "770000093",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["code"] == "quincaillerie-ndiaye"
    assert body["users"] == 1
    newcomer = login(client_factory(), "770000093", body["temporary_password"])
    profile = newcomer.get("/auth/moi").json()
    assert profile["must_change_password"] is True
    assert profile["tenant"]["name"] == "Quincaillerie Ndiaye"
    assert profile["role"]["code"] == "admin"

    names = {t["name"] for t in platform.get("/plateforme/organisations").json()}
    assert {"Quincaillerie Ndiaye", "Organisation de test"} <= names
    duplicate = {
        "name": "quincaillerie NDIAYE",
        "admin_full_name": "X Y",
        "admin_phone": "770000094",
    }
    assert platform.post("/plateforme/organisations", json=duplicate).status_code == 409
    assert api.get("/plateforme/organisations").status_code == 403


def test_deactivated_organisation_is_locked_out(
    platform: TestClient, other: Tenant, client_factory: MakeClient
) -> None:
    b = login(client_factory(), ADMIN_B)
    off = platform.post(
        f"/plateforme/organisations/{other.id}/desactiver", json={"reason": "Impayé"}
    )
    assert off.json()["is_active"] is False
    assert b.get("/auth/moi").status_code == 401
    refused = client_factory().post(
        "/auth/connexion", json={"phone": ADMIN_B, "password": PASSWORD}
    )
    assert refused.status_code == 403
    on = platform.post(f"/plateforme/organisations/{other.id}/reactiver", json={"reason": "Payé"})
    assert on.json()["is_active"] is True
    assert login(client_factory(), ADMIN_B).get("/auth/moi").status_code == 200
    ghost = "00000000-0000-0000-0000-000000000000"
    assert (
        platform.post(
            f"/plateforme/organisations/{ghost}/desactiver", json={"reason": "Test"}
        ).status_code
        == 404
    )
