"""Lot 1 : paramètres, caisses, clients et particuliers (ADR 0011).

Règles d'argent :
- un montant est un entier dans la plus petite unité de la monnaie de référence (XOF : le franc) ;
- un solde n'est jamais enregistré : il se calcule à partir des mouvements ;
- les mouvements et opérations sont en ajout seul (la base refuse UPDATE et DELETE) ; une erreur
  se corrige par une opération d'annulation motivée, qui reste visible.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from hgmubarak_api.db import Base
from hgmubarak_api.models.tenant import tenant_column


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e], create_type=False)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(table: str, *, nullable: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete="RESTRICT"), nullable=nullable
    )


def _created() -> Mapped[datetime]:
    """Heure exacte de l'écriture (clock_timestamp), pas celle du début de la transaction :
    l'ordre des opérations (imputation sur la plus ancienne dette) en dépend."""
    return mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )


# ---------- paramètres (PRM) ----------


class RateSource(StrEnum):
    ONLINE = "online"  # service de taux en ligne
    MANUAL = "manual"  # saisi à la main
    FIXED = "fixed"  # parité fixe (EUR / XOF)


class RateProvider(StrEnum):
    ER_API = "er-api"  # ExchangeRate-API, accès libre
    FRANKFURTER = "frankfurter"
    NONE = "none"  # saisie manuelle seulement


class OrgSettings(Base):
    """Réglages d'une organisation : monnaie, taux du jour, seuils (PRM-01, 04, 07)."""

    __tablename__ = "org_settings"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenant.id", ondelete="RESTRICT"), primary_key=True
    )
    reference_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="XOF")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Africa/Dakar")
    rate_provider: Mapped[RateProvider] = mapped_column(
        _enum(RateProvider, "rate_provider"), nullable=False, default=RateProvider.ER_API
    )
    rate_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=6)
    default_credit_limit: Mapped[int | None] = mapped_column(BigInteger, default=500_000)
    reminder_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=7)
    rate_tolerance_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("2")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Currency(Base):
    """Devise utilisable (PRM-02). La monnaie de référence a is_reference = vrai."""

    __tablename__ = "currency"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_currency_tenant_code"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    code: Mapped[str] = mapped_column(String(3), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    symbol: Mapped[str] = mapped_column(String(8), nullable=False)
    decimals: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_reference: Mapped[bool] = mapped_column(nullable=False, default=False)
    fixed_rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 10))
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = _created()


class ExchangeRate(Base):
    """Taux d'une devise un jour donné : 1 unité = `rate` unités de référence (PRM-03).

    Ajout seul : un nouveau taux s'ajoute, le plus récent du jour fait foi.
    """

    __tablename__ = "exchange_rate"
    __table_args__ = (
        CheckConstraint("rate > 0", name="rate_positive"),
        Index("ix_exchange_rate_lookup", "tenant_id", "currency_code", "rate_date"),
    )

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    rate_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[RateSource] = mapped_column(_enum(RateSource, "rate_source"), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(40))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class ModeKind(StrEnum):
    CASH = "cash"
    MOBILE = "mobile"
    BANK = "bank"
    CHEQUE = "cheque"
    OTHER = "other"


class PaymentMode(Base):
    """Mode de paiement (PRM-05) : espèces, Orange Money, Wave, virement…"""

    __tablename__ = "payment_mode"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_payment_mode_tenant_code"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    kind: Mapped[ModeKind] = mapped_column(_enum(ModeKind, "mode_kind"), nullable=False)
    sort: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = _created()


