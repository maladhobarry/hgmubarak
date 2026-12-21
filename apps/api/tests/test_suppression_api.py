"""Suppression de compte en deux temps (ADR 0010) : demande, validation, anonymisation, purge."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.user import LoginEvent, User, UserRole
from tests.conftest import PASSWORD, MakeClient, MakeUser, login

pytestmark = pytest.mark.db

TARGET = "+221700000081"
RESPONSABLE = "+221700000082"
ADMIN_2 = "+221700000083"


def actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


def test_request_then_admin_approval_anonymises(
    api: TestClient, make_user: MakeUser, client_factory: MakeClient, db_session: Session
) -> None:
    target = make_user(TARGET, UserRole.CAISSIER, full_name="Awa Ndiaye")
    make_user(RESPONSABLE, UserRole.RESPONSABLE)
    person = login(client_factory(), TARGET)
    resp = login(client_factory(), RESPONSABLE)
    # L'administrateur donne au responsable le droit « Utilisateurs : Supprimer » (= demander).
    role = next(r for r in api.get("/roles").json() if r["code"] == "responsable_bm")
    grid = [{"module": m, "action": a} for m, acts in role["permissions"].items() for a in acts]
    grid.append({"module": "utilisateurs", "action": "supprimer"})
    assert api.patch(f"/roles/{role['id']}", json={"permissions": grid}).status_code == 200

    # Étape 1 : la demande ne supprime rien.
    asked = resp.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Départ"})
    assert asked.status_code == 200
    assert asked.json()["deletion_requested"] is True
    assert asked.json()["deleted"] is False
    assert person.get("/auth/moi").status_code == 200
    again = resp.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Départ"})
    assert again.status_code == 409
    # Le responsable ne peut pas valider : seul un super administrateur le peut.
    assert (
        resp.post(
            f"/utilisateurs/{target.id}/suppression/valider", json={"reason": "Validé"}
        ).status_code
        == 403
    )

    # Étape 2 : validation par un super administrateur.
    done = api.post(f"/utilisateurs/{target.id}/suppression/valider", json={"reason": "Validé"})
    assert done.status_code == 200
    body = done.json()
    assert body["deleted"] is True
    assert body["full_name"] == "—"
    assert body["phone"].startswith("+0")
    assert body["purge_from"] is not None
    assert person.get("/auth/moi").status_code == 401
    refused = client_factory().post("/auth/connexion", json={"phone": TARGET, "password": PASSWORD})
    assert refused.status_code == 401  # le numéro n'existe plus
    # Le numéro est de nouveau libre pour un nouveau compte.
    assert (
        api.post(
            "/utilisateurs", json={"phone": TARGET, "full_name": "Nouvelle", "role": "caissier"}
        ).status_code
        == 201
    )
    # Un compte supprimé ne se modifie plus.
    assert api.patch(f"/utilisateurs/{target.id}", json={"full_name": "Retour"}).status_code == 409
    assert {"utilisateur.demander_suppression", "utilisateur.supprimer"} <= set(actions(db_session))


def test_request_can_be_cancelled_or_refused(api: TestClient, make_user: MakeUser) -> None:
    target = make_user(TARGET, UserRole.CAISSIER)
    assert (
        api.post(
            f"/utilisateurs/{target.id}/suppression/annuler", json={"reason": "Rien"}
        ).status_code
        == 409
    )
    api.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Erreur"})
    cancelled = api.post(
        f"/utilisateurs/{target.id}/suppression/annuler", json={"reason": "Erreur"}
    )
    assert cancelled.json()["deletion_requested"] is False
    api.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Départ"})
    refused = api.post(f"/utilisateurs/{target.id}/suppression/refuser", json={"reason": "Reste"})
    assert refused.json()["deletion_requested"] is False


def test_four_eyes_when_another_admin_exists(
    api: TestClient, make_user: MakeUser, client_factory: MakeClient
) -> None:
    target = make_user(TARGET, UserRole.CAISSIER)
    api.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Départ"})
    make_user(ADMIN_2, UserRole.ADMIN)
    own = api.post(f"/utilisateurs/{target.id}/suppression/valider", json={"reason": "Validé"})
    assert own.status_code == 403
    assert "autre super administrateur" in own.json()["detail"]
    second = login(client_factory(), ADMIN_2)
    assert (
        second.post(
            f"/utilisateurs/{target.id}/suppression/valider", json={"reason": "Validé"}
        ).status_code
        == 200
    )


def test_purge_only_after_the_delay(
    api: TestClient, make_user: MakeUser, client_factory: MakeClient, db_session: Session
) -> None:
    target = make_user(TARGET, UserRole.CAISSIER)
    login(client_factory(), TARGET)
    assert api.post(f"/utilisateurs/{target.id}/purger", json={"reason": "Test"}).status_code == 409
    api.post(f"/utilisateurs/{target.id}/suppression/demander", json={"reason": "Départ"})
    api.post(f"/utilisateurs/{target.id}/suppression/valider", json={"reason": "Validé"})
    early = api.post(f"/utilisateurs/{target.id}/purger", json={"reason": "Trop tôt"})
    assert early.status_code == 409
    assert "Purge possible" in early.json()["detail"]

    db_session.execute(
        update(User)
        .where(User.id == target.id)
        .values(deleted_at=User.deleted_at - timedelta(days=366))
    )
    db_session.commit()
    purged = api.post(f"/utilisateurs/{target.id}/purger", json={"reason": "Délai écoulé"})
    assert purged.status_code == 200
    assert purged.json()["purged"] is True
    remaining = db_session.scalar(
        select(func.count()).select_from(LoginEvent).where(LoginEvent.user_id == target.id)
    )
    assert remaining == 0
    assert actions(db_session)[-1] == "utilisateur.purger"


def test_nobody_requests_their_own_deletion(api: TestClient, db_session: Session) -> None:
    me = api.get("/auth/moi").json()
    response = api.post(f"/utilisateurs/{me['id']}/suppression/demander", json={"reason": "Moi"})
    assert response.status_code == 403
