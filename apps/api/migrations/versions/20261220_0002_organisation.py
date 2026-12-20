"""Organisation : table des entités, codes immuables (COD-01).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from hgmubarak_api.models.entity import Ltree

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENTITY_TYPES = ("societe_mere", "pays", "boutique_mere", "branche", "sous_branche")


def upgrade() -> None:
    entity_type = postgresql.ENUM(*ENTITY_TYPES, name="entity_type")
    entity_type.create(op.get_bind())

    op.create_table(
        "entity",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=255), nullable=False),
        sa.Column("path", Ltree(), nullable=False),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column(
            "type",
            postgresql.ENUM(*ENTITY_TYPES, name="entity_type", create_type=False),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("manager_name", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["entity.id"],
            name=op.f("fk_entity_parent_id_entity"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entity")),
        sa.UniqueConstraint("code", name=op.f("uq_entity_code")),
        sa.UniqueConstraint("path", name=op.f("uq_entity_path")),
    )
    op.create_index(op.f("ix_entity_parent_id"), "entity", ["parent_id"], unique=False)
    op.create_index(
        "ix_entity_path_gist", "entity", ["path"], unique=False, postgresql_using="gist"
    )

    # COD-01 : code, chemin, parent et type ne changent jamais ; une entité ne se supprime pas.
    op.execute(
        """
        CREATE FUNCTION entity_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'entity : suppression interdite, désactiver l''entité';
            END IF;
            IF NEW.code IS DISTINCT FROM OLD.code
               OR NEW.path IS DISTINCT FROM OLD.path
               OR NEW.parent_id IS DISTINCT FROM OLD.parent_id
               OR NEW.type IS DISTINCT FROM OLD.type THEN
                RAISE EXCEPTION 'entity : code, chemin, parent et type sont immuables';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER entity_guard BEFORE UPDATE OR DELETE ON entity "
        "FOR EACH ROW EXECUTE FUNCTION entity_guard()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS entity_guard ON entity")
    op.execute("DROP FUNCTION IF EXISTS entity_guard()")
    op.drop_index("ix_entity_path_gist", table_name="entity", postgresql_using="gist")
    op.drop_index(op.f("ix_entity_parent_id"), table_name="entity")
    op.drop_table("entity")
    postgresql.ENUM(name="entity_type").drop(op.get_bind())
