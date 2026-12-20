"""Connexion : comptes, sessions, appareils autorisés (PIN), historique des connexions (AUT).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = ("admin", "gerant", "caissier", "auditeur")
METHODS = ("mot_de_passe", "pin")


def upgrade() -> None:
    postgresql.ENUM(*ROLES, name="user_role").create(op.get_bind())
    postgresql.ENUM(*METHODS, name="login_method").create(op.get_bind())

    op.create_table(
        "app_user",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column(
            "role", postgresql.ENUM(*ROLES, name="user_role", create_type=False), nullable=False
        ),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("failed_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
            ["entity_id"],
            ["entity.id"],
            name=op.f("fk_app_user_entity_id_entity"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
        sa.UniqueConstraint("phone", name=op.f("uq_app_user_phone")),
    )
    op.create_index(op.f("ix_app_user_entity_id"), "app_user", ["entity_id"], unique=False)
    op.create_table(
        "login_event",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column(
            "method",
            postgresql.ENUM(*METHODS, name="login_method", create_type=False),
            nullable=False,
        ),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_login_event_user_id_app_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_event")),
    )
    op.create_index(
        "ix_login_event_user_id_occurred_at",
        "login_event",
        ["user_id", "occurred_at"],
        unique=False,
    )
    op.create_table(
        "trusted_device",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("secret_hash", sa.String(length=64), nullable=False),
        sa.Column("pin_hash", sa.String(length=255), nullable=True),
        sa.Column("pin_failed_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pin_locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_trusted_device_user_id_app_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trusted_device")),
    )
    op.create_index(op.f("ix_trusted_device_user_id"), "trusted_device", ["user_id"], unique=False)
    op.create_table(
        "user_session",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=True),
        sa.Column(
            "method",
            postgresql.ENUM(*METHODS, name="login_method", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["trusted_device.id"],
            name=op.f("fk_user_session_device_id_trusted_device"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_user_session_user_id_app_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_session")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_user_session_token_hash")),
    )
    op.create_index(op.f("ix_user_session_device_id"), "user_session", ["device_id"], unique=False)
    op.create_index(op.f("ix_user_session_user_id"), "user_session", ["user_id"], unique=False)

    # Historique des connexions : ajout seul, comme le journal d'audit.
    op.execute(
        """
        CREATE FUNCTION login_event_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'login_event : historique en ajout seul (% interdit)', TG_OP;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER login_event_append_only BEFORE UPDATE OR DELETE ON login_event "
        "FOR EACH ROW EXECUTE FUNCTION login_event_append_only()"
    )
    op.execute(
        "CREATE TRIGGER login_event_no_truncate BEFORE TRUNCATE ON login_event "
        "FOR EACH STATEMENT EXECUTE FUNCTION login_event_append_only()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS login_event_no_truncate ON login_event")
    op.execute("DROP TRIGGER IF EXISTS login_event_append_only ON login_event")
    op.execute("DROP FUNCTION IF EXISTS login_event_append_only()")
    op.drop_index(op.f("ix_user_session_user_id"), table_name="user_session")
    op.drop_index(op.f("ix_user_session_device_id"), table_name="user_session")
    op.drop_table("user_session")
    op.drop_index(op.f("ix_trusted_device_user_id"), table_name="trusted_device")
    op.drop_table("trusted_device")
    op.drop_index("ix_login_event_user_id_occurred_at", table_name="login_event")
    op.drop_table("login_event")
    op.drop_index(op.f("ix_app_user_entity_id"), table_name="app_user")
    op.drop_table("app_user")
    postgresql.ENUM(name="login_method").drop(op.get_bind())
    postgresql.ENUM(name="user_role").drop(op.get_bind())
