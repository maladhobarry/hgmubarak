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


def test_writes_without_client_header_are_refused(client: TestClient) -> None:
    """Protection CSRF : un formulaire d'un autre site ne peut pas ajouter l'en-tête."""
    response = client.post("/auth/deconnexion")
    assert response.status_code == 403
    assert response.json()["detail"] == "Requête refusée : client non reconnu."


def test_secure_cookie_names_outside_development() -> None:
    settings = Settings(environment=Environment.STAGING)
    assert settings.cookie_secure
    assert settings.session_cookie == "__Host-hgm_session"
    assert settings.device_cookie == "__Secure-hgm_device"
    assert not Settings(environment=Environment.TEST).cookie_secure
