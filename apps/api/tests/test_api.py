import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hgmubarak_api import __version__
from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.main import SECURITY_HEADERS, create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(environment=Environment.TEST)))


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_security_headers_on_every_response(client: TestClient) -> None:
    response = client.get("/health")
    for header, value in SECURITY_HEADERS.items():
        assert response.headers[header] == value


def test_request_id_is_returned_and_propagated(client: TestClient) -> None:
    assert len(client.get("/health").headers["X-Request-ID"]) == 32
    echoed = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert echoed.headers["X-Request-ID"] == "abc123"


def test_docs_hidden_in_production() -> None:
    settings = Settings(environment=Environment.PRODUCTION, secret_key=SecretStr("x" * 40))
    assert TestClient(create_app(settings)).get("/docs").status_code == 404


def test_production_refuses_development_secret() -> None:
    with pytest.raises(RuntimeError, match="HGM_SECRET_KEY"):
        create_app(Settings(environment=Environment.PRODUCTION))


def test_business_routes_not_mounted_in_production_until_login_exists() -> None:
    settings = Settings(environment=Environment.PRODUCTION, secret_key=SecretStr("x" * 40))
    assert TestClient(create_app(settings)).get("/entites").status_code == 404
