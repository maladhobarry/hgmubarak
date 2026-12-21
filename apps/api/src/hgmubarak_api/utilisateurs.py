"""Gestion des comptes (module « utilisateurs » de la grille DRT, ADR 0008).

Garde-fous contre l'élévation de droits :
- chacun ne gère que les comptes de son périmètre ;
- on ne peut attribuer qu'un rôle dont on possède soi-même tous les droits ;
- seul un super administrateur peut créer ou modifier un super administrateur ;
- personne ne peut changer son propre rôle, son rattachement, ni désactiver son compte.
"""

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.config import get_settings
from hgmubarak_api.db import bypass
from hgmubarak_api.deps import AdminDep, Principal, SessionDep, client_ip, require, utcnow
from hgmubarak_api.entites import Motif
from hgmubarak_api.i18n import error, field_error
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

NOT_FOUND = "user_not_found"
# Nom gardé par un compte anonymisé ; l'interface affiche « Utilisateur supprimé » traduit.
DELETED_NAME = "—"
FORBIDDEN_ROLE = "role_forbidden"
NOT_YOURSELF = "not_yourself"
OUT_OF_SCOPE = "out_of_scope"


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
    mfa_enabled: bool
    deletion_requested: bool
    deletion_reason: str | None
    deleted: bool
    purge_from: datetime | None = Field(description="Purge des traces possible à partir de")
    purged: bool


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
        raise error(status.HTTP_404_NOT_FOUND, NOT_FOUND)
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
        mfa_enabled=user.totp_secret is not None,
        deletion_requested=user.deletion_requested_at is not None,
        deletion_reason=user.deletion_reason,
        deleted=user.deleted_at is not None,
        purge_from=user.deleted_at + timedelta(days=get_settings().purge_after_days)
        if user.deleted_at
        else None,
        purged=user.purged_at is not None,
    )


def _role(db: Session, code: str) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:
        raise error(status.HTTP_404_NOT_FOUND, "role_not_found_code", code=code, field="role")
    return role


def _entity(db: Session, code: str | None) -> Entity | None:
    if not code:
        return None
    entity = db.scalar(select(Entity).where(Entity.code == code.upper()))
    if entity is None:
        raise error(status.HTTP_404_NOT_FOUND, "entity_not_found", code=code, field="entity_code")
    return entity


def _check_assignment(principal: Principal | None, role: Role, entity: Entity | None) -> None:
    """Refuse un rôle plus puissant que le sien ou un rattachement hors de son périmètre."""
    if principal is None or principal.is_admin:
        return
    mine = principal.user.role.grants if principal.user.role else frozenset()
    if role.is_admin or not role.grants <= mine:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN_ROLE)
    if entity is None or not principal.covers(entity.code):
        raise error(status.HTTP_403_FORBIDDEN, OUT_OF_SCOPE)


def _visible(principal: Principal, user: User) -> bool:
    if principal.scope_code is None:
        return True
    return user.entity is not None and principal.covers(user.entity.code)


def _target(
    db: Session, principal: Principal, user_id: uuid.UUID, *, allow_deleted: bool = False
) -> User:
    """Compte à gérer : dans le périmètre, et jamais un super administrateur pour un non-admin."""
    user = db.get(User, user_id, with_for_update=True)
    if user is None or not _visible(principal, user):
        raise error(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if user.deleted_at is not None and not allow_deleted:
        raise error(status.HTTP_409_CONFLICT, "already_deleted")
    if user.role is not None and user.role.is_admin and not principal.is_admin:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN_ROLE)
    return user


def _not_self(principal: Principal, user: User) -> None:
    if user.id == principal.user.id:
        raise error(status.HTTP_403_FORBIDDEN, NOT_YOURSELF)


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
        raise field_error(status.HTTP_422_UNPROCESSABLE_CONTENT, exc, "phone") from exc
    with bypass(db):  # un numéro = un compte, toutes organisations confondues
        taken = db.scalar(select(User.id).where(User.phone == phone)) is not None
    if taken:
        raise error(status.HTTP_409_CONFLICT, "phone_taken", field="phone")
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
        raise error(status.HTTP_404_NOT_FOUND, NOT_FOUND)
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
        raise error(status.HTTP_404_NOT_FOUND, NOT_FOUND)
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
        raise error(status.HTTP_404_NOT_FOUND, "device_not_found")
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


# ---------- double authentification ----------


