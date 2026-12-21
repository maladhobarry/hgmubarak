"""Paramètres de l'organisation (PRM-01 à 07) : devises, taux, modes, catégories, seuils.

Droits : module « parametres » ; lire pour consulter, créer pour ajouter, modifier pour changer
(taux du jour compris). Chaque écriture est inscrite au journal d'audit.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.deps import Principal, SessionDep, client_ip, require
from hgmubarak_api.entites import _get as get_entity
from hgmubarak_api.i18n import error
from hgmubarak_api.ledger import current_rate, org_settings, today
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.finance import (
    Category,
    Currency,
    Direction,
    ExchangeRate,
    ModeKind,
    PaymentMode,
    PaymentModeOff,
    RateProvider,
    RateSource,
)
from hgmubarak_api.permissions import Action, Module
from hgmubarak_api.rates import RatesError, refresh

router = APIRouter(prefix="/parametres", tags=["parametres"])

CanRead = Annotated[Principal, Depends(require(Module.PARAMETRES, Action.LIRE))]
CanCreate = Annotated[Principal, Depends(require(Module.PARAMETRES, Action.CREER))]
CanEdit = Annotated[Principal, Depends(require(Module.PARAMETRES, Action.MODIFIER))]

# ---------- schémas ----------


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reference_currency: str
    timezone: str
    rate_provider: RateProvider
    rate_hour: int
    default_credit_limit: int | None
    reminder_days: int
    rate_tolerance_pct: Decimal


class SettingsUpdate(BaseModel):
    rate_provider: RateProvider | None = None
    rate_hour: int | None = Field(default=None, ge=0, le=23)
    default_credit_limit: int | None = Field(default=None, ge=0)
    clear_credit_limit: bool = False
    reminder_days: int | None = Field(default=None, ge=1, le=365)
    rate_tolerance_pct: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)


class RateOut(BaseModel):
    rate: Decimal | None
    rate_date: date | None
    source: RateSource | None
    provider: str | None
    at: datetime | None
    stale: bool


class CurrencyOut(BaseModel):
    code: str
    name: str
    symbol: str
    decimals: int
    is_reference: bool
    fixed_rate: Decimal | None
    is_active: bool
    current: RateOut


class CurrencyCreate(BaseModel):
    code: str = Field(min_length=1, max_length=8)
    name: str = Field(min_length=1, max_length=60)
    symbol: str = Field(min_length=1, max_length=8)
    decimals: int = Field(ge=0, le=4)
    fixed_rate: Decimal | None = Field(default=None, gt=0)
    rate: Decimal | None = Field(default=None, gt=0, description="Taux du jour, facultatif")


class CurrencyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    symbol: str | None = Field(default=None, min_length=1, max_length=8)
    is_active: bool | None = None
    fixed_rate: Decimal | None = Field(default=None, gt=0)
    clear_fixed_rate: bool = False


class RateCreate(BaseModel):
    rate: Decimal = Field(gt=0, max_digits=24, decimal_places=10)
    note: str | None = Field(default=None, max_length=300)


class RateRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rate: Decimal
    rate_date: date
    source: RateSource
    provider: str | None
    note: str | None
    created_at: datetime


class RefreshOut(BaseModel):
    updated: list[str]
    missing: list[str]


class ModeOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    kind: ModeKind
    sort: int
    is_active: bool
    off_entities: list[str]


class ModeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    kind: ModeKind


class ModeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    is_active: bool | None = None
    sort: int | None = Field(default=None, ge=0, le=999)


class ModeOff(BaseModel):
    entity_codes: list[str] = Field(max_length=500)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    direction: Direction
    name: str
    sort: int
    is_active: bool


class CategoryCreate(BaseModel):
    direction: Direction
    name: str = Field(min_length=1, max_length=60)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    is_active: bool | None = None
    sort: int | None = Field(default=None, ge=0, le=999)


class ParametresOut(BaseModel):
    settings: SettingsOut
    currencies: list[CurrencyOut]
    modes: list[ModeOut]
    categories: list[CategoryOut]


# ---------- utilitaires ----------


def currency_out(db: Session, currency: Currency, on: date) -> CurrencyOut:
    rate = current_rate(db, currency, on)
    return CurrencyOut(
        code=currency.code,
        name=currency.name,
        symbol=currency.symbol,
        decimals=currency.decimals,
        is_reference=currency.is_reference,
        fixed_rate=currency.fixed_rate,
        is_active=currency.is_active,
        current=RateOut(
            rate=rate.rate,
            rate_date=rate.rate_date,
            source=rate.source,
            provider=rate.provider,
            at=rate.at,
            stale=rate.stale,
        ),
    )


def mode_out(db: Session, mode: PaymentMode) -> ModeOut:
    codes = db.scalars(
        select(Entity.code)
        .join(PaymentModeOff, PaymentModeOff.entity_id == Entity.id)
        .where(PaymentModeOff.mode_id == mode.id)
        .order_by(Entity.code)
    )
    return ModeOut(
        id=mode.id,
        code=mode.code,
        name=mode.name,
        kind=mode.kind,
        sort=mode.sort,
        is_active=mode.is_active,
        off_entities=list(codes),
    )


def _currency(db: Session, code: str) -> Currency:
    found = db.scalar(select(Currency).where(Currency.code == code.upper()))
    if found is None:
        raise error(status.HTTP_404_NOT_FOUND, "currency_not_found", code=code)
    return found


def _audit(
    db: Session,
    request: Request,
    principal: Principal,
    action: str,
    object_type: str,
    object_id: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    record_audit(
        db,
        action=action,
        object_type=object_type,
        object_id=object_id,
        actor_id=principal.user_id,
        before=before,
        after=after,
        ip_address=client_ip(request),
        tenant_id=str(principal.user.tenant_id),
    )


def _slug(name: str) -> str:
    import unicodedata

    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "_".join("".join(c if c.isalnum() else " " for c in ascii_name.lower()).split())[:30]


# ---------- lecture ----------


@router.get("", response_model=ParametresOut)
def get_parametres(principal: CanRead, db: SessionDep) -> ParametresOut:
    settings = org_settings(db)
    on = today(settings)
    currencies = db.scalars(select(Currency).order_by(Currency.is_reference.desc(), Currency.code))
    modes = db.scalars(select(PaymentMode).order_by(PaymentMode.sort, PaymentMode.name))
    categories = db.scalars(
        select(Category).order_by(Category.direction, Category.sort, Category.name)
    )
    return ParametresOut(
        settings=SettingsOut.model_validate(settings),
        currencies=[currency_out(db, c, on) for c in currencies],
        modes=[mode_out(db, m) for m in modes],
        categories=[CategoryOut.model_validate(c) for c in categories],
    )


# ---------- réglages ----------


@router.patch("/reglages", response_model=SettingsOut)
def update_settings(
    body: SettingsUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> SettingsOut:
    settings = org_settings(db)
    before = SettingsOut.model_validate(settings).model_dump(mode="json")
    changes = body.model_dump(exclude_unset=True, exclude={"clear_credit_limit"})
    for key, value in changes.items():
        if value is not None:
            setattr(settings, key, value)
    if body.clear_credit_limit:
        settings.default_credit_limit = None
    db.flush()
    after = SettingsOut.model_validate(settings).model_dump(mode="json")
    _audit(db, request, principal, "parametres.modifier", "reglages", "org", before, after)
    db.commit()
    return SettingsOut.model_validate(settings)


# ---------- devises et taux ----------


@router.post("/devises", response_model=CurrencyOut, status_code=status.HTTP_201_CREATED)
def create_currency(
    body: CurrencyCreate, request: Request, principal: CanCreate, db: SessionDep
) -> CurrencyOut:
    code = body.code.strip().upper()
    if len(code) != 3 or not code.isascii() or not code.isalpha():
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "currency_code_invalid", field="code")
    if db.scalar(select(Currency.id).where(Currency.code == code)) is not None:
        raise error(status.HTTP_409_CONFLICT, "currency_exists", field="code", code=code)
    currency = Currency(
        code=code,
        name=body.name.strip(),
        symbol=body.symbol.strip(),
        decimals=body.decimals,
        is_reference=False,
        fixed_rate=body.fixed_rate,
        is_active=True,
    )
    db.add(currency)
    settings = org_settings(db)
    on = today(settings)
    if body.rate is not None and body.fixed_rate is None:
        db.add(
            ExchangeRate(
                currency_code=code,
                rate=body.rate,
                rate_date=on,
                source=RateSource.MANUAL,
                created_by=principal.user.id,
            )
        )
    db.flush()
    after = {"code": code, "name": currency.name, "decimals": body.decimals}
    if body.rate is not None:
        after["rate"] = str(body.rate)
    _audit(db, request, principal, "devise.creer", "devise", code, None, after)
    db.commit()
    return currency_out(db, currency, on)


@router.patch("/devises/{code}", response_model=CurrencyOut)
def update_currency(
    code: str, body: CurrencyUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> CurrencyOut:
    currency = _currency(db, code)
    if currency.is_reference and (
        body.is_active is False or body.fixed_rate is not None or body.clear_fixed_rate
    ):
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "currency_reference")
    before = {
        "name": currency.name,
        "symbol": currency.symbol,
        "is_active": currency.is_active,
        "fixed_rate": str(currency.fixed_rate) if currency.fixed_rate else None,
    }
    if body.name is not None:
        currency.name = body.name.strip()
    if body.symbol is not None:
        currency.symbol = body.symbol.strip()
    if body.is_active is not None:
        currency.is_active = body.is_active
    if body.fixed_rate is not None:
        currency.fixed_rate = body.fixed_rate
    if body.clear_fixed_rate:
        currency.fixed_rate = None
    db.flush()
    after = {
        "name": currency.name,
        "symbol": currency.symbol,
        "is_active": currency.is_active,
        "fixed_rate": str(currency.fixed_rate) if currency.fixed_rate else None,
    }
    _audit(db, request, principal, "devise.modifier", "devise", currency.code, before, after)
    db.commit()
    return currency_out(db, currency, today(org_settings(db)))


@router.post("/devises/{code}/taux", response_model=CurrencyOut, status_code=201)
def set_rate(
    code: str, body: RateCreate, request: Request, principal: CanEdit, db: SessionDep
) -> CurrencyOut:
    """Taux saisi à la main pour aujourd'hui : il remplace celui du service, et reste tracé."""
    currency = _currency(db, code)
    if currency.is_reference or currency.fixed_rate is not None:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "currency_reference", field="rate")
    settings = org_settings(db)
    on = today(settings)
    previous = current_rate(db, currency, on)
    db.add(
        ExchangeRate(
            currency_code=currency.code,
            rate=body.rate,
            rate_date=on,
            source=RateSource.MANUAL,
            created_by=principal.user.id,
            note=body.note,
        )
    )
    db.flush()
    _audit(
        db,
        request,
        principal,
        "taux.saisir",
        "devise",
        currency.code,
        {"rate": str(previous.rate) if previous.rate else None},
        {"rate": str(body.rate), "date": on.isoformat(), "note": body.note},
    )
    db.commit()
    return currency_out(db, currency, on)


