"""Toutes les tables. Importer ce module enregistre leurs métadonnées pour Alembic."""

from hgmubarak_api.models.audit import AuditLog
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.role import Role, RolePermission
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import LoginEvent, TrustedDevice, User, UserSession

__all__ = [
    "AuditLog",
    "Entity",
    "LoginEvent",
    "Role",
    "RolePermission",
    "Tenant",
    "TrustedDevice",
    "User",
    "UserSession",
]
