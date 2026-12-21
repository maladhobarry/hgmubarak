"""Rôles et grille des droits (module DRT, ADR 0008).

Lecture : toute personne qui peut lire les utilisateurs. Modification : super administrateur seul.
Chaque changement est inscrit au journal d'audit, avec l'avant et l'après.
"""

import re
import unicodedata
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.deps import AdminDep, Principal, SessionDep, client_ip, require
from hgmubarak_api.models.role import Role, RolePermission
from hgmubarak_api.models.user import User
from hgmubarak_api.permissions import READ_ONLY_ACTIONS, Action, Module, permission_map

router = APIRouter(prefix="/roles", tags=["droits"])

# Ordre d'affichage des rôles fournis, du plus large au plus restreint ; les autres suivent.
SYSTEM_ORDER = ("admin", "responsable_bm", "gerant", "caissier", "auditeur")

CanRead = Annotated[Principal, Depends(require(Module.UTILISATEURS, Action.LIRE))]

ADMIN_LOCKED = "Le super administrateur a tous les droits : sa grille ne se modifie pas."
READ_ONLY = "Ce rôle est en lecture seule : seules les actions Lire et Exporter sont possibles."
NAME_TAKEN = "Un rôle porte déjà ce nom."


class Grant(BaseModel):
    module: Module
    action: Action


class RoleCopy(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    copy_from: str = Field(min_length=1, max_length=40, description="Code du rôle à copier")


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    include_children: bool | None = None
    permissions: list[Grant] | None = None


class Holder(BaseModel):
    id: uuid.UUID
    full_name: str
    entity_code: str | None


class RoleOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    is_system: bool
    is_admin: bool
    read_only: bool
    pin_allowed: bool
    include_children: bool
    permissions: dict[str, list[str]]
    holders: list[Holder]


class Catalogue(BaseModel):
    modules: list[Module]
    actions: list[Action]
    read_only_actions: list[Action]


def _out(db: Session, role: Role) -> RoleOut:
    holders = db.scalars(select(User).where(User.role_id == role.id).order_by(User.full_name))
    return RoleOut(
        id=role.id,
        code=role.code,
        name=role.name,
        is_system=role.is_system,
        is_admin=role.is_admin,
        read_only=role.read_only,
        pin_allowed=role.pin_allowed,
        include_children=role.include_children,
        permissions=permission_map(role.grants),
        holders=[
            Holder(id=u.id, full_name=u.full_name, entity_code=u.entity.code if u.entity else None)
            for u in holders
        ],
    )


def _slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")[:30] or "role"


def _name_free(db: Session, name: str, *, except_id: uuid.UUID | None = None) -> None:
    query = select(Role.id).where(func.lower(Role.name) == name.strip().lower())
    if except_id is not None:
        query = query.where(Role.id != except_id)
    if db.scalar(query) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN)


@router.get("/catalogue", response_model=Catalogue)
def catalogue(_: CanRead) -> Catalogue:
    return Catalogue(
        modules=list(Module), actions=list(Action), read_only_actions=sorted(READ_ONLY_ACTIONS)
    )


@router.get("", response_model=list[RoleOut])
def list_roles(_: CanRead, db: SessionDep) -> list[RoleOut]:
    roles = sorted(
        db.scalars(select(Role)),
        key=lambda r: (
            SYSTEM_ORDER.index(r.code) if r.code in SYSTEM_ORDER else len(SYSTEM_ORDER),
            r.name.lower(),
        ),
    )
    return [_out(db, r) for r in roles]


@router.post("", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def copy_role(body: RoleCopy, request: Request, principal: AdminDep, db: SessionDep) -> RoleOut:
    """« Copier ce rôle » : un nouveau rôle part de la grille d'un rôle existant."""
    source = db.scalar(select(Role).where(Role.code == body.copy_from))
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Rôle introuvable : {body.copy_from}")
    _name_free(db, body.name)
    base = _slug(body.name)
    code, n = base, 2
    while db.scalar(select(Role.id).where(Role.code == code)) is not None:
        code, n = f"{base}_{n}", n + 1
    role = Role(
        code=code,
        name=body.name.strip(),
        is_admin=False,
        read_only=source.read_only,
        pin_allowed=source.pin_allowed,
        include_children=source.include_children,
        permissions=[
            RolePermission(module=m.value, action=a.value)
            for m, a in sorted(source.grants)
            if not source.is_admin
        ],
    )
    db.add(role)
    db.flush()
    record_audit(
        db,
        action="role.creer",
        object_type="role",
        object_id=str(role.id),
        actor_id=principal.user_id,
        after=role.audit_view(),
        ip_address=client_ip(request),
        reason=f"copie de {source.code}",
    )
    db.commit()
    db.refresh(role)
    return _out(db, role)


@router.patch("/{role_id}", response_model=RoleOut)
def update_role(
    role_id: uuid.UUID, body: RoleUpdate, request: Request, principal: AdminDep, db: SessionDep
) -> RoleOut:
    role = db.get(Role, role_id, with_for_update=True)
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rôle introuvable.")
    if role.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, ADMIN_LOCKED)
    before = role.audit_view()
    if body.name is not None:
        _name_free(db, body.name, except_id=role.id)
        role.name = body.name.strip()
    if body.include_children is not None:
        role.include_children = body.include_children
    if body.permissions is not None:
        wanted = {(g.module, g.action) for g in body.permissions}
        if role.read_only and any(a not in READ_ONLY_ACTIONS for _, a in wanted):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, READ_ONLY)
        role.permissions = [
            RolePermission(module=m.value, action=a.value) for m, a in sorted(wanted)
        ]
    db.flush()
    db.refresh(role)
    if role.audit_view() != before:
        record_audit(
            db,
            action="role.modifier",
            object_type="role",
            object_id=str(role.id),
            actor_id=principal.user_id,
            before=before,
            after=role.audit_view(),
            ip_address=client_ip(request),
        )
    db.commit()
    return _out(db, role)