class PaymentModeOff(Base):
    """Mode désactivé pour une entité précise (et ses sous-entités)."""

    __tablename__ = "payment_mode_off"
    __table_args__ = (UniqueConstraint("mode_id", "entity_id", name="uq_payment_mode_off"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    mode_id: Mapped[uuid.UUID] = _fk("payment_mode")
    entity_id: Mapped[uuid.UUID] = _fk("entity")


class Direction(StrEnum):
    IN = "in"
    OUT = "out"


DIRECTION = _enum(Direction, "direction")


class Category(Base):
    """Catégorie d'entrée ou de sortie (PRM-06)."""

    __tablename__ = "category"
    __table_args__ = (
        UniqueConstraint("tenant_id", "direction", "name", name="uq_category_tenant_name"),
    )

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    direction: Mapped[Direction] = mapped_column(DIRECTION, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    sort: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = _created()


# ---------- caisses (CAI) ----------


class MovementKind(StrEnum):
    ENTRY = "entry"  # entrée
    EXIT = "exit"  # sortie
    TRANSFER_OUT = "transfer_out"  # envoyé vers une autre entité
    TRANSFER_IN = "transfer_in"  # reçu d'une autre entité
    MODE_OUT = "mode_out"  # changement de mode dans la même caisse
    MODE_IN = "mode_in"
    CREDIT = "credit"  # remboursement d'un client
    PERSON = "person"  # opération avec un particulier
    CANCEL = "cancel"  # annulation d'un autre mouvement


INTERNAL_KINDS = frozenset(
    {
        MovementKind.TRANSFER_OUT,
        MovementKind.TRANSFER_IN,
        MovementKind.MODE_OUT,
        MovementKind.MODE_IN,
    }
)


class Movement(Base):
    """Entrée ou sortie d'argent d'une caisse (une caisse par entité, CAI-01 à 03)."""

    __tablename__ = "cash_movement"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_cash_movement_entity_time", "tenant_id", "entity_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    entity_id: Mapped[uuid.UUID] = _fk("entity")
    mode_id: Mapped[uuid.UUID] = _fk("payment_mode")
    direction: Mapped[Direction] = mapped_column(DIRECTION, nullable=False)
    kind: Mapped[MovementKind] = mapped_column(_enum(MovementKind, "movement_kind"), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    category_id: Mapped[uuid.UUID | None] = _fk("category", nullable=True)
    note: Mapped[str | None] = mapped_column(Text)
    party: Mapped[str | None] = mapped_column(String(120))  # tiers libre (nom)
    currency_code: Mapped[str | None] = mapped_column(String(3))  # saisie en devise (CAI-08)
    foreign_amount: Mapped[int | None] = mapped_column(BigInteger)
    rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 10))
    transfer_id: Mapped[uuid.UUID | None] = _fk("cash_transfer", nullable=True)
    client_id: Mapped[uuid.UUID | None] = _fk("client", nullable=True)
    person_id: Mapped[uuid.UUID | None] = _fk("person", nullable=True)
    cancels_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cash_movement.id", ondelete="RESTRICT"), unique=True
    )
    created_by: Mapped[uuid.UUID] = _fk("app_user")
    created_at: Mapped[datetime] = _created()


class TransferStatus(StrEnum):
    SENT = "sent"  # envoyé, en transit
    RECEIVED = "received"  # confirmé par le destinataire
    CANCELLED = "cancelled"  # annulé par l'émetteur avant réception


class Transfer(Base):
    """Mouvement interne (CAI-04, 05) : versement, dotation, transfert, changement de mode."""

    __tablename__ = "cash_transfer"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    from_entity_id: Mapped[uuid.UUID] = _fk("entity")
    to_entity_id: Mapped[uuid.UUID] = _fk("entity")
    from_mode_id: Mapped[uuid.UUID] = _fk("payment_mode")
    to_mode_id: Mapped[uuid.UUID] = _fk("payment_mode")
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[TransferStatus] = mapped_column(
        _enum(TransferStatus, "transfer_status"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text)
    sent_by: Mapped[uuid.UUID] = _fk("app_user")
    sent_at: Mapped[datetime] = _created()
    closed_by: Mapped[uuid.UUID | None] = _fk("app_user", nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)


# ---------- clients et particuliers (CRE, PAR) ----------


class Client(Base):
    """Fiche client (CRE-01). Le téléphone est la recherche principale, unique par organisation."""

    __tablename__ = "client"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_client_tenant_phone"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    entity_id: Mapped[uuid.UUID] = _fk("entity")  # entité de rattachement
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    credit_limit: Mapped[int | None] = mapped_column(BigInteger)  # vide : plafond par défaut
    note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = _created()


class CreditKind(StrEnum):
    GIVE = "give"  # vente à crédit
    RECEIVE = "receive"  # remboursement
    CANCEL = "cancel"


class CreditOp(Base):
    """Opération de crédit client (CRE-02). Ajout seul ; l'imputation se calcule (CRE-05)."""

    __tablename__ = "credit_op"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_credit_op_client", "tenant_id", "client_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    client_id: Mapped[uuid.UUID] = _fk("client")
    entity_id: Mapped[uuid.UUID] = _fk("entity")
    kind: Mapped[CreditKind] = mapped_column(_enum(CreditKind, "credit_kind"), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    movement_id: Mapped[uuid.UUID | None] = _fk("cash_movement", nullable=True)
    cancels_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("credit_op.id", ondelete="RESTRICT"), unique=True
    )
    created_by: Mapped[uuid.UUID] = _fk("app_user")
    created_at: Mapped[datetime] = _created()


class Person(Base):
    """Particulier : proche, partenaire, prêteur (PAR-01)."""

    __tablename__ = "person"

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    entity_id: Mapped[uuid.UUID] = _fk("entity")
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    relation: Mapped[str | None] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = _created()


class PersonKind(StrEnum):
    LEND = "lend"  # je prête : il me doit plus
    BORROW = "borrow"  # j'emprunte : je lui dois plus
    RECEIVE = "receive"  # il me rembourse
    REPAY = "repay"  # je rembourse
    CANCEL = "cancel"


class PersonOp(Base):
    """Opération avec un particulier (PAR-02) ; chacune passe par la caisse."""

    __tablename__ = "person_op"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    person_id: Mapped[uuid.UUID] = _fk("person")
    entity_id: Mapped[uuid.UUID] = _fk("entity")
    kind: Mapped[PersonKind] = mapped_column(_enum(PersonKind, "person_kind"), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    movement_id: Mapped[uuid.UUID | None] = _fk("cash_movement", nullable=True)
    cancels_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("person_op.id", ondelete="RESTRICT"), unique=True
    )
    created_by: Mapped[uuid.UUID] = _fk("app_user")
    created_at: Mapped[datetime] = _created()
