"""Clients et crédits (CRE-01 à 07), particuliers (PAR-01 à 03).

- « Donner » : vente à crédit, rien ne sort de la caisse. « Recevoir » : le remboursement entre
  dans la caisse et va d'abord sur la dette la plus ancienne (calculé, jamais saisi).
- Plafond dépassé : alerte à la saisie, l'opération reste possible et la trace est inscrite au
  journal d'audit (« credit.plafond_depasse »), pour que le gérant la voie.
- Particuliers : je prête, j'emprunte, il me rembourse, je rembourse ; chaque opération passe par
  la caisse.
- Rien ne s'efface : une opération se corrige par une annulation motivée.

Droits : module « credits » ; lire, créer (fiches et opérations), modifier (fiches), supprimer
(= annuler une opération avec un motif). Un client appartient à l'organisation : une branche
le retrouve par son numéro exact, même s'il a été créé ailleurs (il achète dans plusieurs
branches, CRE-07) ; les listes, elles, ne montrent que le périmètre de chacun.
"""

import uuid
from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from hgmubarak_api.caisses import (
    Amount,
    Reason,
    add_movement,
    audit,
    box,
    box_total,
    mode_for,
    must,
    reverse_movement,
)
from hgmubarak_api.deps import Principal, SessionDep, require
from hgmubarak_api.entites import _scoped
from hgmubarak_api.i18n import error
from hgmubarak_api.ledger import (
    AGING_BUCKETS,
    PERSON_DIRECTION,
    Allocation,
    CreditState,
    aging,
    allocate,
    client_limit,
    client_ops,
    credit_state,
    credit_status,
    fmt_amount,
    live_ops,
    org_settings,
    person_balance,
    person_due,
    person_live_ops,
    person_ops,
    today,
)
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.finance import (
    Client,
    CreditKind,
    CreditOp,
    Direction,
    Movement,
    MovementKind,
    OrgSettings,
    Person,
    PersonKind,
    PersonOp,
)
from hgmubarak_api.models.user import User
from hgmubarak_api.permissions import Action, Module
from hgmubarak_api.security import RuleError, normalize_phone

router = APIRouter(prefix="/clients", tags=["credits"])
persons = APIRouter(prefix="/particuliers", tags=["credits"])

CanRead = Annotated[Principal, Depends(require(Module.CREDITS, Action.LIRE))]
CanCreate = Annotated[Principal, Depends(require(Module.CREDITS, Action.CREER))]
CanEdit = Annotated[Principal, Depends(require(Module.CREDITS, Action.MODIFIER))]
CanCancel = Annotated[Principal, Depends(require(Module.CREDITS, Action.SUPPRIMER))]

StatusCode = Literal["zero", "ok", "soon", "late", "over"]


# ---------- schémas ----------


class ClientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=6, max_length=32)
    entity_code: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    credit_limit: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=500)


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=6, max_length=32)
    address: str | None = Field(default=None, max_length=500)
    credit_limit: int | None = Field(default=None, ge=0)
    clear_credit_limit: bool = False
    note: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class BranchBalance(BaseModel):
    code: str
    name: str
    amount: int


class ClientStatus(BaseModel):
    code: StatusCode
    late_days: int
    due_in: int | None
    oldest_days: int | None
    over_limit: bool


class ClientOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str
    entity_code: str
    entity_name: str
    address: str | None
    note: str | None
    is_active: bool
    credit_limit: int | None
    limit: int | None
    balance: int
    status: ClientStatus
    branches: list[BranchBalance]
    last_op_at: datetime | None
    last_op_kind: CreditKind | None
    last_op_amount: int | None


class AgingBucket(BaseModel):
    start: int
    end: int | None
    amount: int


class ClientSummary(BaseModel):
    total: int
    with_balance: int
    late_total: int
    late_count: int
    over_count: int
    aging: list[AgingBucket]


class ClientList(BaseModel):
    items: list[ClientOut]
    summary: ClientSummary


class CreditOpOut(BaseModel):
    id: uuid.UUID
    kind: CreditKind
    amount: int
    due_date: date | None
    note: str | None
    entity_code: str
    entity_name: str
    mode: str | None
    created_by: str
    created_at: datetime
    cancelled: bool
    cancels_id: uuid.UUID | None
    balance_after: int | None