@router.post("/{user_id}/reinitialiser-2fa", response_model=UserOut)
def reset_mfa(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> UserOut:
    """Téléphone perdu : la personne réactivera la double authentification à sa connexion."""
    user = _target(db, principal, user_id)
    _not_self(principal, user)
    before = user.audit_view()
    user.totp_secret = None
    user.totp_pending = None
    user.totp_recovery = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    _close_sessions(db, user)
    _audit(db, request, principal, user, "mfa.reinitialiser", before, motif.reason)
    db.commit()
    return _out(user)


# ---------- suppression en deux temps ----------


@router.post("/{user_id}/suppression/demander", response_model=UserOut)
def request_deletion(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanDisable, db: SessionDep
) -> UserOut:
    """Étape 1 : une personne habilitée demande la suppression, avec un motif."""
    user = _target(db, principal, user_id)
    _not_self(principal, user)
    if user.deletion_requested_at is not None:
        raise error(status.HTTP_409_CONFLICT, "deletion_already_requested")
    before = user.audit_view()
    user.deletion_requested_at = utcnow()
    user.deletion_requested_by = principal.user.id
    user.deletion_reason = motif.reason
    _audit(db, request, principal, user, "utilisateur.demander_suppression", before, motif.reason)
    db.commit()
    return _out(user)


def _pending_deletion(db: Session, principal: Principal, user_id: uuid.UUID) -> User:
    user = _target(db, principal, user_id)
    if user.deletion_requested_at is None:
        raise error(status.HTTP_409_CONFLICT, "deletion_not_requested")
    return user


def _other_admins(db: Session, principal: Principal) -> int:
    """Autres super administrateurs actifs de l'organisation (règle des quatre yeux)."""
    count = db.scalar(
        select(func.count())
        .select_from(User)
        .join(Role, Role.id == User.role_id)
        .where(Role.is_admin, User.is_active, User.id != principal.user.id)
    )
    return count or 0


def _clear_request(user: User) -> None:
    user.deletion_requested_at = None
    user.deletion_requested_by = None
    user.deletion_reason = None


@router.post("/{user_id}/suppression/annuler", response_model=UserOut)
def cancel_deletion(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: CanEdit, db: SessionDep
) -> UserOut:
    user = _pending_deletion(db, principal, user_id)
    before = user.audit_view()
    _clear_request(user)
    _audit(db, request, principal, user, "utilisateur.annuler_suppression", before, motif.reason)
    db.commit()
    return _out(user)


@router.post("/{user_id}/suppression/refuser", response_model=UserOut)
def refuse_deletion(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> UserOut:
    user = _pending_deletion(db, principal, user_id)
    before = user.audit_view()
    _clear_request(user)
    _audit(db, request, principal, user, "utilisateur.refuser_suppression", before, motif.reason)
    db.commit()
    return _out(user)


@router.post("/{user_id}/suppression/valider", response_model=UserOut)
def approve_deletion(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> UserOut:
    """Étape 2 : un super administrateur valide. Le compte est anonymisé, jamais effacé :
    l'historique (opérations, journal d'audit) garde un auteur, sans nom ni numéro."""
    user = _pending_deletion(db, principal, user_id)
    _not_self(principal, user)
    if user.deletion_requested_by == principal.user.id and _other_admins(db, principal) > 0:
        raise error(status.HTTP_403_FORBIDDEN, "four_eyes")
    now = utcnow()
    user.full_name = DELETED_NAME
    user.phone = "+0" + user.id.hex[:14]  # unique, ne correspond à aucun vrai numéro
    user.password_hash = hash_secret(secrets.token_urlsafe(32))
    user.is_active = False
    user.totp_secret = None
    user.totp_pending = None
    user.totp_recovery = None
    user.deleted_at = now
    _close_sessions(db, user)
    db.execute(
        update(TrustedDevice)
        .where(TrustedDevice.user_id == user.id, TrustedDevice.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit(
        db,
        action="utilisateur.supprimer",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=principal.user_id,
        before={"demande_par": str(user.deletion_requested_by)},
        after={"anonymise": True},
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    db.commit()
    return _out(user)


@router.post("/{user_id}/purger", response_model=UserOut)
def purge_user(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> UserOut:
    """Étape 3, après le délai : efface les traces techniques (connexions, appareils)."""
    user = _target(db, principal, user_id, allow_deleted=True)
    if user.deleted_at is None:
        raise error(status.HTTP_409_CONFLICT, "purge_not_deleted")
    purge_from = user.deleted_at + timedelta(days=get_settings().purge_after_days)
    if utcnow() < purge_from:
        raise error(status.HTTP_409_CONFLICT, "purge_too_early", date=purge_from.date().isoformat())
    removed = db.scalar(select(func.purge_user_traces(user.id)))
    user.purged_at = utcnow()
    record_audit(
        db,
        action="utilisateur.purger",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=principal.user_id,
        after={"connexions_effacees": removed},
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    db.commit()
    return _out(user)
