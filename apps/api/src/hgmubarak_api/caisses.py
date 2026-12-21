"""Caisses et mouvements (CAI-01 à 08).

- Une caisse par entité ; le mode de paiement est noté sur chaque mouvement ; le solde (total et
  par mode) se calcule, il n'est jamais saisi (CAI-03).
- Une sortie ne peut pas dépasser ce qu'il y a dans ce mode : la caisse ne passe jamais en négatif.
- Entre deux entités : « envoyé » puis « reçu » par le destinataire ; entre-temps l'argent est
  « en transit » des deux côtés et reste compté dans le total (CAI-05, 06).
- Changement de mode dans une même caisse (espèces → Wave) : immédiat.
- Rien ne s'efface : une erreur se corrige par une annulation motivée, visible (AUD-03).

Droits : module « caisses » ; lire, créer (saisir, envoyer, confirmer une réception), supprimer
(= annuler avec un motif), exporter. Chacun n'agit que sur les caisses de son périmètre.
"""

import csv
import io
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.codification import EntityType, lineage_codes
from hgmubarak_api.deps import FORBIDDEN, Principal, SessionDep, client_ip, require
from hgmubarak_api.entites import _get as get_entity
from hgmubarak_api.entites import _scoped
from hgmubarak_api.i18n import error
from hgmubarak_api.ledger import (
    balances,
    cancelled_ids,
    current_rate,
    fmt_amount,
    lock_entity,
    mode_balance,
    mode_enabled,
    org_settings,
    to_reference,
    today,
)
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.finance import (
    INTERNAL_KINDS,
    Category,
    Client,
    Currency,
    Direction,
    ModeKind,
    Movement,
    MovementKind,
    PaymentMode,
    Person,
    Transfer,
    TransferStatus,
)
from hgmubarak_api.models.user import User
from hgmubarak_api.permissions import Action, Module

router = APIRouter(prefix="/caisses", tags=["caisses"])

CanRead = Annotated[Principal, Depends(require(Module.CAISSES, Action.LIRE))]
CanCreate = Annotated[Principal, Depends(require(Module.CAISSES, Action.CREER))]
CanCancel = Annotated[Principal, Depends(require(Module.CAISSES, Action.SUPPRIMER))]
CanExport = Annotated[Principal, Depends(require(Module.CAISSES, Action.EXPORTER))]

MAX_AMOUNT = 10**13
Amount = Annotated[int, Field(gt=0, le=MAX_AMOUNT)]


# ---------- schémas ----------


class ModeRef(BaseModel):
    code: str
    name: str
    kind: ModeKind


class ModeBalance(ModeRef):
    balance: int


class CategoryRef(BaseModel):
    id: uuid.UUID
    direction: Direction
    name: str


class CurrencyChoice(BaseModel):
    code: str
    name: str
    symbol: str
    decimals: int
    rate: Decimal | None
    stale: bool


class Destination(BaseModel):
    code: str
    name: str
    type: EntityType
    relation: Literal["parent", "child", "sibling"]


class BoxReference(BaseModel):
    """Tout ce qu'il faut pour saisir dans une caisse, en un appel."""

    code: str
    name: str
    is_active: bool
    reference_currency: str
    total: int
    modes: list[ModeBalance]
    categories: list[CategoryRef]
    currencies: list[CurrencyChoice]
    destinations: list[Destination]


class MovementCreate(BaseModel):
    direction: Direction
    mode: str = Field(min_length=1, max_length=30)
    amount: Amount | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    foreign_amount: Amount | None = None
    category_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=300)
    party: str | None = Field(default=None, max_length=120)


class MovementOut(BaseModel):
    id: uuid.UUID
    entity_code: str
    entity_name: str
    mode: ModeRef
    direction: Direction
    kind: MovementKind
    amount: int
    category: str | None
    note: str | None
    party: str | None
    currency_code: str | None
    foreign_amount: int | None
    rate: Decimal | None
    transfer_id: uuid.UUID | None
    client_id: uuid.UUID | None
    person_id: uuid.UUID | None
    cancels_id: uuid.UUID | None
    cancelled: bool
    created_by: str
    created_at: datetime


class MovementResult(BaseModel):
    movement: MovementOut
    mode_balance: int
    total: int


