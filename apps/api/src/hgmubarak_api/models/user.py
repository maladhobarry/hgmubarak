"""Comptes, sessions, appareils autorisés et historique des connexions (module AUT)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from hgmubarak_api.db import Base
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.role import Role
from hgmubarak_api.models.tenant import Tenant, tenant_column


class UserRole(StrEnum):
    """Codes des rôles fournis avec l'application (table `role`, ADR 0008)."""

    ADMIN = "admin"
    RESPONSABLE = "responsable_bm"
    GERANT = "gerant"
    CAISSIER = "caissier"
    AUDITEUR = "auditeur"


class LoginMethod(StrEnum):
    PASSWORD = "mot_de_passe"  # noqa: S105  (nom de méthode, pas un secret)
    PIN = "pin"


LOGIN_METHOD = Enum(
    LoginMethod,
    name="login_method",
    values_callable=lambda e: [m.value for m in e],
    create_type=False,
)


def _now_column() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class User(Base):
    __tablename__ = "app_user"
    __table_args__ = (
        # Compte plateforme : hors de toute organisation, sans rôle. Sinon, les deux sont requis.
        CheckConstraint(
            "(is_platform AND tenant_id IS NULL AND role_id IS NULL)"
            " OR (NOT is_platform AND tenant_id IS NOT NULL AND role_id IS NOT NULL)",
            name="platform_or_tenant",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID | None] = tenant_column(nullable=True)
    is_platform: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    phone: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id", ondelete="RESTRICT"), index=True
    )
    # Périmètre : l'entité et tout ce qui est en dessous ; vide = toute l'organisation.
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entity.id", ondelete="RESTRICT"), index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default="true"
    )
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Double authentification (TOTP, ADR 0010) : secret chiffré, codes de secours hachés.
    totp_secret: Mapped[str | None] = mapped_column(Text)
    totp_pending: Mapped[str | None] = mapped_column(Text)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    totp_recovery: Mapped[list[str] | None] = mapped_column(JSONB)
    # Suppression en deux temps (ADR 0010) : demande, validation (anonymisation), purge.
    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deletion_requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    deletion_reason: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    entity: Mapped[Entity | None] = relationship(lazy="selectin")
    role: Mapped[Role | None] = relationship(lazy="selectin")
    tenant: Mapped[Tenant | None] = relationship(lazy="selectin")

    @property
    def mfa_required(self) -> bool:
        """Double authentification obligatoire : administrateurs, auditeurs, plateforme."""
        role = self.role
        return self.is_platform or (role is not None and (role.is_admin or role.read_only))

    @property
    def first_name(self) -> str:
        return self.full_name.split()[0] if self.full_name.strip() else self.full_name

    def audit_view(self) -> dict[str, Any]:
        """Champs enregistrés dans le journal d'audit ; jamais l'empreinte du mot de passe."""
        return {
            "phone": self.phone,
            "full_name": self.full_name,
            "role": self.role.code if self.role else None,
            "entity_code": self.entity.code if self.entity else None,
            "is_active": self.is_active,
            "locked": self.locked_at is not None,
            "must_change_password": self.must_change_password,
        }


class TrustedDevice(Base):
    """Appareil autorisé à la connexion par code PIN (caissiers). Retirable à distance."""

    __tablename__ = "trusted_device"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID | None] = tenant_column(nullable=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    pin_failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    pin_locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now_column()
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="selectin")


class UserSession(Base):
    __tablename__ = "user_session"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID | None] = tenant_column(nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="RESTRICT"), index=True
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trusted_device.id", ondelete="RESTRICT"), index=True
    )
    method: Mapped[LoginMethod] = mapped_column(LOGIN_METHOD, nullable=False)
    # Mot de passe juste, mais le code de double authentification reste à donner.
    mfa_pending: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = _now_column()
    last_seen_at: Mapped[datetime] = _now_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(255))

    user: Mapped[User] = relationship(lazy="selectin")


class LoginEvent(Base):
    """Historique des tentatives de connexion, réussies ou non (AUT : traçabilité)."""

    __tablename__ = "login_event"
    __table_args__ = (Index("ix_login_event_user_id_occurred_at", "user_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = _now_column()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="RESTRICT")
    )
    phone: Mapped[str | None] = mapped_column(String(32))
    method: Mapped[LoginMethod] = mapped_column(LOGIN_METHOD, nullable=False)
    success: Mapped[bool] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(String(40))
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(255))
