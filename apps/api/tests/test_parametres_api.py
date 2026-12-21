"""Paramètres et taux du jour (exigences PRM, critère « une devise GNF ajoutée est utilisable »)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from hgmubarak_api.db import use_tenant
from hgmubarak_api.ledger import org_settings
from hgmubarak_api.models.finance import RateProvider
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import UserRole
from hgmubarak_api.rates import RatesError, due, fetch_rates, run_all
from tests.conftest import MakeClient, MakeUser, login

pytestmark = pytest.mark.db


def er_api(rates: dict[str, float]) -> Any:
    def fetch(url: str) -> dict[str, object]:
        assert url == "https://open.er-api.com/v6/latest/XOF"
        return {"result": "success", "rates": rates}

    return fetch


def test_defaults_of_a_new_organisation(api: TestClient) -> None:
    data = api.get("/parametres").json()
    assert data["settings"]["reference_currency"] == "XOF"
    assert data["settings"]["rate_provider"] == "er-api"
    codes = [c["code"] for c in data["currencies"]]
    assert codes == ["XOF", "EUR"]
    eur = data["currencies"][1]
    assert Decimal(eur["current"]["rate"]) == Decimal("655.957")
    assert [m["code"] for m in data["modes"] if m["is_active"]] == [
        "especes",
        "orange_money",
        "wave",
        "virement",
    ]
    assert {c["direction"] for c in data["categories"]} == {"in", "out"}


def test_gnf_added_is_usable_immediately_with_a_rate(api: TestClient, shop: dict[str, str]) -> None:
    created = api.post(
        "/parametres/devises",
        json={
            "code": "gnf",
            "name": "Franc guinéen",
            "symbol": "FG",
            "decimals": 0,
            "rate": "0.0703",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["code"] == "GNF"
    assert created.json()["current"]["source"] == "manual"
    entry = api.post(
        f"/caisses/{shop['b1']}/mouvements",
        json={
            "direction": "in",
            "mode": "especes",
            "currency_code": "GNF",
            "foreign_amount": 1_000_000,
        },
    )
    assert entry.status_code == 201, entry.text
    assert entry.json()["movement"]["amount"] == 70_300


def test_currency_code_and_duplicates(api: TestClient) -> None:
    bad = api.post(
        "/parametres/devises", json={"code": "U5", "name": "x", "symbol": "x", "decimals": 2}
    )
    assert bad.status_code == 422
    assert bad.json()["field"] == "code"
    dup = api.post(
        "/parametres/devises", json={"code": "EUR", "name": "x", "symbol": "x", "decimals": 2}
    )
    assert dup.status_code == 409
    assert dup.json()["field"] == "code"


def test_manual_rate_replaces_and_history_is_kept(api: TestClient) -> None:
    api.post(
        "/parametres/devises", json={"code": "USD", "name": "Dollar", "symbol": "$", "decimals": 2}
    )
    first = api.post("/parametres/devises/USD/taux", json={"rate": "605.40"})
    assert first.status_code == 201
    second = api.post("/parametres/devises/USD/taux", json={"rate": "606.10", "note": "Banque"})
    assert Decimal(second.json()["current"]["rate"]) == Decimal("606.10")
    history = api.get("/parametres/devises/USD/taux").json()
    assert [Decimal(h["rate"]) for h in history] == [Decimal("606.10"), Decimal("605.40")]
    reference = api.post("/parametres/devises/XOF/taux", json={"rate": "2"})
    assert reference.status_code == 422
    fixed = api.post("/parametres/devises/EUR/taux", json={"rate": "2"})
    assert fixed.status_code == 422


def test_reference_currency_cannot_be_turned_off(api: TestClient) -> None:
    assert api.patch("/parametres/devises/XOF", json={"is_active": False}).status_code == 422
    renamed = api.patch("/parametres/devises/EUR", json={"name": "Euro (zone euro)"})
    assert renamed.json()["name"] == "Euro (zone euro)"
    assert api.patch("/parametres/devises/ZZZ", json={"name": "x"}).status_code == 404


def test_refresh_from_free_service(api: TestClient) -> None:
    api.post(
        "/parametres/devises", json={"code": "USD", "name": "Dollar", "symbol": "$", "decimals": 2}
    )
    api.post(
        "/parametres/devises", json={"code": "GNF", "name": "Franc", "symbol": "FG", "decimals": 0}
    )
    api.app.state.fetch_rates = er_api({"USD": 0.00165, "GNF": 14.2})  # type: ignore[attr-defined]
    result = api.post("/parametres/taux/actualiser")
    assert result.status_code == 200, result.text
    assert result.json() == {"updated": ["GNF", "USD"], "missing": []}
    usd = next(c for c in api.get("/parametres").json()["currencies"] if c["code"] == "USD")
    assert usd["current"]["source"] == "online"
    assert usd["current"]["stale"] is False
    assert Decimal(usd["current"]["rate"]) == Decimal("606.0606060606")


def test_refresh_failure_keeps_last_rate(api: TestClient) -> None:
    api.post(
        "/parametres/devises",
        json={"code": "USD", "name": "Dollar", "symbol": "$", "decimals": 2, "rate": "600"},
    )

    def broken(_url: str) -> dict[str, object]:
        raise OSError("réseau coupé")

    api.app.state.fetch_rates = broken  # type: ignore[attr-defined]
    response = api.post("/parametres/taux/actualiser")
    assert response.status_code == 502
    usd = next(c for c in api.get("/parametres").json()["currencies"] if c["code"] == "USD")
    assert Decimal(usd["current"]["rate"]) == Decimal("600")


def test_manual_provider_and_settings(api: TestClient) -> None:
    updated = api.patch(
        "/parametres/reglages",
        json={
            "rate_provider": "none",
            "rate_hour": 7,
            "reminder_days": 10,
            "default_credit_limit": 300000,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["rate_provider"] == "none"
    assert api.post("/parametres/taux/actualiser").status_code == 422
    cleared = api.patch("/parametres/reglages", json={"clear_credit_limit": True})
    assert cleared.json()["default_credit_limit"] is None
    assert api.patch("/parametres/reglages", json={"rate_hour": 30}).status_code == 422


def test_modes_create_toggle_and_cut_for_an_entity(api: TestClient, shop: dict[str, str]) -> None:
    created = api.post("/parametres/modes", json={"name": "Free Money", "kind": "mobile"})
    assert created.status_code == 201
    mode = created.json()
    assert mode["code"] == "free_money"
    assert (
        api.post("/parametres/modes", json={"name": "Free money", "kind": "mobile"}).status_code
        == 409
    )
    wave = next(m for m in api.get("/parametres").json()["modes"] if m["code"] == "wave")
    cut = api.put(
        f"/parametres/modes/{wave['id']}/entites-coupees", json={"entity_codes": [shop["b2"]]}
    )
    assert cut.json()["off_entities"] == [shop["b2"]]
    b2_modes = [m["code"] for m in api.get(f"/caisses/{shop['b2']}/reference").json()["modes"]]
    assert "wave" not in b2_modes
    assert "free_money" in b2_modes
    refused = api.post(
        f"/caisses/{shop['b2']}/mouvements", json={"direction": "in", "mode": "wave", "amount": 1}
    )
    assert refused.status_code == 422
    assert refused.json()["field"] == "mode"
    off = api.patch(f"/parametres/modes/{mode['id']}", json={"is_active": False})
    assert off.json()["is_active"] is False


def test_categories(api: TestClient) -> None:
    created = api.post("/parametres/categories", json={"direction": "out", "name": "Électricité"})
    assert created.status_code == 201
    category = created.json()
    dup = api.post("/parametres/categories", json={"direction": "out", "name": "Électricité"})
    assert dup.status_code == 409
    assert dup.json()["field"] == "name"
    same_name_other_side = api.post(
        "/parametres/categories", json={"direction": "in", "name": "Électricité"}
    )
    assert same_name_other_side.status_code == 201
    renamed = api.patch(
        f"/parametres/categories/{category['id']}", json={"name": "Eau et électricité"}
    )
    assert renamed.json()["name"] == "Eau et électricité"
    taken = api.patch(f"/parametres/categories/{category['id']}", json={"name": "Transport"})
    assert taken.status_code == 409


def test_cashier_cannot_change_settings(
    shop: dict[str, str], make_user: MakeUser, client_factory: MakeClient
) -> None:
    make_user("+221770000102", UserRole.CAISSIER, entity_code=shop["b1"])
    cashier = login(client_factory(), "+221770000102")
    assert cashier.get("/parametres").status_code == 403
    assert cashier.post("/parametres/devises/EUR/taux", json={"rate": "1"}).status_code == 403


def test_daily_job_runs_once_after_the_chosen_hour(
    db_session: Session, api: TestClient, tenant: Tenant
) -> None:
    api.post(
        "/parametres/devises", json={"code": "USD", "name": "Dollar", "symbol": "$", "decimals": 2}
    )
    before_hour = datetime(2026, 12, 21, 5, 0, tzinfo=UTC)
    after_hour = datetime(2026, 12, 21, 7, 0, tzinfo=UTC)
    fetch = er_api({"USD": 0.002})
    assert run_all(db_session, before_hour, fetch)[tenant.code] == "rien à faire"
    assert run_all(db_session, after_hour, fetch)[tenant.code] == "1 taux"
    use_tenant(db_session, tenant.id)
    assert due(db_session, org_settings(db_session), after_hour) is False


def test_fetch_rates_frankfurter_and_errors() -> None:
    def frankfurter(url: str) -> dict[str, object]:
        assert url.startswith("https://api.frankfurter.dev/")
        return {"rates": {"USD": 1.08, "GNF": 9300}}

    rates = fetch_rates(RateProvider.FRANKFURTER, "XOF", ["USD", "GNF", "EUR", "CNY"], frankfurter)
    assert rates["EUR"] == Decimal("655.957")
    assert rates["USD"] == Decimal("607.3675925926")
    assert "CNY" not in rates
    with pytest.raises(RatesError):
        fetch_rates(RateProvider.ER_API, "XOF", ["USD"], lambda _u: {"result": "error"})
    with pytest.raises(RatesError):
        fetch_rates(
            RateProvider.ER_API,
            "XOF",
            ["USD"],
            lambda _u: {"result": "success", "rates": {"USD": -1}},
        )
    with pytest.raises(RatesError):
        fetch_rates(
            RateProvider.ER_API,
            "XOF",
            ["USD"],
            lambda _u: {"result": "success", "rates": {"USD": "x"}},
        )
    with pytest.raises(RatesError):
        fetch_rates(RateProvider.ER_API, "xof/../", ["USD"], er_api({}))
    with pytest.raises(RatesError):
        fetch_rates(RateProvider.FRANKFURTER, "GHS", ["USD"], lambda _u: {"rates": {"USD": 1}})
    with pytest.raises(RatesError):
        fetch_rates(RateProvider.FRANKFURTER, "XOF", ["USD"], lambda _u: {"rates": []})
