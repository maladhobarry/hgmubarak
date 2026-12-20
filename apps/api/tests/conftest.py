"""Fixtures communes.

Les tests « db » utilisent la vraie base PostgreSQL (HGM_DATABASE_URL, migrations appliquées).
Chaque test tourne dans une transaction annulée à la fin : la base de développement n'est pas
modifiée, et le journal d'audit (qui refuse toute suppression) ne garde aucune trace des tests.
"""

import os
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.db import get_session
from hgmubarak_api.main import CLIENT_HEADER, create_app
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.utilisateurs import UserCreate, create_user

PASSWORD = "un-mot-de-passe-solide"
ADMIN_PHONE = "+221700000001"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = os.environ.get("HGM_DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL non disponible : définir HGM_DATABASE_URL")
    eng = create_engine(url, connect_args={"connect_timeout": 5})
    yield eng
    eng.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


MakeUser = Callable[..., User]
MakeClient = Callable[[], TestClient]


@pytest.fixture
def make_user(db_session: Session) -> MakeUser:
    """Crée un compte avec le mot de passe PASSWORD (définitif sauf must_change=True)."""

    def make(
        phone: str,
        role: UserRole = UserRole.CAISSIER,
        *,
        must_change: bool = False,
        entity_code: str | None = None,
        full_name: str = "Personne Test",
    ) -> User:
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
    """Clients HTTP sur la même base de test, chacun avec ses propres cookies (un « appareil »)."""
    app = create_app(Settings(environment=Environment.TEST))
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
