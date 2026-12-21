"""Fixtures communes.

Les tests « db » utilisent la vraie base PostgreSQL (HGM_DATABASE_URL, migrations appliquées).
Chaque test tourne dans une transaction annulée à la fin : la base de développement n'est pas
modifiée, et le journal d'audit (qui refuse toute suppression) ne garde aucune trace des tests.
Chaque test a sa propre organisation, neuve : les données de démonstration ne le gênent pas.
Les connexions prennent le rôle applicatif `hgm_app` : l'isolation RLS est donc testée pour de vrai.
"""

import os
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.db import configure_engine, get_session, use_bypass, use_tenant
from hgmubarak_api.main import CLIENT_HEADER, create_app
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.tenants import provision_tenant
from hgmubarak_api.utilisateurs import UserCreate, create_user

PASSWORD = "un-mot-de-passe-solide"
ADMIN_PHONE = "+221700000001"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = os.environ.get("HGM_DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL non disponible : définir HGM_DATABASE_URL")
    eng = configure_engine(create_engine(url, connect_args={"connect_timeout": 5}))
    yield eng
    eng.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def new_tenant(db: Session, name: str) -> Tenant:
    """Une organisation neuve avec ses rôles fournis ; la session travaille ensuite dedans."""
    use_bypass(db)
    tenant = Tenant(code=name.lower().replace(" ", "-"), name=name)
    db.add(tenant)
    db.flush()
    provision_tenant(db, tenant)
    use_tenant(db, tenant.id)
    return tenant


@pytest.fixture
def tenant(db_session: Session) -> Tenant:
    return new_tenant(db_session, "Organisation de test")


MakeUser = Callable[..., User]
MakeClient = Callable[[], TestClient]


@pytest.fixture
def make_user(db_session: Session, tenant: Tenant) -> MakeUser:
    """Crée un compte avec le mot de passe PASSWORD (définitif sauf must_change=True)."""

    def make(
        phone: str,
        role: UserRole = UserRole.CAISSIER,
        *,
        must_change: bool = False,
        entity_code: str | None = None,
        full_name: str = "Personne Test",
    ) -> User:
        use_tenant(db_session, tenant.id)
        body = UserCreate(phone=phone, full_name=full_name, role=role, entity_code=entity_code)
        return create_user(
            db_session,
            body,
            password=PASSWORD,
            must_change=must_change,
            actor_id=None,
            ip_address=None,
        )

    return make


@pytest.fixture
def client_factory(db_session: Session) -> MakeClient:
    """Clients HTTP sur la même base de test, chacun avec ses propres cookies (un « appareil »).

    Double authentification non imposée ici ; test_mfa_api.py la teste avec `mfa_enforced=True`.
    """
    app = create_app(Settings(environment=Environment.TEST, mfa_enforced=False))
    app.dependency_overrides[get_session] = lambda: db_session
    return lambda: TestClient(app, headers={CLIENT_HEADER: "test"})


@pytest.fixture
def anon(client_factory: MakeClient) -> TestClient:
    return client_factory()


def login(client: TestClient, phone: str, password: str = PASSWORD) -> TestClient:
    response = client.post("/auth/connexion", json={"phone": phone, "password": password})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def api(client_factory: MakeClient, make_user: MakeUser) -> TestClient:
    """Client connecté en administrateur."""
    make_user(ADMIN_PHONE, UserRole.ADMIN, full_name="Admin Test")
    return login(client_factory(), ADMIN_PHONE)


@pytest.fixture
def shop(api: TestClient) -> dict[str, str]:
    """Société mère, Sénégal, une boutique mère et deux branches (codes donnés par le serveur)."""

    def create(**body: object) -> str:
        response = api.post("/entites", json=body)
        assert response.status_code == 201, response.text
        code: str = response.json()["code"]
        return code

    root = create(type="societe_mere", name="Groupe")
    country = create(parent_code=root, type="pays", name="Sénégal", country_code="SN")
    bm = create(parent_code=country, type="boutique_mere", name="Boutique mère Dakar")
    b1 = create(parent_code=bm, type="branche", name="Médina")
    b2 = create(parent_code=bm, type="branche", name="Thiès")
    return {"root": root, "country": country, "bm": bm, "b1": b1, "b2": b2}