class MovementPage(BaseModel):
    items: list[MovementOut]
    count: int
    total_in: int
    total_out: int


class Reason(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class EntityBalance(BaseModel):
    code: str
    name: str
    type: EntityType
    is_active: bool
    by_mode: dict[str, int]
    total: int
    transit_out: int
    transit_in: int


class Totals(BaseModel):
    by_mode: dict[str, int]
    boxes: int
    transit: int
    consolidated: int


class Balances(BaseModel):
    reference_currency: str
    modes: list[ModeRef]
    entities: list[EntityBalance]
    totals: Totals
    pending: int


class TransferCreate(BaseModel):
    to_code: str = Field(min_length=1, max_length=255)
    from_mode: str = Field(min_length=1, max_length=30)
    to_mode: str | None = Field(default=None, max_length=30)
    amount: Amount
    note: str | None = Field(default=None, max_length=300)


class TransferOut(BaseModel):
    id: uuid.UUID
    from_code: str
    from_name: str
    to_code: str
    to_name: str
    from_mode: ModeRef
    to_mode: ModeRef
    amount: int
    status: TransferStatus
    note: str | None
    sent_by: str
    sent_at: datetime
    closed_by: str | None
    closed_at: datetime | None
    cancel_reason: str | None
    can_receive: bool
    can_cancel: bool


# ---------- utilitaires partagés (clients et particuliers s'en servent) ----------


def must[T](value: T | None) -> T:
    """Ligne liée par une clé étrangère : son absence est une incohérence, jamais attendue."""
    if value is None:  # pragma: no cover
        raise LookupError("donnée liée introuvable")
    return value


def box(db: Session, code: str, principal: Principal, *, write: bool = False) -> Entity:
    """Caisse (= entité) du périmètre ; pour écrire, elle doit être active."""
    entity = get_entity(db, code, principal=principal)
    if write and not entity.is_active:
        raise error(status.HTTP_409_CONFLICT, "entity_inactive", code=entity.code)
    return entity


def mode_for(db: Session, code: str, entity: Entity, *, field: str = "mode") -> PaymentMode:
    mode = db.scalar(select(PaymentMode).where(PaymentMode.code == code))
    if mode is None:
        raise error(status.HTTP_404_NOT_FOUND, "mode_not_found", field=field)
    if not mode_enabled(db, mode, entity):
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "mode_off", field=field, mode=mode.name)
    return mode


def ensure_available(
    db: Session, entity: Entity, mode: PaymentMode, amount: int, *, field: str = "amount"
) -> None:
    """Une sortie ne dépasse jamais ce qu'il y a dans ce mode (la caisse est verrouillée)."""
    lock_entity(db, entity.id)
    available = mode_balance(db, entity.id, mode.id)
    if amount > available:
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "not_enough",
            field=field,
            available=fmt_amount(max(available, 0)),
            mode=mode.name,
        )


def add_movement(
    db: Session,
    principal: Principal,
    *,
    entity: Entity,
    mode: PaymentMode,
    direction: Direction,
    kind: MovementKind,
    amount: int,
    **extra: Any,
) -> Movement:
    if direction is Direction.OUT:
        ensure_available(db, entity, mode, amount)
    else:
        lock_entity(db, entity.id)
    movement = Movement(
        entity_id=entity.id,
        mode_id=mode.id,
        direction=direction,
        kind=kind,
        amount=amount,
        created_by=principal.user.id,
        **extra,
    )
    db.add(movement)
    db.flush()
    return movement


def reverse_movement(
    db: Session, principal: Principal, original: Movement, reason: str
) -> Movement:
    """Annulation : mouvement inverse, lié à l'original, qui garde la trace du motif."""
    if db.scalar(select(Movement.id).where(Movement.cancels_id == original.id)) is not None:
        raise error(status.HTTP_409_CONFLICT, "already_cancelled")
    entity = must(db.get(Entity, original.entity_id))
    mode = must(db.get(PaymentMode, original.mode_id))
    direction = Direction.OUT if original.direction is Direction.IN else Direction.IN
    return add_movement(
        db,
        principal,
        entity=entity,
        mode=mode,
        direction=direction,
        kind=MovementKind.CANCEL,
        amount=original.amount,
        cancels_id=original.id,
        note=reason,
        category_id=original.category_id,
        client_id=original.client_id,
        person_id=original.person_id,
    )


