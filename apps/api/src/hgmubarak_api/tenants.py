"""Organisations clientes : création par la plateforme et rôles fournis (ADR 0009).

Le compte plateforme crée une organisation et son premier administrateur ; il ne voit
ensuite aucune de ses données (entités, comptes, opérations).
"""

import re
import unicodedata
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.db import use_bypass, use_tenant
from hgmubarak_api.deps import FORBIDDEN, Principal, SessionDep, client_ip, current_principal
from hgmubarak_api.i18n import error
from hgmubarak_api.ledger import provision_finance
from hgmubarak_api.models.role import Role, RolePermission
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.permissions import Grant, Module, grants
from hgmubarak_api.security import temporary_password

router = APIRouter(prefix="/plateforme", tags=["plateforme"])

ALL = "LCMSVE"

# code, nom, admin, lecture seule, PIN, sous-entités, grille. Même contenu que la migration 0004.
SYSTEM_ROLES: list[tuple[str, str, bool, bool, bool, bool, frozenset[Grant]]] = [
    (UserRole.ADMIN, "Super administrateur", True, False, False, True, frozenset()),
    (
        UserRole.RESPONSABLE,
        "Responsable boutique mère",
        False,
        False,
        False,
        True,
        grants(
            {
                Module.ORGANISATION: "LCM",
                Module.CAISSES: ALL,
                Module.CREDITS: ALL,
                Module.FOURNISSEURS: ALL,
                Module.PIECES: "LCE",
                Module.TABLEAUX: "LE",
                Module.PARAMETRES: "L",
                Module.AUDIT: "L",
                Module.UTILISATEURS: "LCM",
            }
        ),
    ),
    (
        UserRole.GERANT,
        "Gérant de branche",
        False,
        False,
        False,
        True,
        grants(
            {
                Module.ORGANISATION: "L",
                Module.CAISSES: "LCMVE",
                Module.CREDITS: "LCMVE",
                Module.FOURNISSEURS: "L",
                Module.PIECES: "LCE",
                Module.TABLEAUX: "LE",
                Module.PARAMETRES: "L",
            }
        ),
    ),
    (
        UserRole.CAISSIER,
        "Caissier",
        False,
        False,
        True,
        False,
        grants(
            {
                Module.ORGANISATION: "L",
                Module.CAISSES: "LC",
                Module.CREDITS: "LC",
                Module.PIECES: "LC",
                Module.TABLEAUX: "L",
            }
        ),
    ),
    (
        UserRole.AUDITEUR,
        "Auditeur",
        False,
        True,
        False,
        True,
        grants(dict.fromkeys(Module, "LE")),
    ),
]


def provision_tenant(db: Session, tenant: Tenant) -> None:
    """Tout ce qu'une nouvelle organisation reçoit : rôles, réglages, devises, modes, catégories."""
    provision_roles(db, tenant)
    provision_finance(db, tenant.id)


def provision_roles(db: Session, tenant: Tenant) -> None:
    """Crée les rôles fournis d'une nouvelle organisation (modifiables ensuite par elle)."""
    for code, name, is_admin, read_only, pin, children, granted in SYSTEM_ROLES:
        db.add(
            Role(
                tenant_id=tenant.id,
                code=str(code),
                name=name,
                is_system=True,
                is_admin=is_admin,
                read_only=read_only,
                pin_allowed=pin,
                include_children=children,
                permissions=[
                    RolePermission(tenant_id=tenant.id, module=m.value, action=a.value)
                    for m, a in sorted(granted)
                ],
            )
        )
    db.flush()


def slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:40] or "organisation"


# ---------- routes de la plateforme ----------


def _platform(
    principal: Annotated[Principal, Depends(current_principal)], db: SessionDep
) -> Principal:
    if not principal.user.is_platform:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    use_bypass(db)  # la plateforme gère les organisations, pas leur contenu
    return principal


PlatformDep = Annotated[Principal, Depends(_platform)]


class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    admin_full_name: str = Field(min_length=2, max_length=120)
    admin_phone: str = Field(min_length=6, max_length=32)


class TenantOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    is_active: bool
    created_at: datetime
    users: int


class TenantCreated(TenantOut):
    admin_phone: str
    temporary_password: str = Field(description="Affiché une seule fois")


class Motif(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


def _out(db: Session, tenant: Tenant) -> TenantOut:
    count = db.scalar(select(func.count()).select_from(User).where(User.tenant_id == tenant.id))
    return TenantOut(
        id=tenant.id,
        code=tenant.code,
        name=tenant.name,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
        users=count or 0,
    )


@router.get("/organisations", response_model=list[TenantOut])
def list_tenants(_: PlatformDep, db: SessionDep) -> list[TenantOut]:
    return [_out(db, t) for t in db.scalars(select(Tenant).order_by(Tenant.name))]


@router.post("/organisations", response_model=TenantCreated, status_code=status.HTTP_201_CREATED)
def create_tenant(
    body: TenantCreate, request: Request, principal: PlatformDep, db: SessionDep
) -> TenantCreated:
    """Nouvelle organisation : ses rôles fournis et son premier super administrateur."""
    from hgmubarak_api.utilisateurs import UserCreate, create_user  # import circulaire évité

    name = body.name.strip()
    if db.scalar(select(Tenant.id).where(func.lower(Tenant.name) == name.lower())):
        raise error(status.HTTP_409_CONFLICT, "tenant_name_taken", field="name")
    base = slug(name)
    code, n = base, 2
    while db.scalar(select(Tenant.id).where(Tenant.code == code)) is not None:
        code, n = f"{base}-{n}", n + 1
    tenant = Tenant(code=code, name=name)
    db.add(tenant)
    db.flush()
    provision_tenant(db, tenant)
    record_audit(
        db,
        action="organisation_cliente.creer",
        object_type="organisation_cliente",
        object_id=str(tenant.id),
        actor_id=principal.user_id,
        after={"code": code, "name": name},
        ip_address=client_ip(request),
        tenant_id=str(tenant.id),
    )
    password = temporary_password()
    use_tenant(db, tenant.id)
    admin = create_user(
        db,
        UserCreate(phone=body.admin_phone, full_name=body.admin_full_name, role=UserRole.ADMIN),
        password=password,
        must_change=True,
        actor_id=principal.user_id,
        ip_address=client_ip(request),
    )
    use_bypass(db)
    return TenantCreated(
        **_out(db, tenant).model_dump(), admin_phone=admin.phone, temporary_password=password
    )


def _set_active(
    tenant_id: uuid.UUID,
    active: bool,
    motif: Motif,
    request: Request,
    principal: Principal,
    db: Session,
) -> TenantOut:
    tenant = db.get(Tenant, tenant_id, with_for_update=True)
    if tenant is None:
        raise error(status.HTTP_404_NOT_FOUND, "tenant_not_found")
    if tenant.is_active is not active:
        tenant.is_active = active
        record_audit(
            db,
            action="organisation_cliente.reactiver"
            if active
            else "organisation_cliente.desactiver",
            object_type="organisation_cliente",
            object_id=str(tenant.id),
            actor_id=principal.user_id,
            after={"code": tenant.code, "is_active": active},
            ip_address=client_ip(request),
            reason=motif.reason,
            tenant_id=str(tenant.id),
        )
        db.commit()
    return _out(db, tenant)


@router.post("/organisations/{tenant_id}/desactiver", response_model=TenantOut)
def deactivate_tenant(
    tenant_id: uuid.UUID, motif: Motif, request: Request, principal: PlatformDep, db: SessionDep
) -> TenantOut:
    """Plus personne de cette organisation ne peut se connecter ; ses données sont conservées."""
    return _set_active(tenant_id, False, motif, request, principal, db)


@router.post("/organisations/{tenant_id}/reactiver", response_model=TenantOut)
def reactivate_tenant(
    tenant_id: uuid.UUID, motif: Motif, request: Request, principal: PlatformDep, db: SessionDep
) -> TenantOut:
    return _set_active(tenant_id, True, motif, request, principal, db)
