"""Connexion sur la vraie base (exigences AUT)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.user import LoginEvent, TrustedDevice, User, UserRole, UserSession
from tests.conftest import ADMIN_PHONE, PASSWORD, MakeClient, MakeUser, login

pytestmark = pytest.mark.db

CASHIER = "+221770000099"
PIN = "4719"


def actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


def cashier_with_pin(client_factory: MakeClient, make_user: MakeUser) -> TestClient:
    """Une caissière connectée par mot de passe qui active son PIN sur « son » appareil."""
    make_user(CASHIER, UserRole.CAISSIER, full_name="Awa Ndiaye")
    device = login(client_factory(), "77 000 00 99")
    response = device.post("/auth/appareil/pin", json={"pin": PIN, "device_name": "Caisse 1"})
    assert response.status_code == 204, response.text
    assert device.post("/auth/deconnexion").status_code == 204
    return device


# ---------- mot de passe ----------


def test_login_sets_httponly_cookie_and_returns_profile(
    anon: TestClient, make_user: MakeUser
) -> None:
    make_user(CASHIER, UserRole.CAISSIER, full_name="Awa Ndiaye")
    response = anon.post("/auth/connexion", json={"phone": "77 000 00 99", "password": PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "hgm_session=" in cookie
    assert "HttpOnly" in cookie
    assert "samesite=lax" in cookie.lower()
    me = response.json()
    assert me["first_name"] == "Awa"
    assert me["role"]["code"] == "caissier"
    assert me["role"]["pin_allowed"] is True
    assert me["permissions"]["organisation"] == ["lire"]
    assert me["method"] == "mot_de_passe"
    assert me["idle_minutes"] == 15
    assert "password_hash" not in me
    assert anon.get("/auth/moi").json()["phone"] == CASHIER


def test_unknown_number_and_wrong_password_get_the_same_message(
    anon: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    make_user(CASHIER)
    unknown = anon.post("/auth/connexion", json={"phone": "770000088", "password": PASSWORD})
    wrong = anon.post("/auth/connexion", json={"phone": CASHIER, "password": "pas-le-bon"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json() == {"detail": "Numéro ou mot de passe incorrect."}
    reasons = list(
        db_session.scalars(
            select(LoginEvent.reason)
            .where(LoginEvent.phone.in_([CASHIER, "+221770000088"]))
            .order_by(LoginEvent.id)
        )
    )
    assert reasons == ["numero_inconnu", "erreur"]


def test_invalid_phone_is_explained(anon: TestClient) -> None:
    response = anon.post("/auth/connexion", json={"phone": "abcdefg", "password": "x"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Ce numéro de téléphone n'est pas valide."


def test_account_locks_after_five_errors_and_admin_unlocks(
    anon: TestClient, api: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    user = make_user(CASHIER)
    codes = [
        anon.post("/auth/connexion", json={"phone": CASHIER, "password": "faux"}).status_code
        for _ in range(5)
    ]
    assert codes == [401, 401, 401, 401, 423]
    # Bloqué : même le bon mot de passe est refusé.
    blocked = anon.post("/auth/connexion", json={"phone": CASHIER, "password": PASSWORD})
    assert blocked.status_code == 423
    assert "gérant peut le débloquer" in blocked.json()["detail"]
    assert "compte.bloquer" in actions(db_session)

    response = api.post(
        f"/utilisateurs/{user.id}/debloquer", json={"reason": "Vérifié au téléphone"}
    )
    assert response.status_code == 200
    assert response.json()["locked"] is False
    assert login(anon, CASHIER).get("/auth/moi").status_code == 200
    assert actions(db_session)[-1] == "compte.debloquer"


def test_success_resets_the_error_counter(anon: TestClient, make_user: MakeUser) -> None:
    make_user(CASHIER)
    for _ in range(4):
        anon.post("/auth/connexion", json={"phone": CASHIER, "password": "faux"})
    login(anon, CASHIER)
    for _ in range(4):
        assert (
            anon.post("/auth/connexion", json={"phone": CASHIER, "password": "x"}).status_code
            == 401
        )


def test_disabled_account_cannot_log_in(
    anon: TestClient, make_user: MakeUser, db_session: Session
) -> None:
    user = make_user(CASHIER)
    user.is_active = False
    db_session.commit()
    response = anon.post("/auth/connexion", json={"phone": CASHIER, "password": PASSWORD})
    assert response.status_code == 403
    assert "désactivé" in response.json()["detail"]


# ---------- session ----------


def test_routes_need_a_session(anon: TestClient) -> None:
    assert anon.get("/entites").status_code == 401
    assert anon.get("/auth/moi").json()["detail"].startswith("Vous n'êtes pas connecté")


def test_forged_cookie_is_refused(anon: TestClient) -> None:
    anon.cookies.set("hgm_session", "jeton-invente")
    assert anon.get("/auth/moi").status_code == 401


def test_session_expires_after_inactivity(api: TestClient, db_session: Session) -> None:
    db_session.execute(
        update(UserSession).values(last_seen_at=UserSession.last_seen_at - timedelta(minutes=16))
    )
    db_session.commit()
    response = api.get("/entites")
    assert response.status_code == 401
    assert response.json()["detail"] == "Votre session a expiré. Reconnectez-vous."
    assert api.get("/entites").status_code == 401  # la session est fermée pour de bon


def test_session_expires_after_maximum_duration(api: TestClient, db_session: Session) -> None:
    db_session.execute(
        update(UserSession).values(expires_at=UserSession.created_at - timedelta(seconds=1))
    )
    db_session.commit()
    assert api.get("/auth/moi").status_code == 401


def test_logout_closes_the_session(api: TestClient) -> None:
    assert api.post("/auth/deconnexion").status_code == 204
    assert api.get("/auth/moi").status_code == 401
    assert api.post("/auth/deconnexion").status_code == 204  # sans session : rien à faire


def test_history_lists_my_attempts(anon: TestClient, make_user: MakeUser) -> None:
    make_user(CASHIER)
    anon.post("/auth/connexion", json={"phone": CASHIER, "password": "faux"})
    login(anon, CASHIER)
    history = anon.get("/auth/historique").json()
    assert [(e["success"], e["reason"]) for e in history] == [(True, None), (False, "erreur")]
    assert history[0]["ip_address"] == "testclient" or history[0]["ip_address"] is None


def test_login_history_is_append_only(api: TestClient, db_session: Session) -> None:
    with pytest.raises(DBAPIError, match="permission denied"), db_session.begin_nested():
        db_session.execute(text("UPDATE login_event SET success = false"))
    db_session.execute(text("SET LOCAL ROLE NONE"))
    with pytest.raises(DBAPIError, match="ajout seul"), db_session.begin_nested():
        db_session.execute(text("UPDATE login_event SET success = false"))
    db_session.execute(text("SET LOCAL ROLE hgm_app"))


# ---------- mot de passe provisoire ----------


def test_temporary_password_must_be_changed_first(
    api: TestClient, client_factory: MakeClient, db_session: Session
) -> None:
    created = api.post(
        "/utilisateurs",
        json={"phone": "77 000 00 55", "full_name": "Moussa Diop", "role": "gerant"},
    ).json()
    temporary = created["temporary_password"]
    assert created["must_change_password"] is True

    person = login(client_factory(), "770000055", temporary)
    assert person.get("/auth/moi").json()["must_change_password"] is True
    blocked = person.get("/entites")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "Choisissez d'abord votre nouveau mot de passe."

    refused = person.post(
        "/auth/mot-de-passe",
        json={"current_password": temporary, "new_password": "770000055aa"},
    )
    assert refused.status_code == 422
    assert "numéro" in refused.json()["detail"]
    changed = person.post(
        "/auth/mot-de-passe",
        json={"current_password": temporary, "new_password": "boutique liberte 6"},
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert person.get("/entites").status_code == 200
    assert "mot_de_passe.changer" in actions(db_session)


def test_password_change_checks_the_current_one(api: TestClient) -> None:
    wrong = api.post(
        "/auth/mot-de-passe", json={"current_password": "faux", "new_password": "nouveau-solide"}
    )
    assert wrong.status_code == 422
    same = api.post(
        "/auth/mot-de-passe", json={"current_password": PASSWORD, "new_password": PASSWORD}
    )
    assert "différent" in same.json()["detail"]


def test_password_change_closes_other_sessions(api: TestClient, client_factory: MakeClient) -> None:
    other = login(client_factory(), ADMIN_PHONE)
    response = api.post(
        "/auth/mot-de-passe",
        json={"current_password": PASSWORD, "new_password": "nouveau-mot-solide"},
    )
    assert response.status_code == 200
    assert api.get("/auth/moi").status_code == 200
    assert other.get("/auth/moi").status_code == 401


def test_reset_gives_a_new_temporary_password(
    api: TestClient, anon: TestClient, make_user: MakeUser
) -> None:
    user = make_user(CASHIER)
    login(anon, CASHIER)
    reset = api.post(f"/utilisateurs/{user.id}/reinitialiser", json={"reason": "Oublié"}).json()
    assert reset["must_change_password"] is True
    assert anon.get("/auth/moi").status_code == 401  # ancienne session fermée
    assert login(anon, CASHIER, reset["temporary_password"]).get("/auth/moi").status_code == 200


# ---------- code PIN ----------


def test_pin_login_on_authorized_device(
    client_factory: MakeClient, make_user: MakeUser, db_session: Session
) -> None:
    device = cashier_with_pin(client_factory, make_user)
    status = device.get("/auth/appareil").json()
    assert status == {"pin_available": True, "first_name": "Awa"}
    response = device.post("/auth/pin", json={"pin": PIN})
    assert response.status_code == 200
    assert response.json()["method"] == "pin"
    assert "appareil.autoriser" in actions(db_session)
    # Un autre appareil (sans le cookie d'appareil) ne peut pas utiliser le PIN.
    other = client_factory()
    assert other.get("/auth/appareil").json() == {"pin_available": False, "first_name": None}
    assert other.post("/auth/pin", json={"pin": PIN}).status_code == 403


def test_pin_locks_after_five_errors(
    client_factory: MakeClient, make_user: MakeUser, db_session: Session
) -> None:
    device = cashier_with_pin(client_factory, make_user)
    codes = [device.post("/auth/pin", json={"pin": "8024"}).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 401, 423]
    locked = device.post("/auth/pin", json={"pin": PIN})
    assert locked.status_code == 423
    assert "mot de passe" in locked.json()["detail"]
    assert device.get("/auth/appareil").json()["pin_available"] is False
    # Reconnexion par mot de passe puis nouveau PIN : l'appareil est de nouveau utilisable.
    login(device, CASHIER)
    assert device.post("/auth/appareil/pin", json={"pin": "1357"}).status_code == 204
    device.post("/auth/deconnexion")
    assert device.post("/auth/pin", json={"pin": "1357"}).status_code == 200
    assert {"appareil.bloquer_pin", "appareil.changer_pin"} <= set(actions(db_session))


def test_pin_is_for_cashiers_with_password_session(
    api: TestClient, client_factory: MakeClient, make_user: MakeUser
) -> None:
    refused = api.post("/auth/appareil/pin", json={"pin": PIN})
    assert refused.status_code == 403
    assert refused.json()["detail"] == "Le code PIN n'est pas prévu pour votre rôle."

    device = cashier_with_pin(client_factory, make_user)
    device.post("/auth/pin", json={"pin": PIN})
    again = device.post("/auth/appareil/pin", json={"pin": "1357"})
    assert again.status_code == 403
    assert "mot de passe" in again.json()["detail"]


def test_simple_pin_is_refused(client_factory: MakeClient, make_user: MakeUser) -> None:
    make_user(CASHIER)
    device = login(client_factory(), CASHIER)
    response = device.post("/auth/appareil/pin", json={"pin": "1234"})
    assert response.status_code == 422
    assert "trop simple" in response.json()["detail"]


def test_revoked_device_loses_pin_and_sessions(
    api: TestClient, client_factory: MakeClient, make_user: MakeUser, db_session: Session
) -> None:
    device = cashier_with_pin(client_factory, make_user)
    device.post("/auth/pin", json={"pin": PIN})
    user = db_session.scalar(select(User).where(User.phone == CASHIER))
    assert user is not None
    devices = api.get(f"/utilisateurs/{user.id}/appareils").json()
    assert [(d["name"], d["pin_enabled"], d["revoked"]) for d in devices] == [
        ("Caisse 1", True, False)
    ]
    device_id = devices[0]["id"]
    response = api.post(f"/utilisateurs/appareils/{device_id}/retirer", json={"reason": "Volé"})
    assert response.status_code == 204
    assert device.get("/auth/moi").status_code == 401
    assert device.post("/auth/pin", json={"pin": PIN}).status_code == 403
    assert (
        api.post(
            f"/utilisateurs/appareils/{device_id}/retirer", json={"reason": "Volé"}
        ).status_code
        == 204
    )
    assert actions(db_session)[-1] == "appareil.retirer"


def test_tampered_device_cookie_is_ignored(
    client_factory: MakeClient, make_user: MakeUser, db_session: Session
) -> None:
    cashier_with_pin(client_factory, make_user)
    device_id = db_session.scalar(
        select(TrustedDevice.id).order_by(TrustedDevice.created_at.desc()).limit(1)
    )
    for value in ["sans-point", "pas-un-uuid.secret", f"{device_id}.mauvais-secret"]:
        forged = client_factory()
        forged.cookies.set("hgm_device", value)
        assert forged.get("/auth/appareil").json()["pin_available"] is False
        assert forged.post("/auth/pin", json={"pin": PIN}).status_code == 403


# ---------- droits provisoires ----------


def test_only_admin_manages_users_and_organisation(
    client_factory: MakeClient, make_user: MakeUser
) -> None:
    make_user(CASHIER)
    cashier = login(client_factory(), CASHIER)
    assert cashier.get("/utilisateurs").status_code == 403
    assert cashier.get("/entites").status_code == 200
    refused = cashier.post("/entites", json={"type": "societe_mere", "name": "Pirate"})
    assert refused.status_code == 403
    assert refused.json()["detail"] == "Vous n'avez pas le droit de faire cette action."


def test_admin_creates_users_with_scope(api: TestClient, db_session: Session) -> None:
    root = api.post("/entites", json={"type": "societe_mere", "name": "Groupe"}).json()["code"]
    response = api.post(
        "/utilisateurs",
        json={
            "phone": "770000077",
            "full_name": "Fatou Sow",
            "role": "auditeur",
            "entity_code": root,
        },
    )
    assert response.status_code == 201
    assert response.json()["entity_code"] == root
    assert (
        api.post(
            "/utilisateurs", json={"phone": "770000077", "full_name": "Doublon", "role": "auditeur"}
        ).status_code
        == 409
    )
    assert (
        api.post(
            "/utilisateurs",
            json={
                "phone": "770000078",
                "full_name": "X Y",
                "role": "auditeur",
                "entity_code": "ZZ99",
            },
        ).status_code
        == 404
    )
    assert (
        api.post(
            "/utilisateurs", json={"phone": "abc", "full_name": "X Y", "role": "auditeur"}
        ).status_code
        == 422
    )
    phones = [u["phone"] for u in api.get("/utilisateurs").json()]
    assert "+221770000077" in phones
    audit = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "utilisateur.creer").order_by(AuditLog.id)
    ).all()
    assert audit[-1].after is not None
    assert "password_hash" not in audit[-1].after


def test_unknown_user_or_device_is_404(api: TestClient) -> None:
    ghost = "00000000-0000-0000-0000-000000000000"
    assert api.post(f"/utilisateurs/{ghost}/debloquer", json={"reason": "Test"}).status_code == 404
    assert (
        api.post(f"/utilisateurs/appareils/{ghost}/retirer", json={"reason": "Test"}).status_code
        == 404
    )


def test_entity_writes_record_the_author(api: TestClient, db_session: Session) -> None:
    api.post("/entites", json={"type": "societe_mere", "name": "Groupe"})
    admin_id = db_session.scalar(select(User.id).where(User.phone == ADMIN_PHONE))
    row = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "entite.creer").order_by(AuditLog.id.desc())
    ).first()
    assert row is not None
    assert row.actor_id == str(admin_id)
