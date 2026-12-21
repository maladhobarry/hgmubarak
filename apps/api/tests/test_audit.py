from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from hgmubarak_api.audit import audit_payload, record_audit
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
def test_database_refuses_update_delete_truncate(db_session: Session) -> None:
    row = record_audit(db_session, action="test", object_type="test", reason="essai")
    for statement in (
        "UPDATE audit_log SET action = 'x' WHERE id = :id",
        "DELETE FROM audit_log WHERE id = :id",
        "TRUNCATE audit_log",
    ):
        # Rôle applicatif : aucun droit de modifier ou d'effacer le journal.
        with pytest.raises(DBAPIError, match="permission denied"), db_session.begin_nested():
            db_session.execute(text(statement), {"id": row.id})
        # Même le propriétaire des tables est arrêté par le déclencheur.
        db_session.execute(text("SET LOCAL ROLE NONE"))
        with pytest.raises(DBAPIError, match="ajout seul"), db_session.begin_nested():
            db_session.execute(text(statement), {"id": row.id})
        db_session.execute(text("SET LOCAL ROLE hgm_app"))


@pytest.mark.db
def test_record_audit_links_to_previous_row(db_session: Session) -> None:
    first = record_audit(db_session, action="a", object_type="test")
    second = record_audit(db_session, action="b", object_type="test", ip_address="10.0.0.1")
    assert second.prev_hash == first.row_hash
    chain = [(r.prev_hash, r.row_hash, audit_payload(r)) for r in (first, second)]
    assert verify_chain(chain, start_hash=first.prev_hash) is None
