"""Taux du jour depuis un service gratuit (PRM-04), modifiable dans les paramètres.

- ExchangeRate-API, accès libre (sans clé, mis à jour une fois par jour, attribution demandée) ;
- Frankfurter (taux de référence de la BCE, sans clé) ;
- aucun : saisie manuelle.

Sécurité : seules ces deux adresses fixes sont appelées (pas d'adresse venant de l'utilisateur),
délai court, réponse limitée en taille, chaque taux vérifié (nombre fini, strictement positif).
En cas d'échec, rien n'est enregistré : le dernier taux connu reste proposé et signalé.

Tâche planifiée : `uv run python -m hgmubarak_api.rates` (toutes les heures ; chaque
organisation est servie une fois par jour, à partir de l'heure choisie).
"""

import json
import re
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.ledger import org_settings, today
from hgmubarak_api.logging import get_logger
from hgmubarak_api.models.finance import (
    Currency,
    ExchangeRate,
    OrgSettings,
    RateProvider,
    RateSource,
)

log = get_logger(__name__)

ER_API_URL = "https://open.er-api.com/v6/latest/{base}"
FRANKFURTER_URL = "https://api.frankfurter.dev/v1/latest?base=EUR"
# Parités fixes avec l'euro (franc CFA UEMOA et CEMAC).
EUR_PEGS = {"XOF": Decimal("655.957"), "XAF": Decimal("655.957")}
MAX_BYTES = 200_000
TIMEOUT_SECONDS = 10
PRECISION = Decimal("0.0000000001")
CODE = re.compile(r"^[A-Z]{3}$")

Fetch = Callable[[str], dict[str, object]]


class RatesError(RuntimeError):
    """Le service n'a pas répondu ou sa réponse n'est pas exploitable."""


def http_json(url: str) -> dict[str, object]:  # pragma: no cover  (réseau réel)
    # Adresse choisie parmi les constantes ci-dessus (jamais fournie par l'utilisateur).
    if not url.startswith((ER_API_URL.split("{")[0], FRANKFURTER_URL)):
        raise RatesError("adresse non autorisée")
    request = Request(url, headers={"User-Agent": "HGMubarak/1.0"})  # noqa: S310  # nosemgrep
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310  # nosemgrep
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise RatesError("réponse trop longue")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise RatesError("réponse inattendue")
    return data


def _number(value: object) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise RatesError("taux illisible") from exc
    if not number.is_finite() or number <= 0:
        raise RatesError("taux invalide")
    return number


def _rates(data: dict[str, object], key: str) -> dict[str, object]:
    rates = data.get(key)
    if not isinstance(rates, dict):
        raise RatesError("taux absents de la réponse")
    return rates


def fetch_rates(
    provider: RateProvider, reference: str, codes: list[str], fetch: Fetch = http_json
) -> dict[str, Decimal]:
    """{code: unités de référence pour 1 unité} ; codes absents du service : omis."""
    if not CODE.match(reference):
        raise RatesError("monnaie de référence invalide")
    wanted = [c for c in codes if CODE.match(c) and c != reference]
    result: dict[str, Decimal] = {}
    if provider is RateProvider.ER_API:
        data = fetch(ER_API_URL.format(base=reference))
        if data.get("result") != "success":
            raise RatesError("le service a refusé la demande")
        rates = _rates(data, "rates")
        for code in wanted:
            if code in rates:
                result[code] = (Decimal(1) / _number(rates[code])).quantize(PRECISION)
    elif provider is RateProvider.FRANKFURTER:
        rates = _rates(fetch(FRANKFURTER_URL), "rates")
        per_eur = EUR_PEGS.get(reference) or (
            _number(rates[reference]) if reference in rates else None
        )
        if per_eur is None:
            raise RatesError("monnaie de référence absente du service")
        for code in wanted:
            if code == "EUR":
                result[code] = per_eur.quantize(PRECISION)
            elif code in rates:
                result[code] = (per_eur / _number(rates[code])).quantize(PRECISION)
    return result


def refresh(
    db: Session,
    *,
    actor_id: str | None,
    ip_address: str | None,
    now: datetime | None = None,
    fetch: Fetch = http_json,
) -> tuple[list[str], list[str]]:
    """Récupère et enregistre le taux du jour : (devises mises à jour, devises sans taux).

    Lève RatesError si le service échoue ; rien n'est alors enregistré.
    """
    settings = org_settings(db)
    if settings.rate_provider is RateProvider.NONE:
        raise RatesError("aucun service choisi")
    currencies = list(
        db.scalars(
            select(Currency).where(
                Currency.is_active.is_(True),
                Currency.is_reference.is_(False),
                Currency.fixed_rate.is_(None),
            )
        )
    )
    codes = [c.code for c in currencies]
    if not codes:
        return [], []
    found = fetch_rates(settings.rate_provider, settings.reference_currency, codes, fetch)
    on = today(settings, now)
    for code, rate in found.items():
        db.add(
            ExchangeRate(
                currency_code=code,
                rate=rate,
                rate_date=on,
                source=RateSource.ONLINE,
                provider=settings.rate_provider.value,
            )
        )
    record_audit(
        db,
        action="taux.actualiser",
        object_type="taux",
        actor_id=actor_id,
        after={"date": on.isoformat(), "taux": {k: str(v) for k, v in found.items()}},
        ip_address=ip_address,
        tenant_id=str(settings.tenant_id),
    )
    missing = [c for c in codes if c not in found]
    return sorted(found), missing


def due(db: Session, settings: OrgSettings, now: datetime) -> bool:
    """La récupération quotidienne est-elle à faire pour cette organisation ?"""
    if settings.rate_provider is RateProvider.NONE:
        return False
    local = now.astimezone(ZoneInfo(settings.timezone))
    if local.hour < settings.rate_hour:
        return False
    done = db.scalar(
        select(ExchangeRate.id)
        .where(
            ExchangeRate.rate_date == local.date(),
            ExchangeRate.source == RateSource.ONLINE,
        )
        .limit(1)
    )
    return done is None


def run_all(db: Session, now: datetime, fetch: Fetch = http_json) -> dict[str, str]:
    """Passe sur chaque organisation active ; une erreur n'arrête pas les autres."""
    from hgmubarak_api.db import use_bypass, use_tenant
    from hgmubarak_api.models.tenant import Tenant

    use_bypass(db)
    tenants = list(db.scalars(select(Tenant).where(Tenant.is_active.is_(True))))
    report: dict[str, str] = {}
    for tenant in tenants:
        use_tenant(db, tenant.id)
        settings = org_settings(db)
        if not due(db, settings, now):
            report[tenant.code] = "rien à faire"
            continue
        try:
            updated, missing = refresh(db, actor_id=None, ip_address=None, now=now, fetch=fetch)
        except RatesError as exc:
            db.rollback()
            log.warning("rates.failed", tenant=tenant.code, reason=str(exc))
            report[tenant.code] = f"échec : {exc}"
            continue
        db.commit()
        report[tenant.code] = f"{len(updated)} taux" + (
            f", sans taux : {missing}" if missing else ""
        )
    return report


def main() -> None:  # pragma: no cover  (point d'entrée en ligne de commande)
    from hgmubarak_api.db import get_engine

    with Session(get_engine(), expire_on_commit=False) as session:
        for tenant, result in run_all(session, datetime.now(ZoneInfo("UTC"))).items():
            print(f"{tenant} : {result}")


if __name__ == "__main__":
    main()
