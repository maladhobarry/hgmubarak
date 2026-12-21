"""Calculs partagés du lot 1 : soldes de caisse, taux du jour, créances (ADR 0011).

Rien ici n'est enregistré : tout se recalcule à partir des mouvements et opérations, qui sont en
ajout seul. Les écritures qui dépendent d'un solde verrouillent d'abord la ligne de l'entité
(SELECT … FOR UPDATE) : deux sorties simultanées ne peuvent pas vider deux fois la même caisse.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.finance import (
    Category,
    Client,
    CreditKind,
    CreditOp,
    Currency,
    Direction,
    ExchangeRate,
    Movement,
    OrgSettings,
    PaymentMode,
    PaymentModeOff,
    PersonKind,
    PersonOp,
    RateProvider,
    RateSource,
)

SOON_DAYS = 3  # une échéance dans 3 jours ou moins est « proche »

# ---------- valeurs par défaut d'une organisation ----------

DEFAULT_CURRENCIES = (
    ("XOF", "Franc CFA", "FCFA", 0, True, None),
    ("EUR", "Euro", "€", 2, False, Decimal("655.957")),
)
DEFAULT_MODES = (
    ("especes", "Espèces", "cash", 1, True),
    ("orange_money", "Orange Money", "mobile", 2, True),
    ("wave", "Wave", "mobile", 3, True),
    ("virement", "Virement bancaire", "bank", 4, True),
    ("cheque", "Chèque", "cheque", 5, False),
)
DEFAULT_CATEGORIES = (
    (Direction.IN, "Vente au comptant", 1),
    (Direction.IN, "Apport", 2),
    (Direction.IN, "Divers", 9),
    (Direction.OUT, "Personnel", 1),
    (Direction.OUT, "Charges", 2),
    (Direction.OUT, "Transport", 3),
    (Direction.OUT, "Achat marchandises", 4),
    (Direction.OUT, "Loyer", 5),
    (Direction.OUT, "Urgence", 6),
    (Direction.OUT, "Divers", 9),
)


def provision_finance(db: Session, tenant_id: uuid.UUID) -> None:
    """Réglages, devises, modes et catégories d'une nouvelle organisation."""
    db.add(
        OrgSettings(
            tenant_id=tenant_id,
            reference_currency="XOF",
            timezone="Africa/Dakar",
            rate_provider=RateProvider.ER_API,
            rate_hour=6,
            default_credit_limit=500_000,
            reminder_days=7,
            rate_tolerance_pct=Decimal("2"),
        )
    )
    for code, name, symbol, decimals, ref, fixed in DEFAULT_CURRENCIES:
        db.add(
            Currency(
                tenant_id=tenant_id,
                code=code,
                name=name,
                symbol=symbol,
                decimals=decimals,
                is_reference=ref,
                fixed_rate=fixed,
            )
        )
    for code, name, kind, sort, active in DEFAULT_MODES:
        db.add(
            PaymentMode(
                tenant_id=tenant_id, code=code, name=name, kind=kind, sort=sort, is_active=active
            )
        )
    for direction, name, sort in DEFAULT_CATEGORIES:
        db.add(Category(tenant_id=tenant_id, direction=direction, name=name, sort=sort))
    db.flush()


# ---------- réglages et dates ----------


def org_settings(db: Session) -> OrgSettings:
    found: OrgSettings | None = db.scalar(select(OrgSettings))
    if found is None:  # pragma: no cover  (toute organisation en a, migration 0007)
        raise LookupError("org_settings")
    return found


def today(settings: OrgSettings, now: datetime | None = None) -> date:
    """La date du jour dans le fuseau de l'organisation (Dakar par défaut)."""
    moment = now or datetime.now(ZoneInfo("UTC"))
    return moment.astimezone(ZoneInfo(settings.timezone)).date()


# ---------- taux ----------


@dataclass(frozen=True, slots=True)
class CurrentRate:
    rate: Decimal | None
    rate_date: date | None
    source: RateSource | None
    provider: str | None
    at: datetime | None
    stale: bool  # pas de taux du jour : le dernier connu est proposé


def current_rate(db: Session, currency: Currency, on: date) -> CurrentRate:
    if currency.is_reference:
        return CurrentRate(Decimal(1), on, RateSource.FIXED, None, None, False)
    if currency.fixed_rate is not None:
        return CurrentRate(currency.fixed_rate, on, RateSource.FIXED, None, None, False)
    row = db.scalar(
        select(ExchangeRate)
        .where(ExchangeRate.currency_code == currency.code, ExchangeRate.rate_date <= on)
        .order_by(ExchangeRate.rate_date.desc(), ExchangeRate.created_at.desc())
        .limit(1)
    )
    if row is None:
        return CurrentRate(None, None, None, None, None, True)
    return CurrentRate(
        row.rate, row.rate_date, row.source, row.provider, row.created_at, row.rate_date < on
    )