class OpenDebtOut(BaseModel):
    op_id: uuid.UUID
    entity_code: str
    created_on: date
    due_date: date | None
    amount: int
    remaining: int


class ClientDetail(ClientOut):
    operations: list[CreditOpOut]
    open_debts: list[OpenDebtOut]


class GiveCreate(BaseModel):
    entity_code: str = Field(min_length=1, max_length=255)
    amount: Amount
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=300)


class ReceiveCreate(BaseModel):
    entity_code: str = Field(min_length=1, max_length=255)
    amount: Amount
    mode: str = Field(min_length=1, max_length=30)
    note: str | None = Field(default=None, max_length=300)
    dry_run: bool = False


class AllocationOut(BaseModel):
    op_id: uuid.UUID
    created_on: date
    applied: int
    remaining_after: int


class CreditResult(BaseModel):
    client: ClientOut
    operation: CreditOpOut | None
    allocations: list[AllocationOut]
    over_limit: bool
    balance_before: int
    box_total: int | None


class PersonCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    entity_code: str | None = Field(default=None, max_length=255)
    relation: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=500)


class PersonUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    relation: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class PersonOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    relation: str | None
    note: str | None
    entity_code: str
    entity_name: str
    is_active: bool
    balance: int  # positif : il me doit ; négatif : je lui dois
    due_date: date | None
    due_in: int | None


class PersonOpOut(BaseModel):
    id: uuid.UUID
    kind: PersonKind
    amount: int
    due_date: date | None
    note: str | None
    entity_code: str
    mode: str | None
    created_by: str
    created_at: datetime
    cancelled: bool
    cancels_id: uuid.UUID | None
    balance_after: int | None


class PersonDetail(PersonOut):
    operations: list[PersonOpOut]


class PersonOpCreate(BaseModel):
    kind: Literal["lend", "borrow", "receive", "repay"]
    entity_code: str = Field(min_length=1, max_length=255)
    amount: Amount
    mode: str = Field(min_length=1, max_length=30)
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=300)


class PersonResult(BaseModel):
    person: PersonOut
    operation: PersonOpOut
    box_total: int


# ---------- utilitaires ----------


def _phone(raw: str) -> str:
    try:
        return normalize_phone(raw)
    except RuleError as exc:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "phone_invalid", field="phone") from exc


def _scope_ids(db: Session, principal: Principal) -> set[uuid.UUID] | None:
    """Entités du périmètre ; None = toute l'organisation."""
    if principal.scope_code is None:
        return None
    return set(db.scalars(_scoped(select(Entity.id), principal, db)))


def _entities(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, Entity]:
    if not ids:
        return {}
    return {e.id: e for e in db.scalars(select(Entity).where(Entity.id.in_(ids)))}


def _users(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return {row[0]: row[1] for row in rows}


def _check_due(due: date | None, settings: OrgSettings) -> None:
    if due is not None and due < today(settings):
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "due_in_past", field="due_date")


def _client_out(
    db: Session,
    client: Client,
    state: CreditState,
    settings: OrgSettings,
    entities: dict[uuid.UUID, Entity],
    scope: set[uuid.UUID] | None,
) -> ClientOut:
    limit = client_limit(client, settings)
    st = credit_status(state, limit, today(settings))
    home = must(entities.get(client.entity_id) or db.get(Entity, client.entity_id))
    branches = [
        BranchBalance(code=entities[eid].code, name=entities[eid].name, amount=amount)
        for eid, amount in sorted(state.by_entity.items(), key=lambda kv: -kv[1])
        if eid in entities and (scope is None or eid in scope)
    ]
    last = state.last_op
    return ClientOut(
        id=client.id,
        name=client.name,
        phone=client.phone,
        entity_code=home.code,
        entity_name=home.name,
        address=client.address,
        note=client.note,
        is_active=client.is_active,
        credit_limit=client.credit_limit,
        limit=limit,
        balance=state.balance,
        status=ClientStatus(
            code=st.code,
            late_days=st.late_days,
            due_in=st.due_in,
            oldest_days=st.oldest_days,
            over_limit=st.over_limit,
        ),
        branches=branches,
        last_op_at=last.created_at if last else None,
        last_op_kind=last.kind if last else None,
        last_op_amount=last.amount if last else None,
    )


