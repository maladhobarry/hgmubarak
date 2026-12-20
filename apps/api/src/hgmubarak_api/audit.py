"""Écriture dans le journal d'audit (ADR 0003).

Chaque écriture prend un verrou transactionnel : deux actions simultanées ne peuvent pas
lire la même empreinte précédente, la chaîne reste donc linéaire et vérifiable.
"""

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from hgmubarak_api.models.audit import GENESIS_HASH, AuditLog, compute_row_hash

# Identifiant arbitraire et fixe du verrou consultatif réservé au journal d'audit.
AUDIT_LOCK_ID = 7_314_002


def record_audit(
    session: Session,
    *,
    action: str,
    object_type: str,
    object_id: str | None = None,
    entity_code: str | None = None,
    actor_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_address: str | None = None,
    reason: str | None = None,
) -> AuditLog:
    session.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": AUDIT_LOCK_ID})
    prev_hash = (
        session.scalar(select(AuditLog.row_hash).order_by(AuditLog.id.desc()).limit(1))
        or GENESIS_HASH
    )
    payload = {
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "entity_code": entity_code,
        "actor_id": actor_id,
        "before": before,
        "after": after,
        "ip_address": ip_address,
        "reason": reason,
    }
    row = AuditLog(**payload, prev_hash=prev_hash, row_hash=compute_row_hash(prev_hash, payload))
    session.add(row)
    session.flush()
    return row


def audit_payload(row: AuditLog) -> dict[str, Any]:
    """Reconstitue le contenu haché d'une ligne, pour vérifier la chaîne."""
    return {
        "action": row.action,
        "object_type": row.object_type,
        "object_id": row.object_id,
        "entity_code": row.entity_code,
        "actor_id": row.actor_id,
        "before": row.before,
        "after": row.after,
        "ip_address": str(row.ip_address) if row.ip_address is not None else None,
        "reason": row.reason,
    }
