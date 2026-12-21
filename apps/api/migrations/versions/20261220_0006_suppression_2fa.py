"""Suppression de compte en deux temps et double authentification (ADR 0010).

- Compte : demande de suppression, suppression (anonymisation), purge des traces.
- Fonction `purge_user_traces` : seule voie pour effacer l'historique de connexion d'un compte
  supprimé, dans l'organisation en cours ; le rôle applicatif n'a aucun droit DELETE direct.
- Double authentification : secret chiffré, codes de secours hachés, session « code attendu ».

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USER_COLUMNS = (
    sa.Column("totp_secret", sa.Text(), nullable=True),
    sa.Column("totp_pending", sa.Text(), nullable=True),
    sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("totp_last_step", sa.BigInteger(), nullable=True),
    sa.Column("totp_recovery", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("deletion_requested_by", sa.UUID(), nullable=True),
    sa.Column("deletion_reason", sa.Text(), nullable=True),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
)

APPEND_ONLY_WITH_PURGE = """
CREATE OR REPLACE FUNCTION login_event_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('hgm.purge', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'login_event : historique en ajout seul (% interdit)', TG_OP;
END;
$$;
"""

APPEND_ONLY = """
CREATE OR REPLACE FUNCTION login_event_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'login_event : historique en ajout seul (% interdit)', TG_OP;
END;
$$;
"""

PURGE_FUNCTION = """
CREATE FUNCTION purge_user_traces(p_user uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    removed integer;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM app_user
        WHERE id = p_user
          AND deleted_at IS NOT NULL
          AND tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
    ) THEN
        RAISE EXCEPTION 'purge refusée : compte non supprimé ou hors de l''organisation';
    END IF;
    PERFORM set_config('hgm.purge', 'on', true);
    DELETE FROM login_event WHERE user_id = p_user;
    GET DIAGNOSTICS removed = ROW_COUNT;
    PERFORM set_config('hgm.purge', 'off', true);
    DELETE FROM user_session WHERE user_id = p_user;
    DELETE FROM trusted_device WHERE user_id = p_user;
    RETURN removed;
END;
$$;
"""


def upgrade() -> None:
    for column in USER_COLUMNS:
        op.add_column("app_user", column.copy())
    op.add_column(
        "user_session",
        sa.Column("mfa_pending", sa.Boolean(), server_default="false", nullable=False),
    )
    op.execute(APPEND_ONLY_WITH_PURGE)
    op.execute(PURGE_FUNCTION)
    op.execute("REVOKE ALL ON FUNCTION purge_user_traces(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION purge_user_traces(uuid) TO hgm_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS purge_user_traces(uuid)")
    op.execute(APPEND_ONLY)
    op.drop_column("user_session", "mfa_pending")
    for column in reversed(USER_COLUMNS):
        op.drop_column("app_user", column.name)
