"""Fixtures communes.

Les tests « db » utilisent la vraie base PostgreSQL (HGM_DATABASE_URL, migrations appliquées).
Chaque test tourne dans une transaction annulée à la fin : la base de développement n'est pas
modifiée, et le journal d'audit (qui refuse toute suppression) ne garde aucune trace des tests.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.db import get_session
from hgmubarak_api.main import create_app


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


@pytest.fixture
def api(db_session: Session) -> TestClient:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)
