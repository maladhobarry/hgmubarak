"""Organisations clientes isolées : tenant_id et sécurité par ligne (ADR 0009).

- Table `tenant` ; les données existantes rejoignent l'organisation « principale ».
- Colonne `tenant_id` sur les entités, comptes, rôles, droits, sessions et appareils.
- Codes d'entité et de rôle uniques PAR organisation (chacune a sa SM01).
- Rôle PostgreSQL `hgm_app`, sans contournement des règles : l'application l'utilise.
- Règles RLS : une ligne n'est visible que dans son organisation (ou en contournement explicite).
- Comptes « plateforme » : hors de toute organisation, sans rôle.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
# Tables isolées par organisation ; « obligatoire » = tenant_id NOT NULL.
TENANT_TABLES = {
    "entity": True,
    "role": True,
    "role_permission": True,
    "app_user": False,  # NULL pour un compte plateforme
    "user_session": False,
    "trusted_device": False,
}
# Instructions SQL écrites en entier (aucune assemblée à partir de variables).
GRANTS = (
    "GRANT hgm_app TO CURRENT_USER",
    "GRANT USAGE ON SCHEMA public TO hgm_app",
    "GRANT SELECT, INSERT, UPDATE ON entity, tenant, app_user TO hgm_app",
    "GRANT SELECT, INSERT, UPDATE ON user_session, trusted_device TO hgm_app",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON role, role_permission TO hgm_app",
    "GRANT SELECT, INSERT ON audit_log, login_event TO hgm_app",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO hgm_app",
)
_RULE = (
    "(current_setting('app.bypass', true) = 'on'"
    " OR tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)"
)
RLS_ON = (
    "ALTER TABLE entity ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE role ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE role_permission ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE app_user ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE user_session ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE trusted_device ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY tenant_isolation ON entity USING " + _RULE + " WITH CHECK " + _RULE,
    "CREATE POLICY tenant_isolation ON role USING " + _RULE + " WITH CHECK " + _RULE,
    "CREATE POLICY tenant_isolation ON role_permission USING " + _RULE + " WITH CHECK " + _RULE,
    "CREATE POLICY tenant_isolation ON app_user USING " + _RULE + " WITH CHECK " + _RULE,
    "CREATE POLICY tenant_isolation ON user_session USING " + _RULE + " WITH CHECK " + _RULE,
    "CREATE POLICY tenant_isolation ON trusted_device USING " + _RULE + " WITH CHECK " + _RULE,
)
RLS_OFF = (
    "DROP POLICY IF EXISTS tenant_isolation ON entity",
    "DROP POLICY IF EXISTS tenant_isolation ON role",
    "DROP POLICY IF EXISTS tenant_isolation ON role_permission",
    "DROP POLICY IF EXISTS tenant_isolation ON app_user",
    "DROP POLICY IF EXISTS tenant_isolation ON user_session",
    "DROP POLICY IF EXISTS tenant_isolation ON trusted_device",
    "ALTER TABLE entity DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE role DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE role_permission DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE app_user DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE user_session DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE trusted_device DISABLE ROW LEVEL SECURITY",
    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM hgm_app",
    "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM hgm_app",
    "REVOKE USAGE ON SCHEMA public FROM hgm_app",
)


def upgrade() -> None:
    op.create_table(
        "tenant",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tenant")),
        sa.UniqueConstraint("code", name=op.f("uq_tenant_code")),
        sa.UniqueConstraint("name", name=op.f("uq_tenant_name")),
    )
    tenant_id = (
        op.get_bind()
        .execute(
            sa.text(
                "INSERT INTO tenant (code, name) VALUES ('principale', 'Organisation principale') "
                "RETURNING id"
            )
        )
        .scalar_one()
    )

    for table, required in TENANT_TABLES.items():
        op.add_column(
            table,
            sa.Column(
                "tenant_id", sa.UUID(), server_default=sa.text(CURRENT_TENANT), nullable=True
            ),
        )
        # Requête construite par SQLAlchemy (aucun SQL assemblé à la main).
        rows = sa.table(table, sa.column("tenant_id", sa.UUID()))
        op.execute(rows.update().values(tenant_id=tenant_id))
        if required:
            op.alter_column(table, "tenant_id", nullable=False)
        op.create_foreign_key(
            op.f(f"fk_{table}_tenant_id_tenant"),
            table,
            "tenant",
            ["tenant_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(op.f(f"ix_{table}_tenant_id"), table, ["tenant_id"], unique=False)

    # Codes uniques par organisation.
    op.drop_constraint("uq_entity_code", "entity", type_="unique")
    op.drop_constraint("uq_entity_path", "entity", type_="unique")
    op.create_unique_constraint("uq_entity_tenant_code", "entity", ["tenant_id", "code"])
    op.create_unique_constraint("uq_entity_tenant_path", "entity", ["tenant_id", "path"])
    op.drop_constraint("uq_role_code", "role", type_="unique")
    op.drop_constraint("uq_role_name", "role", type_="unique")
    op.create_unique_constraint("uq_role_tenant_code", "role", ["tenant_id", "code"])
    op.create_unique_constraint("uq_role_tenant_name", "role", ["tenant_id", "name"])

    # Comptes plateforme.
    op.add_column(
        "app_user", sa.Column("is_platform", sa.Boolean(), server_default="false", nullable=False)
    )
    op.alter_column("app_user", "role_id", nullable=True)
    op.create_check_constraint(
        "platform_or_tenant",
        "app_user",
        "(is_platform AND tenant_id IS NULL AND role_id IS NULL)"
        " OR (NOT is_platform AND tenant_id IS NOT NULL AND role_id IS NOT NULL)",
    )

    op.add_column("audit_log", sa.Column("tenant_id", sa.String(length=36), nullable=True))
    op.create_index(op.f("ix_audit_log_tenant_id"), "audit_log", ["tenant_id"], unique=False)

    # Rôle applicatif : soumis aux règles RLS, sans droit de supprimer l'historique.
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hgm_app') THEN
                CREATE ROLE hgm_app NOLOGIN NOBYPASSRLS;
            END IF;
        END $$;
        """
    )
    for statement in GRANTS:
        op.execute(statement)

    for statement in RLS_ON:
        op.execute(statement)


