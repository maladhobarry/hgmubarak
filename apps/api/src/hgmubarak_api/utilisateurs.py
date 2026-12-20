"""Gestion des comptes par l'administrateur : créer, débloquer, réinitialiser, retirer un appareil.

Provisoire : réservé au rôle administrateur. La grille des droits (DRT) remplacera ce contrôle,
et l'écran de gestion des utilisateurs arrive avec ce module.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.deps import AdminDep, SessionDep, client_ip, utcnow
from hgmubarak_api.entites import Motif
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.user import TrustedDevice, User, UserRole, UserSession
from hgmubarak_api.security import RuleError, hash_secret, normalize_phone, temporary_password

router = APIRouter(prefix="/utilisateurs", tags=["utilisateurs"])


class UserCreate(BaseModel):
    phone: str = Field(min_length=6, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    role: UserRole
    entity_code: str | None = Field(default=None, max_length=255)


class UserOut(BaseModel):
    id: uuid.UUID
    phone: str
    full_name: str
    role: UserRole
    entity_code: str | None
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
    return UserOut(
        id=user.id,
        phone=user.phone,
        full_name=user.full_name,
        role=user.role,
        entity_code=user.entity.code if user.entity else None,
        is_active=user.is_active,
        locked=user.locked_at is not None,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
    )


def _get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable.")
    return user


def create_user(
    db: Session,
    body: UserCreate,
    *,
    password: str,
    must_change: bool,
    actor_id: str | None,
    ip_address: str | None,
) -> User:
    """Crée un compte (utilisé par la route, la commande `make admin` et les données de démo)."""
    try:
        phone = normalize_phone(body.phone)
    except RuleError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if db.scalar(select(User.id).where(User.phone == phone)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce numéro a déjà un compte.")
    entity = None
    if body.entity_code:
        entity = db.scalar(select(Entity).where(Entity.code == body.entity_code.upper()))
        if entity is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Entité introuvable : {body.entity_code}"
            )
    user = User(
        phone=phone,
        full_name=body.full_name.strip(),
        role=body.role,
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


@router.get("", response_model=list[UserOut])
def list_users(_: AdminDep, db: SessionDep) -> list[UserOut]:
    return [_out(u) for u in db.scalars(select(User).order_by(User.full_name))]


@router.post("", response_model=UserWithPassword, status_code=status.HTTP_201_CREATED)
def create_user_route(
    body: UserCreate, request: Request, principal: AdminDep, db: SessionDep
) -> UserWithPassword:
    password = temporary_password()
    user = create_user(
        db,
        body,
        password=password,
        must_change=True,
        actor_id=principal.user_id,
        ip_address=client_ip(request),
    )
    return UserWithPassword(**_out(user).model_dump(), temporary_password=password)


@router.post("/{user_id}/debloquer", response_model=UserOut)
def unlock_user(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> UserOut:
    user = _get_user(db, user_id)
    before = user.audit_view()
    user.locked_at = None
    user.failed_attempts = 0
    record_audit(
        db,
        action="compte.debloquer",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=principal.user_id,
        before=before,
        after=user.audit_view(),
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    db.commit()
    return _out(user)


@router.post("/{user_id}/reinitialiser", response_model=UserWithPassword)
def reset_password(
    user_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> UserWithPassword:
    """Mot de passe oublié : nouveau mot de passe provisoire, sessions fermées, compte débloqué."""
    user = _get_user(db, user_id)
    before = user.audit_view()
    password = temporary_password()
    user.password_hash = hash_secret(password)
    user.must_change_password = True
    user.locked_at = None
    user.failed_attempts = 0
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    record_audit(
        db,
        action="mot_de_passe.reinitialiser",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=principal.user_id,
        before=before,
        after=user.audit_view(),
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    db.commit()
    return UserWithPassword(**_out(user).model_dump(), temporary_password=password)


@router.get("/{user_id}/appareils", response_model=list[DeviceOut])
def list_devices(user_id: uuid.UUID, _: AdminDep, db: SessionDep) -> list[DeviceOut]:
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
    device_id: uuid.UUID, motif: Motif, request: Request, principal: AdminDep, db: SessionDep
) -> None:
    """Retire un appareil à distance (perdu, volé) : PIN inutilisable, sessions fermées."""
    device = db.get(TrustedDevice, device_id, with_for_update=True)
    if device is None:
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
