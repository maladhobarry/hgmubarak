"""Entités de l'organisation : société mère, pays, boutiques mères, branches, sous-branches."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from hgmubarak_api.codification import EntityType
from hgmubarak_api.db import Base
from hgmubarak_api.models.tenant import tenant_column


class Ltree(UserDefinedType[str]):
    """Type PostgreSQL ltree : chemin hiérarchique, requêtes « tout ce qui est sous X »."""

    cache_ok = True

    def get_col_spec(self, **_kw: Any) -> str:
        return "LTREE"


ENTITY_TYPE = Enum(
    EntityType,
    name="entity_type",
    values_callable=lambda e: [m.value for m in e],
    create_type=False,
)


class Entity(Base):
    __tablename__ = "entity"
    __table_args__ = (
        Index("ix_entity_path_gist", "path", postgresql_using="gist"),
        UniqueConstraint("tenant_id", "code", name="uq_entity_tenant_code"),
        UniqueConstraint("tenant_id", "path", name="uq_entity_tenant_path"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    code: Mapped[str] = mapped_column(String(255), nullable=False)
    path: Mapped[str] = mapped_column(Ltree(), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entity.id", ondelete="RESTRICT"), index=True
    )
    type: Mapped[EntityType] = mapped_column(ENTITY_TYPE, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(32))
    manager_name: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    @property
    def depth(self) -> int:
        return self.code.count("-")

    def audit_view(self) -> dict[str, Any]:
        """Champs enregistrés dans le journal d'audit (avant / après)."""
        return {
            "code": self.code,
            "type": self.type.value,
            "name": self.name,
            "address": self.address,
            "phone": self.phone,
            "manager_name": self.manager_name,
            "is_active": self.is_active,
        }
