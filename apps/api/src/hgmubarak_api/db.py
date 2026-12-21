"""Accès à PostgreSQL avec SQLAlchemy 2, et isolation des organisations (ADR 0009).

Chaque organisation cliente est isolée par la sécurité par ligne de PostgreSQL (RLS) :
- l'application travaille sous le rôle `hgm_app`, soumis aux règles RLS ;
- chaque transaction reçoit l'organisation en cours (`app.tenant_id`) ;
- sans organisation, aucune ligne n'est visible : un oubli dans le code ne fuit rien.
Le mode « contournement » (`app.bypass`) est réservé à la connexion (trouver un compte par son
numéro, une session par son jeton) et aux opérations de la plateforme.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, Session, SessionTransaction, sessionmaker

from hgmubarak_api.config import get_settings

# Noms de contraintes stables : les migrations Alembic restent identiques d'une machine à l'autre.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

APP_ROLE = "hgm_app"
_TENANT = "hgm_tenant_id"
_BYPASS = "hgm_bypass"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _apply(session: Session, connection: Connection) -> None:
    tenant = session.info.get(_TENANT)
    connection.execute(
        text("SELECT set_config('app.tenant_id', :t, true), set_config('app.bypass', :b, true)"),
        {"t": str(tenant) if tenant else "", "b": "on" if session.info.get(_BYPASS) else "off"},
    )


@event.listens_for(Session, "after_begin")
def _on_begin(session: Session, _tx: SessionTransaction, connection: Connection) -> None:
    """À chaque transaction : l'organisation en cours (ou le contournement) est transmise."""
    _apply(session, connection)


def _refresh(session: Session) -> None:
    if session.in_transaction():
        _apply(session, session.connection())


def use_tenant(session: Session, tenant_id: uuid.UUID | None) -> None:
    """Travaille dans une organisation : seules ses lignes sont visibles et modifiables."""
    session.info[_TENANT] = tenant_id
    session.info[_BYPASS] = False
    _refresh(session)


def use_bypass(session: Session) -> None:
    """Contournement de l'isolation : réservé à la connexion et à la plateforme."""
    session.info[_BYPASS] = True
    _refresh(session)


def current_tenant(session: Session) -> uuid.UUID | None:
    value: uuid.UUID | None = session.info.get(_TENANT)
    return value


@contextmanager
def bypass(session: Session) -> Iterator[None]:
    """Contournement le temps d'une vérification (numéro pris dans une autre organisation…)."""
    previous = session.info.get(_BYPASS, False)
    use_bypass(session)
    try:
        yield
    finally:
        session.info[_BYPASS] = previous
        _refresh(session)


def configure_engine(engine: Engine) -> Engine:
    """Chaque connexion prend le rôle applicatif, soumis aux règles d'isolation."""

    @event.listens_for(engine, "connect")
    def _set_role(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("SET ROLE hgm_app")  # = APP_ROLE, écrit en entier
        cursor.close()
        dbapi_connection.commit()

    return engine


@lru_cache
def get_engine() -> Engine:
    return configure_engine(create_engine(str(get_settings().database_url), pool_pre_ping=True))


def get_session() -> Iterator[Session]:
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    with factory() as session:
        yield session
