"""Caisses et mouvements sur la vraie base (exigences CAI, critères d'acceptation du lot 1)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from hgmubarak_api.models.user import UserRole
from tests.conftest import MakeClient, MakeUser, login

pytestmark = pytest.mark.db


def move(api: TestClient, code: str, **body: Any) -> dict[str, Any]:
    response = api.post(f"/caisses/{code}/mouvements", json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def category(api: TestClient, code: str, direction: str, name: str) -> str:
    ref = api.get(f"/caisses/{code}/reference").json()
    return next(
        c["id"] for c in ref["categories"] if c["direction"] == direction and c["name"] == name
    )


@pytest.fixture
def cashier(shop: dict[str, str], make_user: MakeUser, client_factory: MakeClient) -> TestClient:
    make_user("+221770000102", UserRole.CAISSIER, entity_code=shop["b1"], full_name="Awa Sow")
    return login(client_factory(), "+221770000102")


@pytest.fixture
def boss(shop: dict[str, str], make_user: MakeUser, client_factory: MakeClient) -> TestClient:
    make_user("+221770000104", UserRole.RESPONSABLE, entity_code=shop["bm"], full_name="Fatou Ba")
    return login(client_factory(), "+221770000104")


def test_reference_lists_modes_categories_and_destinations(
    cashier: TestClient, shop: dict[str, str]
) -> None:
    ref = cashier.get(f"/caisses/{shop['b1']}/reference").json()
    assert [m["code"] for m in ref["modes"]] == ["especes", "orange_money", "wave", "virement"]
    assert ref["total"] == 0
    relations = {d["code"]: d["relation"] for d in ref["destinations"]}
    assert relations[shop["bm"]] == "parent"
    assert relations[shop["b2"]] == "sibling"
    assert ref["currencies"][0]["code"] == "EUR"


def test_entry_exit_and_balance_by_mode(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    sale = category(cashier, b1, "in", "Vente au comptant")
    move(cashier, b1, direction="in", mode="especes", amount=385_000, category_id=sale)
    move(cashier, b1, direction="in", mode="wave", amount=96_000)
    result = move(
        cashier,
        b1,
        direction="out",
        mode="especes",
        amount=5_000,
        category_id=category(cashier, b1, "out", "Transport"),
        note="Taxi livraison",
    )
    assert result["mode_balance"] == 380_000
    assert result["total"] == 476_000
    assert result["movement"]["created_by"] == "Awa Sow"
    assert result["movement"]["category"] == "Transport"
    # Les catégories utilisées en dernier sont proposées en premier (ERG-05).
    ref = cashier.get(f"/caisses/{b1}/reference").json()
    assert ref["categories"][0]["name"] == "Transport"


def test_exit_cannot_exceed_what_is_in_the_mode(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    move(cashier, b1, direction="in", mode="especes", amount=385_000)
    move(cashier, b1, direction="in", mode="wave", amount=500_000)
    response = cashier.post(
        f"/caisses/{b1}/mouvements", json={"direction": "out", "mode": "especes", "amount": 400_000}
    )
    assert response.status_code == 422
    assert response.json()["field"] == "amount"
    assert "385\u202f000 FCFA" in response.json()["detail"]


def test_category_must_match_direction(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    wrong = category(cashier, b1, "out", "Transport")
    response = cashier.post(
        f"/caisses/{b1}/mouvements",
        json={"direction": "in", "mode": "especes", "amount": 1000, "category_id": wrong},
    )
    assert response.status_code == 422
    assert response.json()["field"] == "category_id"


def test_amount_required_and_mode_unknown(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    missing = cashier.post(f"/caisses/{b1}/mouvements", json={"direction": "in", "mode": "especes"})
    assert missing.status_code == 422
    assert missing.json()["field"] == "amount"
    unknown = cashier.post(
        f"/caisses/{b1}/mouvements", json={"direction": "in", "mode": "bitcoin", "amount": 5}
    )
    assert unknown.status_code == 404
    assert unknown.json()["field"] == "mode"


def test_entry_in_foreign_currency_is_converted(api: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    result = move(
        api, b1, direction="in", mode="especes", currency_code="EUR", foreign_amount=10_050
    )
    # 100,50 € fois 655,957 = 65 923,6785 → 65 924 FCFA (arrondi bancaire)
    assert result["movement"]["amount"] == 65_924
    assert result["movement"]["foreign_amount"] == 10_050
    no_rate = api.post(
        "/parametres/devises",
        json={"code": "gnf", "name": "Franc guinéen", "symbol": "FG", "decimals": 0},
    )
    assert no_rate.status_code == 201
    response = api.post(
        f"/caisses/{b1}/mouvements",
        json={"direction": "in", "mode": "especes", "currency_code": "GNF", "foreign_amount": 9},
    )
    assert response.status_code == 422
    assert response.json()["field"] == "currency_code"


def test_cashier_cannot_touch_another_box(cashier: TestClient, shop: dict[str, str]) -> None:
    response = cashier.post(
        f"/caisses/{shop['b2']}/mouvements",
        json={"direction": "in", "mode": "especes", "amount": 1000},
    )
    assert response.status_code == 404
    assert cashier.get(f"/caisses/{shop['b2']}/reference").status_code == 404
    page = cashier.get("/caisses/mouvements").json()
    assert page["count"] == 0
    assert [e["code"] for e in cashier.get("/caisses/soldes").json()["entities"]] == [shop["b1"]]


def test_cashier_cannot_cancel_but_manager_can(
    cashier: TestClient, boss: TestClient, shop: dict[str, str]
) -> None:
    b1 = shop["b1"]
    entry = move(cashier, b1, direction="in", mode="especes", amount=10_000)["movement"]
    assert (
        cashier.post(
            f"/caisses/mouvements/{entry['id']}/annuler", json={"reason": "Erreur"}
        ).status_code
        == 403
    )
    result = boss.post(f"/caisses/mouvements/{entry['id']}/annuler", json={"reason": "Doublon"})
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 0
    again = boss.post(f"/caisses/mouvements/{entry['id']}/annuler", json={"reason": "Doublon"})
    assert again.status_code == 409
    items = boss.get("/caisses/mouvements").json()["items"]
    assert {i["kind"] for i in items} == {"entry", "cancel"}
    assert next(i for i in items if i["kind"] == "entry")["cancelled"] is True


def test_cancel_entry_already_spent_is_refused(boss: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    entry = move(boss, b1, direction="in", mode="especes", amount=10_000)["movement"]
    move(boss, b1, direction="out", mode="especes", amount=8_000)
    response = boss.post(f"/caisses/mouvements/{entry['id']}/annuler", json={"reason": "Erreur"})
    assert response.status_code == 422


def test_transfer_branch_to_parent_is_in_transit_on_both_sides(
    cashier: TestClient, boss: TestClient, shop: dict[str, str]
) -> None:
    b1, bm = shop["b1"], shop["bm"]
    move(cashier, b1, direction="in", mode="especes", amount=385_000)
    move(boss, bm, direction="in", mode="especes", amount=2_450_000)
    sent = cashier.post(
        f"/caisses/{b1}/transferts",
        json={
            "to_code": bm,
            "from_mode": "especes",
            "amount": 250_000,
            "note": "Versement du soir",
        },
    )
    assert sent.status_code == 201, sent.text
    transfer = sent.json()
    assert transfer["status"] == "sent"
    assert transfer["can_cancel"] is True
    assert transfer["can_receive"] is False

    soldes = boss.get("/caisses/soldes").json()
    rows = {e["code"]: e for e in soldes["entities"]}
    assert rows[b1]["total"] == 135_000
    assert rows[b1]["transit_out"] == 250_000
    assert rows[bm]["transit_in"] == 250_000
    # Critère : somme des caisses + argent en transit = solde consolidé.
    assert soldes["totals"]["boxes"] == 2_585_000
    assert soldes["totals"]["transit"] == 250_000
    assert soldes["totals"]["consolidated"] == 2_835_000

    pending = boss.get("/caisses/transferts").json()
    assert [p["id"] for p in pending] == [transfer["id"]]
    assert pending[0]["can_receive"] is True
    assert cashier.post(f"/caisses/transferts/{transfer['id']}/recevoir").status_code == 403
    received = boss.post(f"/caisses/transferts/{transfer['id']}/recevoir")
    assert received.status_code == 200, received.text
    assert received.json()["status"] == "received"
    after = boss.get("/caisses/soldes").json()
    assert after["totals"]["transit"] == 0
    assert after["totals"]["consolidated"] == 2_835_000  # un mouvement interne ne change rien
    assert boss.post(f"/caisses/transferts/{transfer['id']}/recevoir").status_code == 409


def test_sender_can_cancel_a_pending_transfer(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    move(cashier, b1, direction="in", mode="especes", amount=100_000)
    transfer = cashier.post(
        f"/caisses/{b1}/transferts",
        json={"to_code": shop["bm"], "from_mode": "especes", "amount": 60_000},
    ).json()
    cancelled = cashier.post(
        f"/caisses/transferts/{transfer['id']}/annuler", json={"reason": "Mauvais montant"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cashier.get(f"/caisses/{b1}/reference").json()["total"] == 100_000


def test_mode_change_in_same_box_is_immediate(cashier: TestClient, shop: dict[str, str]) -> None:
    b1 = shop["b1"]
    move(cashier, b1, direction="in", mode="especes", amount=100_000)
    same = cashier.post(
        f"/caisses/{b1}/transferts",
        json={"to_code": b1, "from_mode": "especes", "to_mode": "especes", "amount": 1},
    )
    assert same.status_code == 422
    assert same.json()["field"] == "to_mode"
    done = cashier.post(
        f"/caisses/{b1}/transferts",
        json={"to_code": b1, "from_mode": "especes", "to_mode": "wave", "amount": 40_000},
    )
    assert done.status_code == 201
    assert done.json()["status"] == "received"
    modes = {
        m["code"]: m["balance"] for m in cashier.get(f"/caisses/{b1}/reference").json()["modes"]
    }
    assert modes["especes"] == 60_000
    assert modes["wave"] == 40_000
    assert cashier.get("/caisses/transferts").json() == []  # pas de transit


def test_transfer_to_unrelated_entity_is_refused(api: TestClient, shop: dict[str, str]) -> None:
    other = api.post("/entites", json={"type": "societe_mere", "name": "Autre groupe"}).json()[
        "code"
    ]
    move(api, shop["b1"], direction="in", mode="especes", amount=1000)
    response = api.post(
        f"/caisses/{shop['b1']}/transferts",
        json={"to_code": other, "from_mode": "especes", "amount": 500},
    )
    assert response.status_code == 422
    assert response.json()["field"] == "to_code"


def test_movement_filters_and_export(boss: TestClient, shop: dict[str, str]) -> None:
    b1, b2, bm = shop["b1"], shop["b2"], shop["bm"]
    move(boss, b1, direction="in", mode="especes", amount=1000, party="=HYPERLINK(1)")
    move(boss, b2, direction="in", mode="wave", amount=2000, note="Vente Thiès")
    move(boss, bm, direction="in", mode="especes", amount=4000)
    everything = boss.get("/caisses/mouvements").json()
    assert everything["count"] == 3
    assert everything["total_in"] == 7000
    only_b2 = boss.get("/caisses/mouvements", params={"sous": b2}).json()
    assert [i["entity_code"] for i in only_b2["items"]] == [b2]
    bm_alone = boss.get("/caisses/mouvements", params={"sous": bm, "inclure_sous": "false"}).json()
    assert bm_alone["count"] == 1
    by_mode = boss.get("/caisses/mouvements", params={"mode": "wave"}).json()
    assert by_mode["count"] == 1
    by_text = boss.get("/caisses/mouvements", params={"q": "thiès"}).json()
    assert by_text["count"] == 1
    by_type = boss.get("/caisses/mouvements", params={"type": "exit"}).json()
    assert by_type["count"] == 0
    csv = boss.get("/caisses/mouvements.csv")
    assert csv.status_code == 200
    assert "'=HYPERLINK(1)" in csv.text  # pas de formule exécutée dans le tableur


def test_movements_are_append_only_in_database(
    db_session: Session, cashier: TestClient, shop: dict[str, str]
) -> None:
    move(cashier, shop["b1"], direction="in", mode="especes", amount=1000)
    with pytest.raises(DBAPIError), db_session.begin_nested():
        db_session.execute(text("UPDATE cash_movement SET amount = 1"))
    with pytest.raises(DBAPIError), db_session.begin_nested():
        db_session.execute(text("DELETE FROM cash_movement"))


def test_inactive_entity_refuses_writes(api: TestClient, shop: dict[str, str]) -> None:
    b2 = shop["b2"]
    assert api.post(f"/entites/{b2}/desactiver", json={"reason": "Fermée"}).status_code == 200
    response = api.post(
        f"/caisses/{b2}/mouvements", json={"direction": "in", "mode": "especes", "amount": 1}
    )
    assert response.status_code == 409