@router.get("/devises/{code}/taux", response_model=list[RateRow])
def rate_history(code: str, principal: CanRead, db: SessionDep) -> list[RateRow]:
    currency = _currency(db, code)
    rows = db.scalars(
        select(ExchangeRate)
        .where(ExchangeRate.currency_code == currency.code)
        .order_by(ExchangeRate.rate_date.desc(), ExchangeRate.created_at.desc())
        .limit(90)
    )
    return [RateRow.model_validate(r) for r in rows]


@router.post("/taux/actualiser", response_model=RefreshOut)
def refresh_rates(request: Request, principal: CanEdit, db: SessionDep) -> RefreshOut:
    if org_settings(db).rate_provider is RateProvider.NONE:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "rates_manual_only")
    try:
        updated, missing = refresh(
            db,
            actor_id=principal.user_id,
            ip_address=client_ip(request),
            fetch=request.app.state.fetch_rates,
        )
    except (RatesError, OSError, ValueError) as exc:
        db.rollback()
        raise error(status.HTTP_502_BAD_GATEWAY, "rates_failed") from exc
    db.commit()
    return RefreshOut(updated=updated, missing=missing)


# ---------- modes de paiement ----------


def _mode(db: Session, mode_id: uuid.UUID) -> PaymentMode:
    mode = db.get(PaymentMode, mode_id)
    if mode is None:
        raise error(status.HTTP_404_NOT_FOUND, "mode_not_found")
    return mode