def downgrade() -> None:
    for statement in RLS_OFF:
        op.execute(statement)

    op.drop_index(op.f("ix_audit_log_tenant_id"), table_name="audit_log")
    op.drop_column("audit_log", "tenant_id")

    # Les comptes plateforme et les organisations multiples n'existent pas avant cette migration :
    # le retour en arrière est refusé s'il y en a, plutôt que de perdre ou mélanger des données.
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM app_user WHERE is_platform)
               OR (SELECT count(*) FROM tenant) > 1 THEN
                RAISE EXCEPTION 'Retour impossible : comptes plateforme ou plusieurs organisations';
            END IF;
        END $$;
        """
    )
    op.drop_constraint(op.f("ck_app_user_platform_or_tenant"), "app_user", type_="check")
    op.alter_column("app_user", "role_id", nullable=False)
    op.drop_column("app_user", "is_platform")

    op.drop_constraint("uq_role_tenant_name", "role", type_="unique")
    op.drop_constraint("uq_role_tenant_code", "role", type_="unique")
    op.create_unique_constraint("uq_role_name", "role", ["name"])
    op.create_unique_constraint("uq_role_code", "role", ["code"])
    op.drop_constraint("uq_entity_tenant_path", "entity", type_="unique")
    op.drop_constraint("uq_entity_tenant_code", "entity", type_="unique")
    op.create_unique_constraint("uq_entity_path", "entity", ["path"])
    op.create_unique_constraint("uq_entity_code", "entity", ["code"])

    for table in TENANT_TABLES:
        op.drop_index(op.f(f"ix_{table}_tenant_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_tenant_id_tenant"), table, type_="foreignkey")
        op.drop_column(table, "tenant_id")
    op.drop_table("tenant")