def to_reference(foreign_amount: int, decimals: int, rate: Decimal, ref_decimals: int) -> int:
    """Montant en devise (plus petite unité) fois le taux ; arrondi bancaire une seule fois."""
    value = Decimal(foreign_amount).scaleb(-decimals) * rate
    quantum = Decimal(1).scaleb(-ref_decimals)
    return int(value.quantize(quantum, rounding=ROUND_HALF_EVEN).scaleb(ref_decimals))


# ---------- caisses ----------


def lock_entity(db: Session, entity_id: uuid.UUID) -> None:
    """Sérialise les écritures d'une caisse jusqu'à la fin de la transaction."""
    db.execute(select(Entity.id).where(Entity.id == entity_id).with_for_update())


def balances(db: Session, entity_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[uuid.UUID, int]]:
    """{entité: {mode: solde}} calculés à partir des mouvements."""
    if not entity_ids:
        return {}
    signed = case((Movement.direction == Direction.IN, Movement.amount), else_=-Movement.amount)
    rows = db.execute(
        select(Movement.entity_id, Movement.mode_id, func.sum(signed))
        .where(Movement.entity_id.in_(entity_ids))
        .group_by(Movement.entity_id, Movement.mode_id)
    )
    result: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(dict)
    for entity_id, mode_id, total in rows:
        result[entity_id][mode_id] = int(total)
    return result


def mode_balance(db: Session, entity_id: uuid.UUID, mode_id: uuid.UUID) -> int:
    return balances(db, [entity_id]).get(entity_id, {}).get(mode_id, 0)


def mode_enabled(db: Session, mode: PaymentMode, entity: Entity) -> bool:
    """Un mode actif peut être coupé pour une entité et tout ce qui est en dessous."""
    if not mode.is_active:
        return False
    off_codes = db.scalars(
        select(Entity.code)
        .join(PaymentModeOff, PaymentModeOff.entity_id == Entity.id)
        .where(PaymentModeOff.mode_id == mode.id)
    )
    return not any(entity.code == c or entity.code.startswith(c + "-") for c in off_codes)