def _client(db: Session, client_id: uuid.UUID) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise error(status.HTTP_404_NOT_FOUND, "client_not_found")
    return client


def _visible(
    db: Session, principal: Principal, client: Client, scope: set[uuid.UUID] | None
) -> None:
    """Un client est visible s'il est rattaché au périmètre ou y a des opérations."""
    if scope is None or client.entity_id in scope:
        return
    touched = db.scalar(
        select(CreditOp.id)
        .where(CreditOp.client_id == client.id, CreditOp.entity_id.in_(scope))
        .limit(1)
    )
    if touched is None:
        raise error(status.HTTP_404_NOT_FOUND, "client_not_found")


def _detail(
    db: Session, principal: Principal, client: Client, settings: OrgSettings
) -> ClientDetail:
    ops = client_ops(db, [client.id])[client.id]
    state = credit_state(ops, settings.timezone)
    scope = _scope_ids(db, principal)
    entities = _entities(db, {o.entity_id for o in ops} | {client.entity_id})
    base = _client_out(db, client, state, settings, entities, scope)
    return ClientDetail(
        **base.model_dump(),
        operations=_op_views(db, ops),
        open_debts=[
            OpenDebtOut(
                op_id=d.op_id,
                entity_code=entities[d.entity_id].code,
                created_on=d.created_on,
                due_date=d.due_date,
                amount=d.amount,
                remaining=d.remaining,
            )
            for d in state.open_debts()
        ],
    )


def _op_views(db: Session, ops: list[CreditOp]) -> list[CreditOpOut]:
    live = {o.id for o in live_ops(ops)}
    cancelled = {o.cancels_id for o in ops if o.cancels_id}
    entities = _entities(db, {o.entity_id for o in ops})
    users = _users(db, {o.created_by for o in ops})
    modes = _movement_modes(db, {o.movement_id for o in ops if o.movement_id})
    running = 0
    rows: list[CreditOpOut] = []
    for op in sorted(ops, key=lambda o: (o.created_at, o.id)):
        after: int | None = None
        if op.id in live:
            running += op.amount if op.kind is CreditKind.GIVE else -op.amount
            after = running
        entity = entities[op.entity_id]
        rows.append(
            CreditOpOut(
                id=op.id,
                kind=op.kind,
                amount=op.amount,
                due_date=op.due_date,
                note=op.note,
                entity_code=entity.code,
                entity_name=entity.name,
                mode=modes.get(op.movement_id) if op.movement_id else None,
                created_by=users.get(op.created_by, "—"),
                created_at=op.created_at,
                cancelled=op.id in cancelled,
                cancels_id=op.cancels_id,
                balance_after=after,
            )
        )
    rows.reverse()  # le plus récent en premier
    return rows


