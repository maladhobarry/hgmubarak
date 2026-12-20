"""Toutes les tables. Importer ce module enregistre leurs métadonnées pour Alembic."""

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.entity import Entity

__all__ = ["AuditLog", "Entity"]