def cancelled_ids(db: Session, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    return set(db.scalars(select(Movement.cancels_id).where(Movement.cancels_id.in_(ids))))


# ---------- crédits clients (CRE-03 à 07) ----------


@dataclass(slots=True)
class OpenDebt:
    op_id: uuid.UUID
    entity_id: uuid.UUID
    created_on: date
    due_date: date | None
    amount: int
    remaining: int


@dataclass(slots=True)
class Allocation:
    op_id: uuid.UUID
    created_on: date
    applied: int
    remaining_after: int


@dataclass(slots=True)
class CreditState:
    balance: int = 0
    debts: list[OpenDebt] = field(default_factory=list)
    by_entity: dict[uuid.UUID, int] = field(default_factory=dict)
    last_op: CreditOp | None = None

    def open_debts(self) -> list[OpenDebt]:
        return [d for d in self.debts if d.remaining > 0]


def live_ops(ops: list[CreditOp]) -> list[CreditOp]:
    """Opérations qui comptent : ni annulées, ni annulations."""
    cancelled = {o.cancels_id for o in ops if o.cancels_id is not None}
    return [o for o in ops if o.kind is not CreditKind.CANCEL and o.id not in cancelled]


def credit_state(ops: list[CreditOp], tz: str) -> CreditState:
    """Rejoue les opérations : chaque remboursement va sur la dette la plus ancienne (CRE-05)."""
    zone = ZoneInfo(tz)
    state = CreditState()
    ordered = sorted(live_ops(ops), key=lambda o: (o.created_at, o.id))
    for op in ordered:
        state.last_op = op
        if op.kind is CreditKind.GIVE:
            state.debts.append(
                OpenDebt(
                    op.id,
                    op.entity_id,
                    op.created_at.astimezone(zone).date(),
                    op.due_date,
                    op.amount,
                    op.amount,
                )
            )
            state.balance += op.amount
        else:
            allocate(state.debts, op.amount)
            state.balance -= op.amount
    for debt in state.open_debts():
        state.by_entity[debt.entity_id] = state.by_entity.get(debt.entity_id, 0) + debt.remaining
    return state


def allocate(debts: list[OpenDebt], amount: int) -> list[Allocation]:
    """Impute `amount` sur les dettes ouvertes, de la plus ancienne à la plus récente."""
    left = amount
    result: list[Allocation] = []
    for debt in debts:
        if left == 0:
            break
        if debt.remaining == 0:
            continue
        applied = min(debt.remaining, left)
        debt.remaining -= applied
        left -= applied
        result.append(Allocation(debt.op_id, debt.created_on, applied, debt.remaining))
    return result


@dataclass(frozen=True, slots=True)
class CreditStatus:
    code: str  # zero | ok | soon | late | over
    late_days: int
    due_in: int | None
    oldest_days: int | None
    over_limit: bool


def credit_status(state: CreditState, limit: int | None, on: date) -> CreditStatus:
    debts = state.open_debts()
    over = limit is not None and state.balance > limit
    late = [d for d in debts if d.due_date is not None and d.due_date < on]
    upcoming = [d.due_date for d in debts if d.due_date is not None and d.due_date >= on]
    late_days = max(((on - d.due_date).days for d in late if d.due_date), default=0)
    due_in = (min(upcoming) - on).days if upcoming else None
    oldest = max(((on - d.created_on).days for d in debts), default=None)
    if state.balance <= 0:
        code = "zero"
    elif over:
        code = "over"
    elif late:
        code = "late"
    elif due_in is not None and due_in <= SOON_DAYS:
        code = "soon"
    else:
        code = "ok"
    return CreditStatus(code, late_days, due_in, oldest, over)


AGING_BUCKETS = ((0, 30), (31, 60), (61, 90), (91, None))


def aging(state: CreditState, on: date) -> list[int]:
    """Créances ouvertes par ancienneté : 0 à 30, 31 à 60, 61 à 90, plus de 90 jours (CRE-06)."""
    totals = [0, 0, 0, 0]
    for debt in state.open_debts():
        days = (on - debt.created_on).days
        index = 0 if days <= 30 else 1 if days <= 60 else 2 if days <= 90 else 3
        totals[index] += debt.remaining
    return totals


def client_ops(db: Session, client_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[CreditOp]]:
    result: dict[uuid.UUID, list[CreditOp]] = defaultdict(list)
    if client_ids:
        for op in db.scalars(select(CreditOp).where(CreditOp.client_id.in_(client_ids))):
            result[op.client_id].append(op)
    return result


def client_limit(client: Client, settings: OrgSettings) -> int | None:
    return client.credit_limit if client.credit_limit is not None else settings.default_credit_limit


# ---------- particuliers (PAR-03) ----------

PERSON_SIGN = {
    PersonKind.LEND: 1,  # il me doit plus
    PersonKind.RECEIVE: -1,
    PersonKind.BORROW: -1,  # je lui dois plus
    PersonKind.REPAY: 1,
}
PERSON_DIRECTION = {
    PersonKind.LEND: Direction.OUT,
    PersonKind.REPAY: Direction.OUT,
    PersonKind.BORROW: Direction.IN,
    PersonKind.RECEIVE: Direction.IN,
}


def person_live_ops(ops: list[PersonOp]) -> list[PersonOp]:
    cancelled = {o.cancels_id for o in ops if o.cancels_id is not None}
    return [o for o in ops if o.kind is not PersonKind.CANCEL and o.id not in cancelled]


def person_balance(ops: list[PersonOp]) -> int:
    """Positif : il me doit ; négatif : je lui dois."""
    return sum(PERSON_SIGN[o.kind] * o.amount for o in person_live_ops(ops))


def person_due(ops: list[PersonOp]) -> date | None:
    """Échéance de la dernière opération qui en porte une, tant que le solde n'est pas nul."""
    live = sorted(person_live_ops(ops), key=lambda o: o.created_at)
    if person_balance(ops) == 0:
        return None
    dated = [o.due_date for o in live if o.due_date is not None]
    return dated[-1] if dated else None


def person_ops(db: Session, person_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PersonOp]]:
    result: dict[uuid.UUID, list[PersonOp]] = defaultdict(list)
    if person_ids:
        for op in db.scalars(select(PersonOp).where(PersonOp.person_id.in_(person_ids))):
            result[op.person_id].append(op)
    return result


def fmt_amount(amount: int, symbol: str = "FCFA", decimals: int = 0) -> str:
    """1250000 → « 1 250 000 FCFA » (espace fine insécable entre les milliers)."""
    value = Decimal(amount).scaleb(-decimals)
    text = f"{value:,.{decimals}f}".replace(",", "\u202f").replace(".", ",")
    return f"{text} {symbol}"
