"""Double authentification (ADR 0010) : obligatoire pour les administrateurs, code à 6 chiffres."""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from hgmubarak_api import totp
from hgmubarak_api.config import Environment, Settings
from hgmubarak_api.db import get_session
from hgmubarak_api.main import CLIENT_HEADER, create_app
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import UserRole
from tests.conftest import PASSWORD, MakeUser

pytestmark = pytest.mark.db

ADMIN = "+221700000071"
CASHIER = "+221700000072"


def test_rfc6238_reference_vector() -> None:
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # gitleaks:allow (vecteur public de la RFC 6238)
    assert totp.code_at(secret, now=59) == "287082"
    assert totp.verify(secret, "287082", last_step=None, now=59) == 1
    assert totp.verify(secret, "287082", last_step=1, now=59) is None  # pas deux fois
    assert totp.verify(secret, "abc", last_step=None, now=59) is None


def test_secret_is_encrypted_and_tamper_proof() -> None:
    sealed = totp.encrypt("SECRET")
    assert "SECRET" not in sealed
    assert totp.decrypt(sealed) == "SECRET"
    assert totp.decrypt(sealed[:-4] + "AAAA") is None


@pytest.fixture
def strict(db_session: Session, tenant: Tenant) -> TestClient:
    app = create_app(Settings(environment=Environment.TEST, mfa_enforced=True))
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app, headers={CLIENT_HEADER: "test"})


def sign_in(client: TestClient, phone: str) -> dict[str, object]:
    response = client.post("/auth/connexion", json={"phone": phone, "password": PASSWORD})
    assert response.status_code == 200, response.text
    me: dict[str, object] = response.json()
    return me


def enroll(client: TestClient) -> tuple[str, list[str]]:
    start = client.get("/auth/2fa/inscription").json()
    assert start["qr"].startswith("data:image/svg+xml")
    assert start["uri"].startswith("otpauth://totp/HGMubarak")
    done = client.post("/auth/2fa/inscription", json={"code": totp.code_at(start["secret"])})
    assert done.status_code == 200, done.text
    codes: list[str] = done.json()["recovery_codes"]
    return start["secret"], codes


def test_admin_must_enroll_then_enter_a_code(strict: TestClient, make_user: MakeUser) -> None:
    make_user(ADMIN, UserRole.ADMIN)
    me = sign_in(strict, ADMIN)
    assert me["mfa_step"] == "enroll"
    blocked = strict.get("/entites")
    assert blocked.status_code == 403
    assert "double authentification" in blocked.json()["detail"]

    secret, codes = enroll(strict)
    assert len(codes) == 8
    assert strict.get("/entites").status_code == 200
    assert strict.post("/auth/deconnexion").status_code == 204

    assert sign_in(strict, ADMIN)["mfa_step"] == "verify"
    wrong = strict.post("/auth/2fa", json={"code": "000000"})
    assert wrong.status_code == 401
    # Un code déjà utilisé à l'activation ne sert pas une deuxième fois ; un code de secours, oui.
    ok = strict.post("/auth/2fa", json={"code": codes[0]})
    assert ok.status_code == 200
    assert ok.json()["mfa_step"] is None
    assert strict.get("/entites").status_code == 200
    strict.post("/auth/deconnexion")
    sign_in(strict, ADMIN)
    assert strict.post("/auth/2fa", json={"code": codes[0]}).status_code == 401  # déjà utilisé
    assert secret


def test_five_wrong_codes_lock_the_account(strict: TestClient, make_user: MakeUser) -> None:
    make_user(ADMIN, UserRole.ADMIN)
    sign_in(strict, ADMIN)
    enroll(strict)
    strict.post("/auth/deconnexion")
    sign_in(strict, ADMIN)
    codes = [strict.post("/auth/2fa", json={"code": "000000"}).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 401, 423]


def test_cashier_is_not_asked_and_cannot_be_forced(strict: TestClient, make_user: MakeUser) -> None:
    make_user(CASHIER, UserRole.CAISSIER)
    me = sign_in(strict, CASHIER)
    assert me["mfa_step"] is None
    assert me["mfa_required"] is False
    # Facultatif pour un caissier : il peut l'activer puis la désactiver avec un code.
    secret, _ = enroll(strict)
    assert strict.get("/auth/moi").json()["mfa_enabled"] is True
    assert strict.get("/auth/2fa/inscription").status_code == 409
    assert strict.post("/auth/2fa/desactiver", json={"code": "000000"}).status_code == 422
    next_code = totp.code_at(secret, now=time.time() + totp.PERIOD)  # période suivante
    assert strict.post("/auth/2fa/desactiver", json={"code": next_code}).status_code == 204
    assert strict.get("/auth/moi").json()["mfa_enabled"] is False


def test_required_mfa_cannot_be_turned_off(strict: TestClient, make_user: MakeUser) -> None:
    make_user(ADMIN, UserRole.ADMIN)
    sign_in(strict, ADMIN)
    enroll(strict)
    assert strict.post("/auth/2fa/desactiver", json={"code": "123456"}).status_code == 403


def test_enrollment_needs_a_started_setup_and_a_right_code(
    strict: TestClient, make_user: MakeUser
) -> None:
    make_user(ADMIN, UserRole.ADMIN)
    sign_in(strict, ADMIN)
    assert strict.post("/auth/2fa/inscription", json={"code": "123456"}).status_code == 409
    strict.get("/auth/2fa/inscription")
    assert strict.post("/auth/2fa/inscription", json={"code": "abcdef"}).status_code == 422
    assert strict.post("/auth/2fa", json={"code": "123456"}).status_code == 403


def test_admin_resets_a_lost_phone(
    strict: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    make_user(ADMIN, UserRole.ADMIN)
    other = make_user("+221700000073", UserRole.AUDITEUR)
    auditor = TestClient(strict.app, headers={CLIENT_HEADER: "test"})
    sign_in(auditor, "+221700000073")
    enroll(auditor)
    sign_in(strict, ADMIN)
    enroll(strict)
    reset = strict.post(
        f"/utilisateurs/{other.id}/reinitialiser-2fa", json={"reason": "Téléphone perdu"}
    )
    assert reset.status_code == 200
    assert reset.json()["mfa_enabled"] is False
    assert auditor.get("/auth/moi").status_code == 401
    assert sign_in(auditor, "+221700000073")["mfa_step"] == "enroll"