def audit(
    db: Session,
    request: Request,
    principal: Principal,
    action: str,
    object_type: str,
    object_id: str,
    entity_code: str | None,
    after: dict[str, Any],
    reason: str | None = None,
) -> None:
    record_audit(
        db,
        action=action,
        object_type=object_type,
        object_id=object_id,
        entity_code=entity_code,
        actor_id=principal.user_id,
        after=after,
        ip_address=client_ip(request),
        reason=reason,
        tenant_id=str(principal.user.tenant_id),
    )


def box_total(db: Session, entity: Entity) -> int:
    return sum(balances(db, [entity.id]).get(entity.id, {}).values())


def movement_views(db: Session, movements: list[Movement]) -> list[MovementOut]:
    if not movements:
        return []
    entities = _by_id(db, Entity, {m.entity_id for m in movements})
    modes = {m.id: m for m in db.scalars(select(PaymentMode))}
    categories = _by_id(db, Category, {m.category_id for m in movements if m.category_id})
    users = _by_id(db, User, {m.created_by for m in movements})
    clients = _by_id(db, Client, {m.client_id for m in movements if m.client_id})
    persons = _by_id(db, Person, {m.person_id for m in movements if m.person_id})
    cancelled = cancelled_ids(db, [m.id for m in movements])
    result = []
    for m in movements:
        entity, mode = entities[m.entity_id], modes[m.mode_id]
        party = m.party
        if m.client_id and m.client_id in clients:
            party = clients[m.client_id].name
        elif m.person_id and m.person_id in persons:
            party = persons[m.person_id].name
        result.append(
            MovementOut(
                id=m.id,
                entity_code=entity.code,
                entity_name=entity.name,
                mode=ModeRef(code=mode.code, name=mode.name, kind=mode.kind),
                direction=m.direction,
                kind=m.kind,
                amount=m.amount,
                category=categories[m.category_id].name if m.category_id else None,
                note=m.note,
                party=party,
                currency_code=m.currency_code,
                foreign_amount=m.foreign_amount,
                rate=m.rate,
                transfer_id=m.transfer_id,
                client_id=m.client_id,
                person_id=m.person_id,
                cancels_id=m.cancels_id,
                cancelled=m.id in cancelled,
                created_by=users[m.created_by].full_name,
                created_at=m.created_at,
            )
        )
    return result


def _by_id(db: Session, model: Any, ids: set[uuid.UUID]) -> dict[uuid.UUID, Any]:
    if not ids:
        return {}
    return {row.id: row for row in db.scalars(select(model).where(model.id.in_(ids)))}


def _scope_entities(
    db: Session, principal: Principal, sous: str | None, with_children: bool = True
) -> list[Entity]:
    query = _scoped(select(Entity).order_by(Entity.path), principal, db)
    if sous:
        root = get_entity(db, sous, principal=principal)
        if with_children:
            query = query.where(Entity.path.op("<@")(root.path))
        else:
            query = query.where(Entity.id == root.id)
    return list(db.scalars(query))


def _parent_code(code: str) -> str | None:
    return code.rsplit("-", 1)[0] if "-" in code else None


def _relation(source: Entity, target: Entity) -> Literal["parent", "child", "sibling"] | None:
    if target.code in lineage_codes(source.code) and target.code != source.code:
        return "parent"
    if target.code.startswith(source.code + "-"):
        return "child"
    if _parent_code(target.code) == _parent_code(source.code) and target.code != source.code:
        return "sibling"
    return None


# ---------- caisse : référence, soldes ----------


