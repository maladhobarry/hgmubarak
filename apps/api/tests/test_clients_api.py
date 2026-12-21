"""Clients, crédits et particuliers (exigences CRE et PAR)."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.user import UserRole
from tests.conftest import MakeClient, MakeUser, login

pytestmark = pytest.mark.db


def dakar_today() -> Any:
    return datetime.now(ZoneInfo("Africa/Dakar")).date()


def new_client(api: TestClient, **body: Any) -> dict[str, Any]:
    response = api.post("/clients", json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def give(api: TestClient, client_id: str, code: str, amount: int, **extra: Any) -> dict[str, Any]:
    response = api.post(
        f"/clients/{client_id}/donner", json={"entity_code": code, "amount": amount, **extra}
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


@pytest.fixture
def cashier(shop: dict[str, str], make_user: MakeUser, client_factory: MakeClient) -> TestClient:
    make_user("+221770000102", UserRole.CAISSIER, entity_code=shop["b1"], full_name="Awa Sow")
    return login(client_factory(), "+221770000102")


def test_create_client_phone_is_the_key(cashier: TestClient, shop: dict[str, str]) -> None:
    created = new_client(cashier, name="Fatou Ndiaye", phone="77 412 33 21")
    assert created["phone"] == "+221774123321"
    assert created["entity_code"] == shop["b1"]
    assert created["balance"] == 0
    assert created["status"]["code"] == "zero"
    assert created["limit"] == 500_000  # plafond par défaut de l'organisation
    dup = cashier.post("/clients", json={"name": "Autre", "phone": "+221 77 412 33 21"})
    assert dup.status_code == 409
    assert dup.json()["field"] == "phone"
    assert "Fatou Ndiaye" in dup.json()["detail"]
    bad = cashier.post("/clients", json={"name": "Autre", "phone": "12"})
    assert bad.status_code == 422


def test_give_and_receive_oldest_debt_first(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    client = new_client(cashier, name="Fatou Ndiaye", phone="774123321")
    give(cashier, client["id"], b1, 150_000)
    give(cashier, client["id"], b1, 75_000)
    preview = cashier.post(
        f"/clients/{client['id']}/recevoir",
        json={"entity_code": b1, "amount": 190_000, "mode": "especes", "dry_run": True},
    ).json()
    assert [a["applied"] for a in preview["allocations"]] == [150_000, 40_000]
    assert [a["remaining_after"] for a in preview["allocations"]] == [0, 35_000]
    assert preview["operation"] is None
    # Rien n'a été enregistré par l'aperçu.
    assert cashier.get(f"/clients/{client['id']}").json()["balance"] == 225_000

    paid = cashier.post(
        f"/clients/{client['id']}/recevoir",
        json={"entity_code": b1, "amount": 190_000, "mode": "especes"},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["client"]["balance"] == 35_000
    assert paid.json()["box_total"] == 190_000  # l'argent est entré dans la caisse
    detail = cashier.get(f"/clients/{client['id']}").json()
    assert [d["remaining"] for d in detail["open_debts"]] == [35_000]
    assert [o["kind"] for o in detail["operations"]] == ["receive", "give", "give"]
    assert detail["operations"][0]["mode"] == "Espèces"
    assert detail["operations"][0]["balance_after"] == 35_000

    too_much = cashier.post(
        f"/clients/{client['id']}/recevoir",
        json={"entity_code": b1, "amount": 40_000, "mode": "especes"},
    )
    assert too_much.status_code == 422
    assert too_much.json()["field"] == "amount"


def test_credit_sale_does_not_touch_the_box(cashier: TestClient, shop: dict[str, str]) -> None:
    client = new_client(cashier, name="Cheikh", phone="762085410")
    give(cashier, client["id"], shop["b1"], 60_000)
    assert cashier.get(f"/caisses/{shop['b1']}/reference").json()["total"] == 0


def test_over_limit_alerts_but_does_not_block(
    db_session: Session, cashier: TestClient, shop: dict[str, str]
) -> None:
    client = new_client(cashier, name="Cheikh Mbaye", phone="762085410", credit_limit=500_000)
    give(cashier, client["id"], shop["b1"], 475_000)
    result = give(cashier, client["id"], shop["b1"], 60_000)
    assert result["over_limit"] is True
    assert result["client"]["status"]["code"] == "over"
    assert result["client"]["balance"] == 535_000
    alert = db_session.scalar(select(AuditLog).where(AuditLog.action == "credit.plafond_depasse"))
    assert alert is not None


def test_status_late_soon_and_aging(api: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    in_two_days = (dakar_today() + timedelta(days=2)).isoformat()
    soon = new_client(api, name="Aminata", phone="706551298", entity_code=b1)
    give(api, soon["id"], b1, 72_500, due_date=in_two_days)
    assert api.get(f"/clients/{soon['id']}").json()["status"]["code"] == "soon"
    past = api.post(
        f"/clients/{soon['id']}/donner",
        json={"entity_code": b1, "amount": 1, "due_date": "2020-01-01"},
    )
    assert past.status_code == 422
    assert past.json()["field"] == "due_date"
    listing = api.get("/clients").json()
    assert listing["summary"]["total"] == 72_500
    assert listing["summary"]["aging"][0] == {"start": 0, "end": 30, "amount": 72_500}
    owing = api.get("/clients", params={"statut": "owing"}).json()
    assert len(owing["items"]) == 1
    search = api.get("/clients", params={"q": "65 51"}).json()
    assert [c["name"] for c in search["items"]] == ["Aminata"]


def test_client_buys_in_several_branches(
    api: TestClient,
    cashier: TestClient,
    shop: dict[str, str],
    make_user: MakeUser,
    client_factory: MakeClient,
) -> None:
    client = new_client(cashier, name="Fatou", phone="774123321")
    give(cashier, client["id"], shop["b1"], 110_000)
    make_user("+221770000105", UserRole.CAISSIER, entity_code=shop["b2"], full_name="Ibou")
    thies = login(client_factory(), "+221770000105")
    # Thiès ne voit pas Fatou dans sa liste, mais la retrouve par son numéro exact.
    assert thies.get("/clients").json()["items"] == []
    found = thies.get("/clients/par-telephone", params={"telephone": "77 412 33 21"}).json()
    assert found["balance"] == 110_000
    assert found["branches"] == []  # le détail des autres branches reste caché
    give(thies, client["id"], shop["b2"], 75_000)
    detail = api.get(f"/clients/{client['id']}").json()
    assert {b["code"]: b["amount"] for b in detail["branches"]} == {
        shop["b1"]: 110_000,
        shop["b2"]: 75_000,
    }
    assert detail["balance"] == 185_000
    assert [c["name"] for c in thies.get("/clients").json()["items"]] == ["Fatou"]
    unknown = thies.get("/clients/par-telephone", params={"telephone": "770000999"})
    assert unknown.status_code == 404


def test_cancel_credit_ops(api: TestClient, shop: dict[str, str], cashier: TestClient) -> None:
    b1 = shop["b1"]
    client = new_client(api, name="Ousmane", phone="779804402", entity_code=b1)
    sale = give(api, client["id"], b1, 100_000)["operation"]
    paid = api.post(
        f"/clients/{client['id']}/recevoir",
        json={"entity_code": b1, "amount": 100_000, "mode": "wave"},
    ).json()["operation"]
    assert (
        cashier.post(
            f"/clients/operations/{paid['id']}/annuler", json={"reason": "Erreur"}
        ).status_code
        == 403
    )
    blocked = api.post(f"/clients/operations/{sale['id']}/annuler", json={"reason": "Erreur"})
    assert blocked.status_code == 409  # il faut d'abord annuler le remboursement
    undone = api.post(f"/clients/operations/{paid['id']}/annuler", json={"reason": "Pas reçu"})
    assert undone.status_code == 200, undone.text
    assert undone.json()["balance"] == 100_000
    assert api.get(f"/caisses/{b1}/reference").json()["total"] == 0  # remboursement retiré
    again = api.post(f"/clients/operations/{paid['id']}/annuler", json={"reason": "Pas reçu"})
    assert again.status_code == 409
    sale_undone = api.post(f"/clients/operations/{sale['id']}/annuler", json={"reason": "Annulée"})
    assert sale_undone.json()["balance"] == 0


def test_update_client(api: TestClient, shop: dict[str, str]) -> None:
    client = new_client(api, name="Mariama", phone="781206745", entity_code=shop["b2"])
    other = new_client(api, name="Awa", phone="781206746", entity_code=shop["b2"])
    updated = api.patch(
        f"/clients/{client['id']}", json={"credit_limit": 200_000, "address": "Thiès"}
    )
    assert updated.json()["limit"] == 200_000
    cleared = api.patch(f"/clients/{client['id']}", json={"clear_credit_limit": True})
    assert cleared.json()["limit"] == 500_000
    taken = api.patch(f"/clients/{client['id']}", json={"phone": other["phone"]})
    assert taken.status_code == 409


def test_person_operations_go_through_the_box(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    created = cashier.post("/particuliers", json={"name": "Ibrahima Diop", "relation": "Prêteur"})
    assert created.status_code == 201, created.text
    person = created.json()
    borrowed = cashier.post(
        f"/particuliers/{person['id']}/operations",
        json={
            "kind": "borrow",
            "entity_code": b1,
            "amount": 500_000,
            "mode": "especes",
            "due_date": (dakar_today() + timedelta(days=41)).isoformat(),
        },
    )
    assert borrowed.status_code == 201, borrowed.text
    assert borrowed.json()["person"]["balance"] == -500_000  # je lui dois
    assert borrowed.json()["box_total"] == 500_000
    assert borrowed.json()["person"]["due_in"] == 41
    too_much = cashier.post(
        f"/particuliers/{person['id']}/operations",
        json={"kind": "repay", "entity_code": b1, "amount": 600_000, "mode": "especes"},
    )
    assert too_much.status_code == 422
    assert too_much.json()["field"] == "amount"
    repaid = cashier.post(
        f"/particuliers/{person['id']}/operations",
        json={"kind": "repay", "entity_code": b1, "amount": 200_000, "mode": "especes"},
    ).json()
    assert repaid["person"]["balance"] == -300_000
    assert repaid["box_total"] == 300_000
    nothing_owed = cashier.post(
        f"/particuliers/{person['id']}/operations",
        json={"kind": "receive", "entity_code": b1, "amount": 1, "mode": "especes"},
    )
    assert nothing_owed.status_code == 422
    listing = cashier.get("/particuliers").json()
    assert [p["balance"] for p in listing] == [-300_000]
    detail = cashier.get(f"/particuliers/{person['id']}").json()
    assert [o["kind"] for o in detail["operations"]] == ["repay", "borrow"]


def test_lend_needs_money_in_the_box_and_can_be_cancelled(
    api: TestClient, shop: dict[str, str]
) -> None:
    b1 = shop["b1"]
    person = api.post("/particuliers", json={"name": "Moussa", "entity_code": b1}).json()
    empty = api.post(
        f"/particuliers/{person['id']}/operations",
        json={"kind": "lend", "entity_code": b1, "amount": 10_000, "mode": "especes"},
    )
    assert empty.status_code == 422  # la caisse est vide
    api.post(
        f"/caisses/{b1}/mouvements", json={"direction": "in", "mode": "especes", "amount": 50_000}
    )
    lent = api.post(
        f"/particuliers/{person['id']}/operations",
        json={"kind": "lend", "entity_code": b1, "amount": 10_000, "mode": "especes"},
    ).json()
    assert lent["person"]["balance"] == 10_000  # il me doit
    undone = api.post(
        f"/particuliers/operations/{lent['operation']['id']}/annuler", json={"reason": "Erreur"}
    )
    assert undone.status_code == 200
    assert undone.json()["balance"] == 0
    assert api.get(f"/caisses/{b1}/reference").json()["total"] == 50_000
    renamed = api.patch(
        f"/particuliers/{person['id']}", json={"name": "Moussa Fall", "phone": "770001122"}
    )
    assert renamed.json()["phone"] == "+221770001122"


def test_person_of_another_branch_is_hidden(
    api: TestClient, cashier: TestClient, shop: dict[str, str]
) -> None:
    person = api.post("/particuliers", json={"name": "Lamine", "entity_code": shop["b2"]}).json()
    assert cashier.get(f"/particuliers/{person['id']}").status_code == 404
    assert cashier.get("/particuliers").json() == []
