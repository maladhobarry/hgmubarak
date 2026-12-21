"""Droits : rôles modifiables et grille par module et par action (DRT, ADR 0008).

Remplace la colonne `app_user.role` (liste fixe) par un lien vers la table `role`.
Les grilles par défaut reprennent la maquette validée du lot 0.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULES = (
    "organisation",
    "caisses",
    "credits",
    "fournisseurs",
    "pieces",
    "tableaux",
    "parametres",
    "audit",
    "utilisateurs",
)
LETTERS = {
    "L": "lire",
    "C": "creer",
    "M": "modifier",
    "S": "supprimer",
    "V": "valider",
    "E": "exporter",
}

# code, nom, admin, lecture seule, PIN, sous-entités, grille (lettres L C M S V E par module)
ROLES: list[tuple[str, str, bool, bool, bool, bool, dict[str, str]]] = [
    ("admin", "Super administrateur", True, False, False, True, {}),
    (
        "responsable_bm",
        "Responsable boutique mère",
        False,
        False,
        False,
        True,
        {
            "organisation": "LCM",
            "caisses": "LCMSVE",
            "credits": "LCMSVE",
            "fournisseurs": "LCMSVE",
            "pieces": "LCE",
            "tableaux": "LE",
            "parametres": "L",
            "audit": "L",
            "utilisateurs": "LCM",
        },
    ),
    (
        "gerant",
        "Gérant de branche",
        False,
        False,
        False,
        True,
        {
            "organisation": "L",
            "caisses": "LCMVE",
            "credits": "LCMVE",
            "fournisseurs": "L",
            "pieces": "LCE",
            "tableaux": "LE",
            "parametres": "L",
        },
    ),
    (
        "caissier",
        "Caissier",
        False,
        False,
        True,
        False,
        {"organisation": "L", "caisses": "LC", "credits": "LC", "pieces": "LC", "tableaux": "L"},
    ),
    ("auditeur", "Auditeur", False, True, False, True, dict.fromkeys(MODULES, "LE")),
]


def upgrade() -> None:
    op.create_table(
        "role",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("is_system", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_admin", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("read_only", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("pin_allowed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("include_children", sa.Boolean(), server_default="true", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role")),
        sa.UniqueConstraint("code", name=op.f("uq_role_code")),
        sa.UniqueConstraint("name", name=op.f("uq_role_name")),
    )
    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name=op.f("fk_role_permission_role_id_role"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "module", "action", name=op.f("pk_role_permission")),
    )

    conn = op.get_bind()
    for code, name, is_admin, read_only, pin, children, grid in ROLES:
        role_id = conn.execute(
            sa.text(
                "INSERT INTO role (code, name, is_system, is_admin, read_only, pin_allowed, "
                "include_children) VALUES (:c, :n, true, :a, :r, :p, :k) RETURNING id"
            ),
            {"c": code, "n": name, "a": is_admin, "r": read_only, "p": pin, "k": children},
        ).scalar_one()
        for module, letters in grid.items():
            for letter in letters:
                conn.execute(
                    sa.text(
                        "INSERT INTO role_permission (role_id, module, action) VALUES (:r, :m, :a)"
                    ),
                    {"r": role_id, "m": module, "a": LETTERS[letter]},
                )

    op.add_column("app_user", sa.Column("role_id", sa.UUID(), nullable=True))
    op.execute("UPDATE app_user u SET role_id = r.id FROM role r WHERE r.code = u.role::text")
    op.alter_column("app_user", "role_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_app_user_role_id_role"),
        "app_user",
        "role",
        ["role_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_app_user_role_id"), "app_user", ["role_id"], unique=False)
    op.drop_column("app_user", "role")
    postgresql.ENUM(name="user_role").drop(op.get_bind())


def downgrade() -> None:
    roles = ("admin", "gerant", "caissier", "auditeur")
    postgresql.ENUM(*roles, name="user_role").create(op.get_bind())
    op.add_column(
        "app_user",
        sa.Column(
            "role",
            postgresql.ENUM(*roles, name="user_role", create_type=False),
            nullable=True,
        ),
    )
    # Les rôles ajoutés depuis retombent sur le rôle fixe le plus proche.
    op.execute(
        """
        UPDATE app_user u SET role = (CASE
            WHEN r.is_admin THEN 'admin'
            WHEN r.read_only THEN 'auditeur'
            WHEN r.pin_allowed THEN 'caissier'
            ELSE 'gerant' END)::user_role
        FROM role r WHERE r.id = u.role_id
        """
    )
    op.alter_column("app_user", "role", nullable=False)
    op.drop_index(op.f("ix_app_user_role_id"), table_name="app_user")
    op.drop_constraint(op.f("fk_app_user_role_id_role"), "app_user", type_="foreignkey")
    op.drop_column("app_user", "role_id")
    op.drop_table("role_permission")
    op.drop_table("role")