@router.get("/soldes", response_model=Balances)
def get_balances(
    principal: CanRead,
    db: SessionDep,
    sous: Annotated[str | None, Query(max_length=255)] = None,
) -> Balances:
    """Solde de chaque caisse du périmètre (ou sous `sous`), par mode, et argent en transit."""
    settings = org_settings(db)
    entities = _scope_entities(db, principal, sous)
    ids = [e.id for e in entities]
    modes = list(db.scalars(select(PaymentMode).order_by(PaymentMode.sort, PaymentMode.name)))
    by_id = {m.id: m for m in modes}
    amounts = balances(db, ids)
    pending = (
        list(
            db.scalars(
                select(Transfer).where(
                    Transfer.status == TransferStatus.SENT,
                    or_(Transfer.from_entity_id.in_(ids), Transfer.to_entity_id.in_(ids)),
                )
            )
        )
        if ids
        else []
    )
    out_by: dict[uuid.UUID, int] = defaultdict(int)
    in_by: dict[uuid.UUID, int] = defaultdict(int)
    for t in pending:
        out_by[t.from_entity_id] += t.amount
        in_by[t.to_entity_id] += t.amount
    rows: list[EntityBalance] = []
    totals: dict[str, int] = defaultdict(int)
    for entity in entities:
        per_mode = {by_id[mid].code: amt for mid, amt in amounts.get(entity.id, {}).items() if amt}
        for code, amt in per_mode.items():
            totals[code] += amt
        rows.append(
            EntityBalance(
                code=entity.code,
                name=entity.name,
                type=entity.type,
                is_active=entity.is_active,
                by_mode=per_mode,
                total=sum(per_mode.values()),
                transit_out=out_by.get(entity.id, 0),
                transit_in=in_by.get(entity.id, 0),
            )
        )
    used = set(totals) | {m.code for m in modes if m.is_active}
    boxes = sum(totals.values())
    transit = sum(t.amount for t in pending)
    return Balances(
        reference_currency=settings.reference_currency,
        modes=[ModeRef(code=m.code, name=m.name, kind=m.kind) for m in modes if m.code in used],
        entities=rows,
        totals=Totals(
            by_mode=dict(totals), boxes=boxes, transit=transit, consolidated=boxes + transit
        ),
        pending=len(pending),
    )


@router.get("/{code}/reference", response_model=BoxReference)
def get_reference(code: str, principal: CanRead, db: SessionDep) -> BoxReference:
    entity = box(db, code, principal)
    settings = org_settings(db)
    on = today(settings)
    amounts = balances(db, [entity.id]).get(entity.id, {})
    modes = [
        ModeBalance(code=m.code, name=m.name, kind=m.kind, balance=amounts.get(m.id, 0))
        for m in db.scalars(select(PaymentMode).order_by(PaymentMode.sort, PaymentMode.name))
        if mode_enabled(db, m, entity)
    ]
    # Les dernières catégories utilisées dans cette caisse sont proposées en premier (ERG-05).
    recent = dict(
        db.execute(
            select(Movement.category_id, func.max(Movement.created_at))
            .where(Movement.entity_id == entity.id, Movement.category_id.is_not(None))
            .group_by(Movement.category_id)
        ).all()
    )
    epoch = datetime.min.replace(tzinfo=ZoneInfo("UTC"))
    categories = sorted(
        db.scalars(select(Category).where(Category.is_active.is_(True))),
        key=lambda c: (-recent.get(c.id, epoch).timestamp(), c.sort, c.name),
    )
    currencies = []
    for cur in db.scalars(
        select(Currency).where(Currency.is_active.is_(True), Currency.is_reference.is_(False))
    ):
        rate = current_rate(db, cur, on)
        currencies.append(
            CurrencyChoice(
                code=cur.code,
                name=cur.name,
                symbol=cur.symbol,
                decimals=cur.decimals,
                rate=rate.rate,
                stale=rate.stale,
            )
        )
    destinations = []
    for other in db.scalars(select(Entity).where(Entity.is_active.is_(True)).order_by(Entity.path)):
        relation = _relation(entity, other)
        if relation is not None:
            destinations.append(
                Destination(code=other.code, name=other.name, type=other.type, relation=relation)
            )
    return BoxReference(
        code=entity.code,
        name=entity.name,
        is_active=entity.is_active,
        reference_currency=settings.reference_currency,
        total=sum(amounts.values()),
        modes=modes,
        categories=[CategoryRef(id=c.id, direction=c.direction, name=c.name) for c in categories],
        currencies=sorted(currencies, key=lambda c: c.code),
        destinations=destinations,
    )


# ---------- entrées et sorties ----------