def _movement_modes(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    from hgmubarak_api.models.finance import PaymentMode

    rows = db.execute(
        select(Movement.id, PaymentMode.name)
        .join(PaymentMode, PaymentMode.id == Movement.mode_id)
        .where(Movement.id.in_(ids))
    )
    return {row[0]: row[1] for row in rows}


# ---------- clients ----------


@router.get("", response_model=ClientList)
def list_clients(
    principal: CanRead,
    db: SessionDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
    statut: StatusCode | Literal["owing"] | None = None,
    sous: Annotated[str | None, Query(max_length=255)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> ClientList:
    settings = org_settings(db)
    on = today(settings)
    scope = _scope_ids(db, principal)
    area = scope
    if sous:
        root = box(db, sous, principal)
        area = set(db.scalars(select(Entity.id).where(Entity.path.op("<@")(root.path))))
        if scope is not None:
            area &= scope
    query = select(Client).where(Client.is_active.is_(True)).order_by(Client.name)
    if area is not None:
        touched = select(CreditOp.client_id).where(CreditOp.entity_id.in_(area))
        query = query.where(or_(Client.entity_id.in_(area), Client.id.in_(touched)))
    if q and q.strip():
        term = q.strip()
        digits = "".join(c for c in term if c.isdigit())
        conditions: list[ColumnElement[bool]] = [Client.name.ilike(f"%{term}%")]
        if len(digits) >= 2:
            conditions.append(Client.phone.contains(digits))
        query = query.where(or_(*conditions))
    clients = list(db.scalars(query))
    ops = client_ops(db, [c.id for c in clients])
    entity_ids = {c.entity_id for c in clients} | {o.entity_id for lst in ops.values() for o in lst}
    entities = _entities(db, entity_ids)
    items: list[ClientOut] = []
    total = late_total = late_count = over_count = with_balance = 0
    buckets = [0, 0, 0, 0]
    for client in clients:
        state = credit_state(ops.get(client.id, []), settings.timezone)
        out = _client_out(db, client, state, settings, entities, scope)
        if out.balance > 0:
            with_balance += 1
            total += out.balance
            for i, amount in enumerate(aging(state, on)):
                buckets[i] += amount
        if out.status.code == "late" or (out.status.over_limit and out.status.late_days > 0):
            late_count += 1
            late_total += sum(
                d.remaining for d in state.open_debts() if d.due_date and d.due_date < on
            )
        if out.status.over_limit:
            over_count += 1
        if statut == "owing" and out.balance <= 0:
            continue
        if statut not in (None, "owing") and out.status.code != statut:
            continue
        items.append(out)
    order = {"over": 0, "late": 1, "soon": 2, "ok": 3, "zero": 4}
    items.sort(key=lambda c: (order[c.status.code], -c.balance, c.name))
    return ClientList(
        items=items[:limit],
        summary=ClientSummary(
            total=total,
            with_balance=with_balance,
            late_total=late_total,
            late_count=late_count,
            over_count=over_count,
            aging=[
                AgingBucket(start=s, end=e, amount=a)
                for (s, e), a in zip(AGING_BUCKETS, buckets, strict=True)
            ],
        ),
    )


@router.get("/par-telephone", response_model=ClientOut)
def find_by_phone(
    principal: CanRead,
    db: SessionDep,
    telephone: Annotated[str, Query(min_length=6, max_length=32)],
) -> ClientOut:
    """Retrouve un client de l'organisation par son numéro exact (il achète partout)."""
    client = db.scalar(select(Client).where(Client.phone == _phone(telephone)))
    if client is None:
        raise error(status.HTTP_404_NOT_FOUND, "client_not_found", field="phone")
    settings = org_settings(db)
    ops = client_ops(db, [client.id])[client.id]
    entities = _entities(db, {o.entity_id for o in ops} | {client.entity_id})
    return _client_out(
        db,
        client,
        credit_state(ops, settings.timezone),
        settings,
        entities,
        _scope_ids(db, principal),
    )


@router.post("", response_model=ClientDetail, status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientCreate, request: Request, principal: CanCreate, db: SessionDep
) -> ClientDetail:
    phone = _phone(body.phone)
    existing = db.scalar(select(Client).where(Client.phone == phone))
    if existing is not None:
        raise error(
            status.HTTP_409_CONFLICT, "client_phone_taken", field="phone", name=existing.name
        )
    code = body.entity_code or principal.scope_code
    if code is None:
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "entity_not_found", field="entity_code", code="—"
        )
    entity = box(db, code, principal, write=True)
    client = Client(
        entity_id=entity.id,
        name=body.name.strip(),
        phone=phone,
        address=(body.address or "").strip() or None,
        credit_limit=body.credit_limit,
        note=(body.note or "").strip() or None,
    )
    db.add(client)
    db.flush()
    audit(
        db,
        request,
        principal,
        "client.creer",
        "client",
        str(client.id),
        entity.code,
        {"name": client.name, "phone": phone, "credit_limit": body.credit_limit},
    )
    db.commit()
    return _detail(db, principal, client, org_settings(db))


@router.get("/{client_id}", response_model=ClientDetail)
def get_client(client_id: uuid.UUID, principal: CanRead, db: SessionDep) -> ClientDetail:
    client = _client(db, client_id)
    _visible(db, principal, client, _scope_ids(db, principal))
    return _detail(db, principal, client, org_settings(db))


@router.patch("/{client_id}", response_model=ClientDetail)
def update_client(
    client_id: uuid.UUID, body: ClientUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> ClientDetail:
    client = _client(db, client_id)
    _visible(db, principal, client, _scope_ids(db, principal))
    before = {"name": client.name, "phone": client.phone, "credit_limit": client.credit_limit}
    if body.phone is not None:
        phone = _phone(body.phone)
        other = db.scalar(select(Client).where(Client.phone == phone, Client.id != client.id))
        if other is not None:
            raise error(
                status.HTTP_409_CONFLICT, "client_phone_taken", field="phone", name=other.name
            )
        client.phone = phone
    if body.name is not None:
        client.name = body.name.strip()
    if body.address is not None:
        client.address = body.address.strip() or None
    if body.note is not None:
        client.note = body.note.strip() or None
    if body.credit_limit is not None:
        client.credit_limit = body.credit_limit
    if body.clear_credit_limit:
        client.credit_limit = None
    if body.is_active is not None:
        client.is_active = body.is_active
    db.flush()
    after = {"name": client.name, "phone": client.phone, "credit_limit": client.credit_limit}
    record_before = {"before": before}
    audit(
        db,
        request,
        principal,
        "client.modifier",
        "client",
        str(client.id),
        None,
        {**record_before, "after": after},
    )
    db.commit()
    return _detail(db, principal, client, org_settings(db))


def _result(
    db: Session,
    principal: Principal,
    client: Client,
    settings: OrgSettings,
    op: CreditOp | None,
    allocations: list[Allocation],
    balance_before: int,
    over: bool,
    entity: Entity | None,
) -> CreditResult:
    detail = _detail(db, principal, client, settings)
    op_view = next((o for o in detail.operations if op and o.id == op.id), None)
    return CreditResult(
        client=ClientOut(**detail.model_dump(exclude={"operations", "open_debts"})),
        operation=op_view,
        allocations=[AllocationOut(**asdict(a)) for a in allocations],
        over_limit=over,
        balance_before=balance_before,
        box_total=box_total(db, entity) if entity else None,
    )


@router.post("/{client_id}/donner", response_model=CreditResult, status_code=201)
def give(
    client_id: uuid.UUID, body: GiveCreate, request: Request, principal: CanCreate, db: SessionDep
) -> CreditResult:
    """Vente à crédit : alerte si le plafond est dépassé, sans bloquer (le gérant est prévenu)."""
    client = _client(db, client_id)
    entity = box(db, body.entity_code, principal, write=True)
    settings = org_settings(db)
    _check_due(body.due_date, settings)
    if not client.is_active:
        raise error(status.HTTP_409_CONFLICT, "client_not_found")
    state = credit_state(client_ops(db, [client.id])[client.id], settings.timezone)
    limit = client_limit(client, settings)
    after = state.balance + body.amount
    over = limit is not None and after > limit
    op = CreditOp(
        client_id=client.id,
        entity_id=entity.id,
        kind=CreditKind.GIVE,
        amount=body.amount,
        due_date=body.due_date,
        note=(body.note or "").strip() or None,
        created_by=principal.user.id,
    )
    db.add(op)
    db.flush()
    audit(
        db,
        request,
        principal,
        "credit.donner",
        "client",
        str(client.id),
        entity.code,
        {"op": str(op.id), "amount": body.amount, "balance": after},
    )
    if over:
        audit(
            db,
            request,
            principal,
            "credit.plafond_depasse",
            "client",
            str(client.id),
            entity.code,
            {"limit": limit, "balance": after, "by": after - (limit or 0)},
        )
    db.commit()
    return _result(db, principal, client, settings, op, [], state.balance, over, None)


@router.post("/{client_id}/recevoir", response_model=CreditResult)
def receive(
    client_id: uuid.UUID,
    body: ReceiveCreate,
    request: Request,
    principal: CanCreate,
    db: SessionDep,
) -> CreditResult:
    """Remboursement : l'argent entre dans la caisse ; `dry_run` montre l'imputation sans rien
    enregistrer (écran de confirmation)."""
    client = _client(db, client_id)
    entity = box(db, body.entity_code, principal, write=True)
    mode = mode_for(db, body.mode, entity)
    settings = org_settings(db)
    state = credit_state(client_ops(db, [client.id])[client.id], settings.timezone)
    if body.amount > state.balance:
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "receive_too_high",
            field="amount",
            balance=fmt_amount(max(state.balance, 0)),
        )
    allocations = allocate(state.debts, body.amount)
    if body.dry_run:
        return CreditResult(
            client=_client_out(
                db,
                client,
                state,
                settings,
                _entities(db, set(state.by_entity) | {client.entity_id}),
                _scope_ids(db, principal),
            ),
            operation=None,
            allocations=[AllocationOut(**asdict(a)) for a in allocations],
            over_limit=False,
            balance_before=state.balance,
            box_total=None,
        )
    movement = add_movement(
        db,
        principal,
        entity=entity,
        mode=mode,
        direction=Direction.IN,
        kind=MovementKind.CREDIT,
        amount=body.amount,
        client_id=client.id,
        note=(body.note or "").strip() or None,
    )
    op = CreditOp(
        client_id=client.id,
        entity_id=entity.id,
        kind=CreditKind.RECEIVE,
        amount=body.amount,
        note=movement.note,
        movement_id=movement.id,
        created_by=principal.user.id,
    )
    db.add(op)
    db.flush()
    audit(
        db,
        request,
        principal,
        "credit.recevoir",
        "client",
        str(client.id),
        entity.code,
        {"op": str(op.id), "amount": body.amount, "mode": mode.code},
    )
    db.commit()
    return _result(db, principal, client, settings, op, allocations, state.balance, False, entity)


@router.post("/operations/{op_id}/annuler", response_model=ClientDetail)
def cancel_credit_op(
    op_id: uuid.UUID, body: Reason, request: Request, principal: CanCancel, db: SessionDep
) -> ClientDetail:
    op = db.get(CreditOp, op_id)
    entity = db.get(Entity, op.entity_id) if op else None
    if op is None or entity is None or not principal.covers(entity.code):
        raise error(status.HTTP_404_NOT_FOUND, "op_not_found")
    if op.kind is CreditKind.CANCEL:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "op_not_found")
    if db.scalar(select(CreditOp.id).where(CreditOp.cancels_id == op.id)) is not None:
        raise error(status.HTTP_409_CONFLICT, "already_cancelled")
    client = _client(db, op.client_id)
    settings = org_settings(db)
    ops = client_ops(db, [client.id])[client.id]
    state = credit_state(ops, settings.timezone)
    if op.kind is CreditKind.GIVE and state.balance - op.amount < 0:
        raise error(status.HTTP_409_CONFLICT, "cancel_negative")
    if op.movement_id is not None:
        movement = must(db.get(Movement, op.movement_id))
        reverse_movement(db, principal, movement, body.reason)
    db.add(
        CreditOp(
            client_id=client.id,
            entity_id=op.entity_id,
            kind=CreditKind.CANCEL,
            amount=op.amount,
            note=body.reason,
            cancels_id=op.id,
            created_by=principal.user.id,
        )
    )
    db.flush()
    audit(
        db,
        request,
        principal,
        "credit.annuler",
        "client",
        str(client.id),
        entity.code,
        {"op": str(op.id), "kind": op.kind.value, "amount": op.amount},
        reason=body.reason,
    )
    db.commit()
    return _detail(db, principal, client, settings)


# ---------- particuliers ----------


def _person_out(
    person: Person, ops: list[PersonOp], entities: dict[uuid.UUID, Entity], on: date
) -> PersonOut:
    entity = entities[person.entity_id]
    due = person_due(ops)
    return PersonOut(
        id=person.id,
        name=person.name,
        phone=person.phone,
        relation=person.relation,
        note=person.note,
        entity_code=entity.code,
        entity_name=entity.name,
        is_active=person.is_active,
        balance=person_balance(ops),
        due_date=due,
        due_in=(due - on).days if due else None,
    )


def _person(db: Session, principal: Principal, person_id: uuid.UUID) -> Person:
    person = db.get(Person, person_id)
    entity = db.get(Entity, person.entity_id) if person else None
    if person is None or entity is None or not principal.covers(entity.code):
        raise error(status.HTTP_404_NOT_FOUND, "person_not_found")
    return person


def _person_detail(db: Session, person: Person, settings: OrgSettings) -> PersonDetail:
    ops = person_ops(db, [person.id])[person.id]
    entities = _entities(db, {person.entity_id} | {o.entity_id for o in ops})
    live = {o.id for o in person_live_ops(ops)}
    cancelled = {o.cancels_id for o in ops if o.cancels_id}
    users = _users(db, {o.created_by for o in ops})
    modes = _movement_modes(db, {o.movement_id for o in ops if o.movement_id})
    running = 0
    rows: list[PersonOpOut] = []
    from hgmubarak_api.ledger import PERSON_SIGN

    for op in sorted(ops, key=lambda o: (o.created_at, o.id)):
        after: int | None = None
        if op.id in live:
            running += PERSON_SIGN[op.kind] * op.amount
            after = running
        rows.append(
            PersonOpOut(
                id=op.id,
                kind=op.kind,
                amount=op.amount,
                due_date=op.due_date,
                note=op.note,
                entity_code=entities[op.entity_id].code,
                mode=modes.get(op.movement_id) if op.movement_id else None,
                created_by=users.get(op.created_by, "—"),
                created_at=op.created_at,
                cancelled=op.id in cancelled,
                cancels_id=op.cancels_id,
                balance_after=after,
            )
        )
    rows.reverse()
    base = _person_out(person, ops, entities, today(settings))
    return PersonDetail(**base.model_dump(), operations=rows)


@persons.get("", response_model=list[PersonOut])
def list_persons(
    principal: CanRead,
    db: SessionDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> list[PersonOut]:
    settings = org_settings(db)
    query = select(Person).where(Person.is_active.is_(True)).order_by(Person.name)
    scope = _scope_ids(db, principal)
    if scope is not None:
        query = query.where(Person.entity_id.in_(scope))
    if q and q.strip():
        query = query.where(
            or_(Person.name.ilike(f"%{q.strip()}%"), Person.phone.contains(q.strip()))
        )
    people = list(db.scalars(query))
    ops = person_ops(db, [p.id for p in people])
    entities = _entities(db, {p.entity_id for p in people})
    on = today(settings)
    result = [_person_out(p, ops.get(p.id, []), entities, on) for p in people]
    result.sort(key=lambda p: (p.balance == 0, -abs(p.balance), p.name))
    return result


@persons.post("", response_model=PersonDetail, status_code=status.HTTP_201_CREATED)
def create_person(
    body: PersonCreate, request: Request, principal: CanCreate, db: SessionDep
) -> PersonDetail:
    code = body.entity_code or principal.scope_code
    if code is None:
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "entity_not_found", field="entity_code", code="—"
        )
    entity = box(db, code, principal, write=True)
    phone = _phone(body.phone) if body.phone and body.phone.strip() else None
    person = Person(
        entity_id=entity.id,
        name=body.name.strip(),
        phone=phone,
        relation=(body.relation or "").strip() or None,
        note=(body.note or "").strip() or None,
    )
    db.add(person)
    db.flush()
    audit(
        db,
        request,
        principal,
        "particulier.creer",
        "particulier",
        str(person.id),
        entity.code,
        {"name": person.name, "phone": phone},
    )
    db.commit()
    return _person_detail(db, person, org_settings(db))


@persons.get("/{person_id}", response_model=PersonDetail)
def get_person(person_id: uuid.UUID, principal: CanRead, db: SessionDep) -> PersonDetail:
    return _person_detail(db, _person(db, principal, person_id), org_settings(db))


@persons.patch("/{person_id}", response_model=PersonDetail)
def update_person(
    person_id: uuid.UUID, body: PersonUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> PersonDetail:
    person = _person(db, principal, person_id)
    before = {"name": person.name, "phone": person.phone, "relation": person.relation}
    if body.name is not None:
        person.name = body.name.strip()
    if body.phone is not None:
        person.phone = _phone(body.phone) if body.phone.strip() else None
    if body.relation is not None:
        person.relation = body.relation.strip() or None
    if body.note is not None:
        person.note = body.note.strip() or None
    if body.is_active is not None:
        person.is_active = body.is_active
    db.flush()
    after = {"name": person.name, "phone": person.phone, "relation": person.relation}
    audit(
        db,
        request,
        principal,
        "particulier.modifier",
        "particulier",
        str(person.id),
        None,
        {"before": before, "after": after},
    )
    db.commit()
    return _person_detail(db, person, org_settings(db))


@persons.post("/{person_id}/operations", response_model=PersonResult, status_code=201)
def create_person_op(
    person_id: uuid.UUID,
    body: PersonOpCreate,
    request: Request,
    principal: CanCreate,
    db: SessionDep,
) -> PersonResult:
    person = _person(db, principal, person_id)
    entity = box(db, body.entity_code, principal, write=True)
    mode = mode_for(db, body.mode, entity)
    settings = org_settings(db)
    _check_due(body.due_date, settings)
    kind = PersonKind(body.kind)
    balance = person_balance(person_ops(db, [person.id])[person.id])
    if kind is PersonKind.RECEIVE and body.amount > max(balance, 0):
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "person_receive_too_high",
            field="amount",
            balance=fmt_amount(max(balance, 0)),
        )
    if kind is PersonKind.REPAY and body.amount > max(-balance, 0):
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "person_repay_too_high",
            field="amount",
            balance=fmt_amount(max(-balance, 0)),
        )
    movement = add_movement(
        db,
        principal,
        entity=entity,
        mode=mode,
        direction=PERSON_DIRECTION[kind],
        kind=MovementKind.PERSON,
        amount=body.amount,
        person_id=person.id,
        note=(body.note or "").strip() or None,
    )
    op = PersonOp(
        person_id=person.id,
        entity_id=entity.id,
        kind=kind,
        amount=body.amount,
        due_date=body.due_date,
        note=movement.note,
        movement_id=movement.id,
        created_by=principal.user.id,
    )
    db.add(op)
    db.flush()
    audit(
        db,
        request,
        principal,
        f"particulier.{kind.value}",
        "particulier",
        str(person.id),
        entity.code,
        {"op": str(op.id), "amount": body.amount, "mode": mode.code},
    )
    db.commit()
    detail = _person_detail(db, person, settings)
    return PersonResult(
        person=PersonOut(**detail.model_dump(exclude={"operations"})),
        operation=next(o for o in detail.operations if o.id == op.id),
        box_total=box_total(db, entity),
    )


