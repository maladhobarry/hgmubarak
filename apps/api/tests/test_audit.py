import os
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from hgmubarak_api.models.audit import GENESIS_HASH, compute_row_hash, verify_chain


def build_chain(payloads: list[dict[str, Any]]) -> list[tuple[str, str, dict[str, Any]]]:
    rows, prev = [], GENESIS_HASH
    for payload in payloads:
        row_hash = compute_row_hash(prev, payload)
        rows.append((prev, row_hash, payload))
        prev = row_hash
    return rows


PAYLOADS = [
    {"action": "create", "object_type": "caisse", "after": {"solde": 0}},
    {"action": "update", "object_type": "caisse", "before": {"solde": 0}, "after": {"solde": 500}},
    {"action": "lock", "object_type": "entite", "reason": "fin de journée"},
]


def test_hash_is_deterministic_whatever_key_order() -> None:
    assert compute_row_hash(GENESIS_HASH, {"a": 1, "b": 2}) == compute_row_hash(
        GENESIS_HASH, {"b": 2, "a": 1}
    )


def test_intact_chain_is_valid() -> None:
    assert verify_chain(build_chain(PAYLOADS)) is None


def test_altered_row_is_detected() -> None:
    rows = build_chain(PAYLOADS)
    prev, row_hash, payload = rows[1]
    rows[1] = (prev, row_hash, {**payload, "after": {"solde": 5000}})
    assert verify_chain(rows) == 1


def test_removed_row_is_detected() -> None:
    rows = build_chain(PAYLOADS)
    del rows[1]
    assert verify_chain(rows) == 1


@pytest.mark.db
@pytest.mark.skipif("HGM_DATABASE_URL" not in os.environ, reason="PostgreSQL non disponible")
def test_database_refuses_update_and_delete() -> None:
    engine = create_engine(os.environ["HGM_DATABASE_URL"], connect_args={"connect_timeout": 5})
    insert = text(
        "INSERT INTO audit_log (action, object_type, prev_hash, row_hash) "
        "VALUES ('test', 'test', :prev, :hash) RETURNING id"
    )
    with engine.begin() as conn:
        row_id = conn.execute(
            insert, {"prev": GENESIS_HASH, "hash": os.urandom(32).hex()}
        ).scalar_one()
    for statement in (
        "UPDATE audit_log SET action = 'x' WHERE id = :id",
        "DELETE FROM audit_log WHERE id = :id",
    ):
        with pytest.raises(DBAPIError, match="ajout seul"), engine.begin() as conn:
            conn.execute(text(statement), {"id": row_id})