@router.post("/{code}/mouvements", response_model=MovementResult, status_code=201)
def create_movement(
    code: str, body: MovementCreate, request: Request, principal: CanCreate, db: SessionDep
) -> MovementResult:
    entity = box(db, code, principal, write=True)
    mode = mode_for(db, body.mode, entity)
    settings = org_settings(db)
    extra: dict[str, Any] = {}
    if body.currency_code and body.currency_code.upper() != settings.reference_currency:
        currency = db.scalar(select(Currency).where(Currency.code == body.currency_code.upper()))
        if currency is None or not currency.is_active:
            raise error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "currency_not_found",
                field="currency_code",
                code=body.currency_code,
            )
        if body.foreign_amount is None:
            raise error(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "amount_required", field="foreign_amount"
            )
        rate = current_rate(db, currency, today(settings))
        if rate.rate is None:
            raise error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "rate_missing",
                field="currency_code",
                code=currency.code,
            )
        ref = db.scalar(select(Currency).where(Currency.is_reference.is_(True)))
        amount = to_reference(
            body.foreign_amount, currency.decimals, rate.rate, ref.decimals if ref else 0
        )
        extra = {
            "currency_code": currency.code,
            "foreign_amount": body.foreign_amount,
            "rate": rate.rate,
        }
    elif body.amount is None:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "amount_required", field="amount")
    else:
        amount = body.amount
    if amount <= 0:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "amount_required", field="amount")
    if body.category_id is not None:
        category = db.get(Category, body.category_id)
        if category is None or not category.is_active:
            raise error(status.HTTP_404_NOT_FOUND, "category_not_found", field="category_id")
        if category.direction is not body.direction:
            raise error(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "category_direction", field="category_id"
            )
    kind = MovementKind.ENTRY if body.direction is Direction.IN else MovementKind.EXIT
    movement = add_movement(
        db,
        principal,
        entity=entity,
        mode=mode,
        direction=body.direction,
        kind=kind,
        amount=amount,
        category_id=body.category_id,
        note=(body.note or "").strip() or None,
        party=(body.party or "").strip() or None,
        **extra,
    )
    audit(
        db,
        request,
        principal,
        f"caisse.{kind.value}",
        "mouvement",
        str(movement.id),
        entity.code,
        {
            "mode": mode.code,
            "amount": amount,
            "direction": body.direction.value,
            **_jsonable(extra),
        },
    )
    db.commit()
    return MovementResult(
        movement=movement_views(db, [movement])[0],
        mode_balance=mode_balance(db, entity.id, mode.id),
        total=box_total(db, entity),
    )


def _jsonable(values: dict[str, Any]) -> dict[str, Any]:
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in values.items()}


TYPE_KINDS: dict[str, set[MovementKind]] = {
    "entry": {MovementKind.ENTRY},
    "exit": {MovementKind.EXIT},
    "internal": set(INTERNAL_KINDS),
    "credit": {MovementKind.CREDIT},
    "person": {MovementKind.PERSON},
    "cancel": {MovementKind.CANCEL},
}
MovementType = Literal["entry", "exit", "internal", "credit", "person", "cancel"]


def _movement_query(
    db: Session,
    principal: Principal,
    *,
    sous: str | None,
    inclure_sous: bool,
    du: date | None,
    au: date | None,
    mode: str | None,
    type_: MovementType | None,
    categorie: uuid.UUID | None,
    auteur: uuid.UUID | None,
    q: str | None,
) -> Select[Any]:
    entities = _scope_entities(db, principal, sous, inclure_sous)
    query = select(Movement).where(Movement.entity_id.in_([e.id for e in entities]))
    zone = ZoneInfo(org_settings(db).timezone)
    if du is not None:
        query = query.where(Movement.created_at >= datetime.combine(du, time.min, zone))
    if au is not None:
        end = datetime.combine(au + timedelta(days=1), time.min, zone)
        query = query.where(Movement.created_at < end)
    if mode:
        query = query.join(PaymentMode, PaymentMode.id == Movement.mode_id).where(
            PaymentMode.code == mode
        )
    if type_:
        query = query.where(Movement.kind.in_(TYPE_KINDS[type_]))
    if categorie:
        query = query.where(Movement.category_id == categorie)
    if auteur:
        query = query.where(Movement.created_by == auteur)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = (
            query.outerjoin(Client, Client.id == Movement.client_id)
            .outerjoin(Person, Person.id == Movement.person_id)
            .where(
                or_(
                    Movement.note.ilike(pattern),
                    Movement.party.ilike(pattern),
                    Client.name.ilike(pattern),
                    Client.phone.ilike(pattern),
                    Person.name.ilike(pattern),
                )
            )
        )
    return query


