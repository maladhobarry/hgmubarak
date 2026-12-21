"""Rôles et grille des droits (module DRT, ADR 0008)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from hgmubarak_api.db import Base
from hgmubarak_api.models.tenant import tenant_column
from hgmubarak_api.permissions import ALL_GRANTS, Action, Grant, Module


class Role(Base):
    __tablename__ = "role"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_role_tenant_code"),
        UniqueConstraint("tenant_id", "name", name="uq_role_tenant_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Rôle fourni avec l'application : ne se supprime pas, son code ne change pas.
    is_system: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    # Super administrateur : tous les droits, grille non modifiable.
    is_admin: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    # Lecture seule (auditeur) : seules les actions Lire et Exporter peuvent être cochées.
    read_only: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    # Connexion par code PIN sur appareil autorisé (caissiers).
    pin_allowed: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    # Périmètre : l'entité de la personne et ses sous-entités, ou l'entité seule.
    include_children: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    permissions: Mapped[list["RolePermission"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )

    @property
    def grants(self) -> frozenset[Grant]:
        if self.is_admin:
            return ALL_GRANTS
        return frozenset((Module(p.module), Action(p.action)) for p in self.permissions)

    def allows(self, module: Module, action: Action) -> bool:
        return (module, action) in self.grants

    def audit_view(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "include_children": self.include_children,
            "permissions": sorted(f"{m.value}:{a.value}" for m, a in self.grants),
        }


class RolePermission(Base):
    __tablename__ = "role_permission"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    module: Mapped[str] = mapped_column(String(40), primary_key=True)
    action: Mapped[str] = mapped_column(String(20), primary_key=True)