@persons.post("/operations/{op_id}/annuler", response_model=PersonDetail)
def cancel_person_op(
    op_id: uuid.UUID, body: Reason, request: Request, principal: CanCancel, db: SessionDep
) -> PersonDetail:
    op = db.get(PersonOp, op_id)
    entity = db.get(Entity, op.entity_id) if op else None
    if op is None or entity is None or not principal.covers(entity.code):
        raise error(status.HTTP_404_NOT_FOUND, "op_not_found")
    if op.kind is PersonKind.CANCEL:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "op_not_found")
    if db.scalar(select(PersonOp.id).where(PersonOp.cancels_id == op.id)) is not None:
        raise error(status.HTTP_409_CONFLICT, "already_cancelled")
    person = _person(db, principal, op.person_id)
    if op.movement_id is not None:
        movement = must(db.get(Movement, op.movement_id))
        reverse_movement(db, principal, movement, body.reason)
    db.add(
        PersonOp(
            person_id=person.id,
            entity_id=op.entity_id,
            kind=PersonKind.CANCEL,
            amount=op.amount,
            note=body.reason,
            cancels_id=op.id,
            created_by=principal.user.id,
        )
    )
    db.flush()
    audit(
        db,
        request,
        principal,
        "particulier.annuler",
        "particulier",
        str(person.id),
        entity.code,
        {"op": str(op.id), "kind": op.kind.value, "amount": op.amount},
        reason=body.reason,
    )
    db.commit()
    return _person_detail(db, person, org_settings(db))