Filters = dict[str, Any]


def _filters(
    sous: Annotated[str | None, Query(max_length=255)] = None,
    inclure_sous: bool = True,
    du: date | None = None,
    au: date | None = None,
    mode: Annotated[str | None, Query(max_length=30)] = None,
    type: MovementType | None = None,
    categorie: uuid.UUID | None = None,
    auteur: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> Filters:
    return {
        "sous": sous,
        "inclure_sous": inclure_sous,
        "du": du,
        "au": au,
        "mode": mode,
        "type_": type,
        "categorie": categorie,
        "auteur": auteur,
        "q": q,
    }


FiltersDep = Annotated[Filters, Depends(_filters)]


@router.get("/mouvements", response_model=MovementPage)
def list_movements(
    principal: CanRead,
    db: SessionDep,
    filters: FiltersDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MovementPage:
    query = _movement_query(db, principal, **filters)
    sub = query.subquery()
    count, total_in, total_out = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(sub.c.amount).filter(sub.c.direction == Direction.IN), 0),
            func.coalesce(func.sum(sub.c.amount).filter(sub.c.direction == Direction.OUT), 0),
        ).select_from(sub)
    ).one()
    rows = list(
        db.scalars(
            query.order_by(Movement.created_at.desc(), Movement.id).limit(limit).offset(offset)
        )
    )
    return MovementPage(
        items=movement_views(db, rows),
        count=count,
        total_in=int(total_in),
        total_out=int(total_out),
    )


CSV_HEADER = (
    "date",
    "entite",
    "code",
    "mode",
    "sens",
    "type",
    "montant",
    "categorie",
    "tiers",
    "motif",
    "auteur",
    "annule",
)