@router.post("/modes", response_model=ModeOut, status_code=status.HTTP_201_CREATED)
def create_mode(
    body: ModeCreate, request: Request, principal: CanCreate, db: SessionDep
) -> ModeOut:
    code = _slug(body.name) or "mode"
    if db.scalar(select(PaymentMode.id).where(PaymentMode.code == code)) is not None:
        raise error(status.HTTP_409_CONFLICT, "mode_exists", field="name")
    last = db.scalars(select(PaymentMode.sort).order_by(PaymentMode.sort.desc())).first() or 0
    mode = PaymentMode(code=code, name=body.name.strip(), kind=body.kind, sort=last + 1)
    db.add(mode)
    db.flush()
    after = {"code": code, "name": mode.name, "kind": body.kind.value}
    _audit(db, request, principal, "mode.creer", "mode", str(mode.id), None, after)
    db.commit()
    return mode_out(db, mode)


@router.patch("/modes/{mode_id}", response_model=ModeOut)
def update_mode(
    mode_id: uuid.UUID, body: ModeUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> ModeOut:
    mode = _mode(db, mode_id)
    before = {"name": mode.name, "is_active": mode.is_active, "sort": mode.sort}
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(mode, key, value.strip() if isinstance(value, str) else value)
    db.flush()
    after = {"name": mode.name, "is_active": mode.is_active, "sort": mode.sort}
    _audit(db, request, principal, "mode.modifier", "mode", str(mode.id), before, after)
    db.commit()
    return mode_out(db, mode)


@router.put("/modes/{mode_id}/entites-coupees", response_model=ModeOut)
def set_mode_off(
    mode_id: uuid.UUID, body: ModeOff, request: Request, principal: CanEdit, db: SessionDep
) -> ModeOut:
    """Entités (et leurs sous-entités) où ce mode n'est pas proposé."""
    mode = _mode(db, mode_id)
    before = mode_out(db, mode).off_entities
    entities = [get_entity(db, c, principal=principal) for c in dict.fromkeys(body.entity_codes)]
    for row in db.scalars(select(PaymentModeOff).where(PaymentModeOff.mode_id == mode.id)):
        db.delete(row)
    db.flush()
    for entity in entities:
        db.add(PaymentModeOff(mode_id=mode.id, entity_id=entity.id))
    db.flush()
    after = sorted(e.code for e in entities)
    _audit(
        db, request, principal, "mode.couper", "mode", str(mode.id), {"off": before}, {"off": after}
    )
    db.commit()
    return mode_out(db, mode)


# ---------- catégories ----------


def _category(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise error(status.HTTP_404_NOT_FOUND, "category_not_found")
    return category


def _category_taken(
    db: Session, direction: Direction, name: str, exclude: uuid.UUID | None
) -> bool:
    query = select(Category.id).where(Category.direction == direction, Category.name == name)
    if exclude is not None:
        query = query.where(Category.id != exclude)
    return db.scalar(query) is not None


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    body: CategoryCreate, request: Request, principal: CanCreate, db: SessionDep
) -> CategoryOut:
    name = body.name.strip()
    if _category_taken(db, body.direction, name, None):
        raise error(status.HTTP_409_CONFLICT, "category_exists", field="name")
    last = db.scalars(
        select(Category.sort)
        .where(Category.direction == body.direction)
        .order_by(Category.sort.desc())
    ).first()
    category = Category(direction=body.direction, name=name, sort=(last or 0) + 1)
    db.add(category)
    db.flush()
    after = {"direction": body.direction.value, "name": name}
    _audit(db, request, principal, "categorie.creer", "categorie", str(category.id), None, after)
    db.commit()
    return CategoryOut.model_validate(category)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: uuid.UUID,
    body: CategoryUpdate,
    request: Request,
    principal: CanEdit,
    db: SessionDep,
) -> CategoryOut:
    category = _category(db, category_id)
    if body.name is not None and _category_taken(
        db, category.direction, body.name.strip(), category.id
    ):
        raise error(status.HTTP_409_CONFLICT, "category_exists", field="name")
    before = {"name": category.name, "is_active": category.is_active, "sort": category.sort}
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(category, key, value.strip() if isinstance(value, str) else value)
    db.flush()
    after = {"name": category.name, "is_active": category.is_active, "sort": category.sort}
    _audit(
        db, request, principal, "categorie.modifier", "categorie", str(category.id), before, after
    )
    db.commit()
    return CategoryOut.model_validate(category)
