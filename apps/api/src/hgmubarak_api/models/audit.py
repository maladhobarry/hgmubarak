"""Journal d'audit : ajout seul, chaque ligne scellée par l'empreinte de la précédente.

La base refuse toute modification ou suppression (déclencheur de la migration initiale) ;
la chaîne d'empreintes permet de prouver qu'aucune ligne n'a été altérée ou retirée.
"""

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hgmubarak_api.db import Base

GENESIS_HASH = "0" * 64


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor_id: Mapped[str | None] = mapped_column(String(64))
    # Organisation concernée (ADR 0009) ; vide pour une action de la plateforme.
    tenant_id: Mapped[str | None] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_code: Mapped[str | None] = mapped_column(String(255))
    object_type: Mapped[str] = mapped_column(String(64), nullable=False)
    object_id: Mapped[str | None] = mapped_column(String(64))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    reason: Mapped[str | None] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


def compute_row_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    """Empreinte SHA-256 de la ligne, liée à l'empreinte précédente.

    Le contenu est sérialisé de façon canonique (clés triées, sans espaces) pour que
    le même enregistrement donne toujours la même empreinte, sur toute machine.
    """
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{prev_hash}|{canonical}".encode()).hexdigest()


def verify_chain(
    rows: list[tuple[str, str, dict[str, Any]]], *, start_hash: str = GENESIS_HASH
) -> int | None:
    """Vérifie une suite de (prev_hash, row_hash, payload) dans l'ordre d'insertion.

    `start_hash` est l'empreinte qui précède la première ligne (GENESIS pour tout le journal).
    Renvoie l'index de la première ligne invalide, ou None si toute la chaîne est intacte.
    """
    expected_prev = start_hash
    for index, (prev_hash, row_hash, payload) in enumerate(rows):
        if prev_hash != expected_prev or compute_row_hash(prev_hash, payload) != row_hash:
            return index
        expected_prev = row_hash
    return None