def _safe_cell(value: object) -> str:
    """Protège le tableur contre les formules glissées dans un texte (=, +, -, @)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/mouvements.csv")
def export_movements(
    request: Request, principal: CanExport, db: SessionDep, filters: FiltersDep
) -> Response:
    query = _movement_query(db, principal, **filters)
    rows = movement_views(
        db, list(db.scalars(query.order_by(Movement.created_at.desc()).limit(50_000)))
    )
    zone = ZoneInfo(org_settings(db).timezone)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(CSV_HEADER)
    for m in rows:
        writer.writerow(
            [
                _safe_cell(v)
                for v in (
                    m.created_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                    m.entity_name,
                    m.entity_code,
                    m.mode.name,
                    "entree" if m.direction is Direction.IN else "sortie",
                    m.kind.value,
                    m.amount,
                    m.category,
                    m.party,
                    m.note,
                    m.created_by,
                    "oui" if m.cancelled else "",
                )
            ]
        )
    audit(db, request, principal, "caisse.exporter", "mouvements", "csv", None, {"rows": len(rows)})
    db.commit()
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="mouvements.csv"'},
    )


@router.post("/mouvements/{movement_id}/annuler", response_model=MovementResult)
def cancel_movement(
    movement_id: uuid.UUID, body: Reason, request: Request, principal: CanCancel, db: SessionDep
) -> MovementResult:
    original = db.get(Movement, movement_id)
    entity = db.get(Entity, original.entity_id) if original else None
    if original is None or entity is None or not principal.covers(entity.code):
        raise error(status.HTTP_404_NOT_FOUND, "movement_not_found")
    if original.kind not in (MovementKind.ENTRY, MovementKind.EXIT):
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "movement_not_cancellable")
    reverse = reverse_movement(db, principal, original, body.reason)
    audit(
        db,
        request,
        principal,
        "caisse.annuler",
        "mouvement",
        str(original.id),
        entity.code,
        {"cancel_id": str(reverse.id), "amount": original.amount},
        reason=body.reason,
    )
    db.commit()
    return MovementResult(
        movement=movement_views(db, [reverse])[0],
        mode_balance=mode_balance(db, entity.id, original.mode_id),
        total=box_total(db, entity),
    )


# ---------- mouvements internes ----------


def transfer_views(
    db: Session, principal: Principal, transfers: list[Transfer]
) -> list[TransferOut]:
    if not transfers:
        return []
    ids = {t.from_entity_id for t in transfers} | {t.to_entity_id for t in transfers}
    entities = _by_id(db, Entity, ids)
    modes = {m.id: m for m in db.scalars(select(PaymentMode))}
    users = _by_id(
        db, User, {t.sent_by for t in transfers} | {t.closed_by for t in transfers if t.closed_by}
    )
    can_create = principal.can(Module.CAISSES, Action.CREER)
    can_cancel_any = principal.can(Module.CAISSES, Action.SUPPRIMER)
    result = []
    for t in transfers:
        src, dst = entities[t.from_entity_id], entities[t.to_entity_id]
        fm, tm = modes[t.from_mode_id], modes[t.to_mode_id]
        pending = t.status is TransferStatus.SENT
        result.append(
            TransferOut(
                id=t.id,
                from_code=src.code,
                from_name=src.name,
                to_code=dst.code,
                to_name=dst.name,
                from_mode=ModeRef(code=fm.code, name=fm.name, kind=fm.kind),
                to_mode=ModeRef(code=tm.code, name=tm.name, kind=tm.kind),
                amount=t.amount,
                status=t.status,
                note=t.note,
                sent_by=users[t.sent_by].full_name,
                sent_at=t.sent_at,
                closed_by=users[t.closed_by].full_name if t.closed_by else None,
                closed_at=t.closed_at,
                cancel_reason=t.cancel_reason,
                can_receive=pending and can_create and principal.covers(dst.code),
                can_cancel=pending
                and principal.covers(src.code)
                and (can_cancel_any or t.sent_by == principal.user.id),
            )
        )
    return result


@router.post("/{code}/transferts", response_model=TransferOut, status_code=201)
def create_transfer(
    code: str, body: TransferCreate, request: Request, principal: CanCreate, db: SessionDep
) -> TransferOut:
    source = box(db, code, principal, write=True)
    target = get_entity(db, body.to_code)
    if not target.is_active:
        raise error(status.HTTP_409_CONFLICT, "entity_inactive", field="to_code", code=target.code)
    same = target.id == source.id
    if not same and _relation(source, target) is None:
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "transfer_target_refused", field="to_code"
        )
    from_mode = mode_for(db, body.from_mode, source, field="from_mode")
    to_mode = mode_for(db, body.to_mode or body.from_mode, target, field="to_mode")
    if same and from_mode.id == to_mode.id:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "transfer_same_mode", field="to_mode")
    now = datetime.now(ZoneInfo("UTC"))
    transfer = Transfer(
        from_entity_id=source.id,
        to_entity_id=target.id,
        from_mode_id=from_mode.id,
        to_mode_id=to_mode.id,
        amount=body.amount,
        status=TransferStatus.RECEIVED if same else TransferStatus.SENT,
        note=(body.note or "").strip() or None,
        sent_by=principal.user.id,
        closed_by=principal.user.id if same else None,
        closed_at=now if same else None,
    )
    db.add(transfer)
    db.flush()
    add_movement(
        db,
        principal,
        entity=source,
        mode=from_mode,
        direction=Direction.OUT,
        kind=MovementKind.MODE_OUT if same else MovementKind.TRANSFER_OUT,
        amount=body.amount,
        transfer_id=transfer.id,
        note=transfer.note,
    )
    if same:
        add_movement(
            db,
            principal,
            entity=target,
            mode=to_mode,
            direction=Direction.IN,
            kind=MovementKind.MODE_IN,
            amount=body.amount,
            transfer_id=transfer.id,
            note=transfer.note,
        )
    audit(
        db,
        request,
        principal,
        "caisse.changer_mode" if same else "caisse.envoyer",
        "transfert",
        str(transfer.id),
        source.code,
        {
            "to": target.code,
            "from_mode": from_mode.code,
            "to_mode": to_mode.code,
            "amount": body.amount,
        },
    )
    db.commit()
    return transfer_views(db, principal, [transfer])[0]


@router.get("/transferts", response_model=list[TransferOut])
def list_transfers(
    principal: CanRead,
    db: SessionDep,
    statut: Literal["sent", "received", "cancelled", "all"] = "sent",
    sous: Annotated[str | None, Query(max_length=255)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[TransferOut]:
    ids = [e.id for e in _scope_entities(db, principal, sous)]
    if not ids:
        return []
    query = select(Transfer).where(
        or_(Transfer.from_entity_id.in_(ids), Transfer.to_entity_id.in_(ids)),
        Transfer.from_entity_id != Transfer.to_entity_id,
    )
    if statut != "all":
        query = query.where(Transfer.status == TransferStatus(statut))
    rows = list(db.scalars(query.order_by(Transfer.sent_at.desc()).limit(limit)))
    return transfer_views(db, principal, rows)


def _pending(db: Session, transfer_id: uuid.UUID, principal: Principal) -> Transfer:
    transfer = db.scalar(select(Transfer).where(Transfer.id == transfer_id).with_for_update())
    if transfer is None:
        raise error(status.HTTP_404_NOT_FOUND, "transfer_not_found")
    ends = _by_id(db, Entity, {transfer.from_entity_id, transfer.to_entity_id})
    if not any(principal.covers(e.code) for e in ends.values()):
        raise error(status.HTTP_404_NOT_FOUND, "transfer_not_found")
    if transfer.status is not TransferStatus.SENT:
        raise error(status.HTTP_409_CONFLICT, "transfer_not_pending")
    return transfer


@router.post("/transferts/{transfer_id}/recevoir", response_model=TransferOut)
def receive_transfer(
    transfer_id: uuid.UUID, request: Request, principal: CanCreate, db: SessionDep
) -> TransferOut:
    """Le destinataire confirme : l'argent entre dans sa caisse, il n'est plus en transit."""
    transfer = _pending(db, transfer_id, principal)
    target = must(db.get(Entity, transfer.to_entity_id))
    to_mode = must(db.get(PaymentMode, transfer.to_mode_id))
    if not principal.covers(target.code):
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    if not target.is_active:
        raise error(status.HTTP_409_CONFLICT, "entity_inactive", code=target.code)
    add_movement(
        db,
        principal,
        entity=target,
        mode=to_mode,
        direction=Direction.IN,
        kind=MovementKind.TRANSFER_IN,
        amount=transfer.amount,
        transfer_id=transfer.id,
        note=transfer.note,
    )
    transfer.status = TransferStatus.RECEIVED
    transfer.closed_by = principal.user.id
    transfer.closed_at = datetime.now(ZoneInfo("UTC"))
    audit(
        db,
        request,
        principal,
        "caisse.recevoir",
        "transfert",
        str(transfer.id),
        target.code,
        {"amount": transfer.amount},
    )
    db.commit()
    return transfer_views(db, principal, [transfer])[0]


@router.post("/transferts/{transfer_id}/annuler", response_model=TransferOut)
def cancel_transfer(
    transfer_id: uuid.UUID, body: Reason, request: Request, principal: CanCreate, db: SessionDep
) -> TransferOut:
    """L'émetteur annule un envoi pas encore reçu : l'argent revient dans sa caisse."""
    transfer = _pending(db, transfer_id, principal)
    source = must(db.get(Entity, transfer.from_entity_id))
    allowed = principal.covers(source.code) and (
        transfer.sent_by == principal.user.id or principal.can(Module.CAISSES, Action.SUPPRIMER)
    )
    if not allowed:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    sent = must(
        db.scalar(
            select(Movement).where(
                Movement.transfer_id == transfer.id, Movement.kind == MovementKind.TRANSFER_OUT
            )
        )
    )
    reverse_movement(db, principal, sent, body.reason)
    transfer.status = TransferStatus.CANCELLED
    transfer.closed_by = principal.user.id
    transfer.closed_at = datetime.now(ZoneInfo("UTC"))
    transfer.cancel_reason = body.reason
    audit(
        db,
        request,
        principal,
        "caisse.annuler_envoi",
        "transfert",
        str(transfer.id),
        source.code,
        {"amount": transfer.amount},
        reason=body.reason,
    )
    db.commit()
    return transfer_views(db, principal, [transfer])[0]
