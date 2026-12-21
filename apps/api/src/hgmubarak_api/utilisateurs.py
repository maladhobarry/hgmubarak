"""Gestion des comptes (module « utilisateurs » de la grille DRT, ADR 0008).

Garde-fous contre l'élévation de droits :
- chacun ne gère que les comptes de son périmètre ;
- on ne peut attribuer qu'un rôle dont on possède soi-même tous les droits ;
- seul un super administrateur peut créer ou modifier un super administrateur ;
- personne ne peut changer son propre rôle, son rattachement, ni désactiver son compte.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.db import bypass
from hgmubarak_api.deps import Principal, SessionDep, client_ip, require, utcnow
from hgmubarak_api.entites import Motif
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.role import Role
from hgmubarak_api.models.user import TrustedDevice, User, UserSession
from hgmubarak_api.permissions import Action, Module
from hgmubarak_api.security import RuleError, hash_secret, normalize_phone, temporary_password

router = APIRouter(prefix="/utilisateurs", tags=["utilisateurs"])

CanRead = Annotated[Principal, Depends(require(Module.UTILISATEURS, Action.LIRE))]
CanCreate = Annotated[Principal, Depends(require(Module.UTILISATEURS, Action.CREER))]
CanEdit = Annotated[Principal, Depends(require(Module.UTILISATEURS, Action.MODIFIER))]
CanDisable = Annotated[Principal, Depends(require(Module.UTILISATEURS, Action.SUPPRIMER))]

NOT_FOUND = "Utilisateur introuvable."
FORBIDDEN_ROLE = "Vous ne pouvez pas attribuer ce rôle : il a des droits que vous n'avez pas."
NOT_YOURSELF = "Vous ne pouvez pas faire cette action sur votre propre compte."
OUT_OF_SCOPE = "Cette entité est hors de votre périmètre."


class UserCreate(BaseModel):
    phone: str = Field(min_length=6, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    role: str = Field(min_length=1, max_length=40, description="Code du rôle")
    entity_code: str | None = Field(default=None, max_length=255)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = Field(default=None, min_length=1, max_length=40)
    entity_code: str | None = Field(default=None, max_length=255)


class RoleRef(BaseModel):
    code: str
    name: str


class UserOut(BaseModel):
    id: uuid.UUID
    phone: str
    full_name: str
    role: RoleRef
    entity_code: str | None
    entity_name: str | None
    is_active: bool
    locked: bool
    must_change_password: bool
    last_login_at: datetime | None


class UserWithPassword(UserOut):
    temporary_password: str = Field(description="Affiché une seule fois, à remettre en main propre")


class DeviceOut(BaseModel):
    id: uuid.UUID
    name: str
    pin_enabled: bool
    pin_locked: bool
    created_at: datetime
    last_used_at: datetime | None
    revoked: bool


def _out(user: User) -> UserOut:
    if user.role is None:  # compte plateforme : jamais visible depuis une organisation
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return UserOut(
        id=user.id,
        phone=user.phone,
        full_name=user.full_name,
        role=RoleRef(code=user.role.code, name=user.role.name),
        entity_code=user.entity.code if user.entity else None,
        entity_name=user.entity.name if user.entity else None,
        is_active=user.is_active,
        locked=user.locked_at is not None,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
    )


def _role(db: Session, code: str) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Rôle introuvable : {code}")
    return role


def _entity(db: Session, code: str | None) -> Entity | None:
    if not code:
        return None
    entity = db.scalar(select(Entity).where(Entity.code == code.upper()))
    if entity is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Entité introuvable : {code}")
    return entity


def _check_assignment(principal: Principal | None, role: Role, entity: Entity | None) -> None:
    """Refuse un rôle plus puissant que le sien ou un rattachement hors de son périmètre."""
    if principal is None or principal.is_admin:
        return
    mine = principal.user.role.grants if principal.user.role else frozenset()
    if role.is_admin or not role.grants <= mine:
        raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN_ROLE)
    if entity is None or not principal.covers(entity.code):
        raise HTTPException(status.HTTP_403_FORBIDDEN, OUT_OF_SCOPE)


def _visible(principal: Principal, user: User) -> bool:
    if principal.scope_code is None:
        return True
    return user.entity is not None and principal.covers(user.entity.code)


def _target(db: Session, principal: Principal, user_id: uuid.UUID) -> User:
    """Compte à gérer : dans le périmètre, et jamais un super administrateur pour un non-admin."""
    user = db.get(User, user_id, with_for_update=True)
    if user is None or not _visible(principal, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if user.role is not None and user.role.is_admin and not principal.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN_ROLE)
    return user


def _not_self(principal: Principal, user: User) -> None:
    if user.id == principal.user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_YOURSELF)


def create_user(
    db: Session,
    body: UserCreate,
    *,
    password: str,
    must_change: bool,
    actor_id: str | None,
    ip_address: str | None,
    principal: Principal | None = None,
) -> User:
    """Crée un compte (utilisé par la route, la commande `make admin` et les données de démo)."""
    try:
        phone = normalize_phone(body.phone)
    except RuleError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    with bypass(db):  # un numéro = un compte, toutes organisations confondues
        taken = db.scalar(select(User.id).where(User.phone == phone)) is not None
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce numéro a déjà un compte.")
    role = _role(db, body.role)
    entity = _entity(db, body.entity_code)
    _check_assignment(principal, role, entity)
    user = User(
        phone=phone,
        full_name=body.full_name.strip(),
        role=role,
        entity=entity,
        password_hash=hash_secret(password),
        must_change_password=must_change,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        action="utilisateur.creer",
        object_type="utilisateur",
        object_id=str(user.id),
        entity_code=entity.code if entity else None,
        actor_id=actor_id,
        after=user.audit_view(),
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def _audit(
    db: Session,
    request: Request,
    principal: Principal,
    user: User,
    action: str,
    before: dict[str, object],
    reason: str | None = None,
) -> None:
    record_audit(
        db,
        action=action,
        object_type="utilisateur",
        object_id=str(user.id),
        entity_code=user.entity.code if user.entity else None,
        actor_id=principal.user_id,
        before=before,
        after=user.audit_view(),
        ip_address=client_ip(request),
        reason=reason,
    )


def _close_sessions(db: Session, user: User) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


# ---------- routes ----------


@router.get("", response_model=list[UserOut])
def list_users(principal: CanRead, db: SessionDep) -> list[UserOut]:
    users = db.scalars(select(User).order_by(User.full_name))
    return [_out(u) for u in users if _visible(principal, u)]


@router.post("", response_model=UserWithPassword, status_code=status.HTTP_201_CREATED)
def create_user_route(
    body: UserCreate, request: Request, principal: CanCreate, db: SessionDep
) -> UserWithPassword:
    password = temporary_password()
    user = create_user(
        db,
        body,
        password=password,
        must_change=True,
        actor_id=principal.user_id,
        ip_address=client_ip(request),
        principal=principal,
    )
    return UserWithPassword(**_out(user).model_dump(), temporary_password=password)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID, body: UserUpdate, request: Request, principal: CanEdit, db: SessionDep
) -> UserOut:
    user = _target(db, principal, user_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return _out(user)
    if {"role", "entity_code"} & changes.keys():
        _not_self(principal, user)
    before = user.audit_view()
    role = _role(db, changes["role"]) if changes.get("role") else user.role
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    entity = _entity(db, changes["entity_code"]) if "entity_code" in changes else user.entity
    if {"role", "entity_code"} & changes.keys():
        _check_assignment(principal, role, entity)
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if role.id != user.role_id or entity is not user.entity:
        user.role = role
        user.entity = entity
        _close_sessions(db, user)  # les nouveaux droits s'appliquent dès la reconnexion
    db.flush()
    _audit(db, request, principal, user, "utilisateur.modifier", before)
    db.commit()
    db.refresh(user)
    return _out(user)


@router.post("/{user_id}/desactiver", response_model=UserOut)
def deactivate_user(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanDisable, db: SessionDep
) -> UserOut:
    user = _target(db, principal, user_id)
    _not_self(principal, user)
    if user.is_active:
        before = user.audit_view()
        user.is_active = False
        _close_sessions(db, user)
        _audit(db, request, principal, user, "utilisateur.desactiver", before, motif.reason)
        db.commit()
    return _out(user)


@router.post("/{user_id}/reactiver", response_model=UserOut)
def reactivate_user(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> UserOut:
    user = _target(db, principal, user_id)
    if not user.is_active:
        before = user.audit_view()
        user.is_active = True
        _audit(db, request, principal, user, "utilisateur.reactiver", before, motif.reason)
        db.commit()
    return _out(user)


@router.post("/{user_id}/debloquer", response_model=UserOut)
def unlock_user(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> UserOut:
    user = _target(db, principal, user_id)
    before = user.audit_view()
    user.locked_at = None
    user.failed_attempts = 0
    _audit(db, request, principal, user, "compte.debloquer", before, motif.reason)
    db.commit()
    return _out(user)


@router.post("/{user_id}/reinitialiser", response_model=UserWithPassword)
def reset_password(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> UserWithPassword:
    """Mot de passe oublié : nouveau mot de passe provisoire, sessions fermées, compte débloqué."""
    user = _target(db, principal, user_id)
    _not_self(principal, user)
    before = user.audit_view()
    password = temporary_password()
    user.password_hash = hash_secret(password)
    user.must_change_password = True
    user.locked_at = None
    user.failed_attempts = 0
    _close_sessions(db, user)
    _audit(db, request, principal, user, "mot_de_passe.reinitialiser", before, motif.reason)
    db.commit()
    return UserWithPassword(**_out(user).model_dump(), temporary_password=password)


@router.get("/{user_id}/appareils", response_model=list[DeviceOut])
def list_devices(user_id: uuid.UUID, principal: CanRead, db: SessionDep) -> list[DeviceOut]:
    user = db.get(User, user_id)
    if user is None or not _visible(principal, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    devices = db.scalars(
        select(TrustedDevice)
        .where(TrustedDevice.user_id == user_id)
        .order_by(TrustedDevice.created_at.desc())
    )
    return [
        DeviceOut(
            id=d.id,
            name=d.name,
            pin_enabled=d.pin_hash is not None,
            pin_locked=d.pin_locked_at is not None,
            created_at=d.created_at,
            last_used_at=d.last_used_at,
            revoked=d.revoked_at is not None,
        )
        for d in devices
    ]


@router.post("/appareils/{device_id}/retirer", status_code=status.HTTP_204_NO_CONTENT)
def revoke_device(
    device_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> None:
    """Retire un appareil à distance (perdu, volé) : PIN inutilisable, sessions fermées."""
    device = db.get(TrustedDevice, device_id, with_for_update=True)
    if device is None or not _visible(principal, device.user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appareil introuvable.")
    if device.revoked_at is not None:
        return
    now = utcnow()
    device.revoked_at = now
    db.execute(
        update(UserSession)
        .where(UserSession.device_id == device.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit(
        db,
        action="appareil.retirer",
        object_type="appareil",
        object_id=str(device.id),
        actor_id=principal.user_id,
        after={"device": device.name, "user": device.user.phone},
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    db.commit()
