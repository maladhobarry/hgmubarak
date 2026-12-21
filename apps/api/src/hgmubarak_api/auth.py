"""Connexion (exigences AUT, ADR 0007).

- Téléphone + mot de passe pour tous ; code PIN pour les caissiers, sur un appareil autorisé.
- Compte bloqué après 5 erreurs de mot de passe : seul un administrateur le débloque.
- Code PIN bloqué sur l'appareil après 5 erreurs : reconnexion par mot de passe obligatoire.
- Session dans un cookie HttpOnly ; fermée après 15 minutes sans activité et au bout de 12 h.
"""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.config import Settings
from hgmubarak_api.deps import (
    AnySessionDep,
    AuthDb,
    CurrentDep,
    PendingOkDep,
    SettingsDep,
    client_ip,
    user_agent,
    utcnow,
)
from hgmubarak_api.i18n import error, field_error
from hgmubarak_api.models.user import (
    LoginEvent,
    LoginMethod,
    TrustedDevice,
    User,
    UserSession,
)
from hgmubarak_api.permissions import permission_map
from hgmubarak_api.security import (
    RuleError,
    check_password,
    check_pin,
    hash_secret,
    needs_rehash,
    new_token,
    normalize_phone,
    same_digest,
    token_digest,
    verify_secret,
)

router = APIRouter(prefix="/auth", tags=["connexion"])

WRONG_CREDENTIALS = "wrong_credentials"
ACCOUNT_LOCKED = "account_locked"
ACCOUNT_DISABLED = "account_disabled"
WRONG_PIN = "wrong_pin"
PIN_LOCKED = "pin_locked"
PIN_UNAVAILABLE = "pin_unavailable"
PIN_CASHIERS_ONLY = "pin_not_for_role"
PIN_NEEDS_LOGIN = "pin_needs_login"
CURRENT_MISMATCH = "current_mismatch"
DEVICE_COOKIE_DAYS = 365


# ---------- schémas ----------


class Credentials(BaseModel):
    phone: str = Field(min_length=6, max_length=32)
    password: str = Field(min_length=1, max_length=256)


class PinLogin(BaseModel):
    pin: str = Field(min_length=1, max_length=12)


class PinSetup(BaseModel):
    pin: str = Field(min_length=1, max_length=12)
    device_name: str = Field(default="Appareil de caisse", min_length=1, max_length=80)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class EntityRefOut(BaseModel):
    code: str
    name: str


class RoleOut(BaseModel):
    code: str
    name: str
    is_admin: bool
    pin_allowed: bool


class Me(BaseModel):
    id: uuid.UUID
    phone: str
    full_name: str
    first_name: str
    # Compte plateforme : crée les organisations clientes, ne voit pas leurs données.
    is_platform: bool
    tenant: EntityRefOut | None
    role: RoleOut | None
    # Droits effectifs : {"organisation": ["lire", "creer"], …} (grille DRT)
    permissions: dict[str, list[str]]
    entity: EntityRefOut | None
    must_change_password: bool
    method: LoginMethod
    idle_minutes: int
    # Double authentification : "verify" = code attendu, "enroll" = à activer avant de continuer.
    mfa_step: str | None
    mfa_enabled: bool
    mfa_required: bool


class DeviceStatus(BaseModel):
    pin_available: bool
    first_name: str | None = None


class LoginEventOut(BaseModel):
    occurred_at: str
    method: LoginMethod
    success: bool
    reason: str | None
    ip_address: str | None
    user_agent: str | None


# ---------- outils ----------


def _me(session: UserSession, settings: Settings) -> Me:
    user = session.user
    return Me(
        id=user.id,
        phone=user.phone,
        full_name=user.full_name,
        first_name=user.first_name,
        is_platform=user.is_platform,
        tenant=EntityRefOut(code=user.tenant.code, name=user.tenant.name) if user.tenant else None,
        role=RoleOut(
            code=user.role.code,
            name=user.role.name,
            is_admin=user.role.is_admin,
            pin_allowed=user.role.pin_allowed,
        )
        if user.role
        else None,
        permissions=permission_map(user.role.grants) if user.role else {},
        entity=EntityRefOut(code=user.entity.code, name=user.entity.name) if user.entity else None,
        must_change_password=user.must_change_password,
        method=session.method,
        idle_minutes=settings.session_idle_minutes,
        mfa_step=("verify" if user.totp_secret else "enroll") if session.mfa_pending else None,
        mfa_enabled=user.totp_secret is not None,
        mfa_required=settings.mfa_enforced and user.mfa_required,
    )


def _event(
    db: Session,
    request: Request,
    *,
    method: LoginMethod,
    success: bool,
    user: User | None = None,
    phone: str | None = None,
    reason: str | None = None,
) -> None:
    db.add(
        LoginEvent(
            user_id=user.id if user else None,
            phone=(user.phone if user else phone),
            method=method,
            success=success,
            reason=reason,
            ip_address=client_ip(request),
            user_agent=user_agent(request),
        )
    )


def _open_session(
    db: Session,
    request: Request,
    response: Response,
    settings: Settings,
    user: User,
    *,
    method: LoginMethod,
    device: TrustedDevice | None = None,
) -> UserSession:
    token = new_token()
    now = utcnow()
    session = UserSession(
        token_hash=token_digest(token),
        user_id=user.id,
        device_id=device.id if device else None,
        method=method,
        # Par mot de passe : code de double authentification si activée ou obligatoire.
        mfa_pending=method is LoginMethod.PASSWORD
        and (user.totp_secret is not None or (settings.mfa_enforced and user.mfa_required)),
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_max_hours),
        ip_address=client_ip(request),
        user_agent=user_agent(request),
    )
    db.add(session)
    user.last_login_at = now
    _event(db, request, method=method, success=True, user=user)
    db.commit()
    db.refresh(session)
    response.set_cookie(
        settings.session_cookie,
        token,
        max_age=settings.session_max_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return session


def _revoke_sessions(db: Session, user_id: uuid.UUID, *, keep: uuid.UUID | None = None) -> None:
    query = update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if keep is not None:
        query = query.where(UserSession.id != keep)
    db.execute(query.values(revoked_at=utcnow()))


def _device_from_cookie(db: Session, raw: str | None) -> TrustedDevice | None:
    """Appareil autorisé désigné par le cookie « identifiant.secret », s'il est valide."""
    if not raw or "." not in raw:
        return None
    device_id, secret = raw.split(".", 1)
    try:
        key = uuid.UUID(device_id)
    except ValueError:
        return None
    device = db.get(TrustedDevice, key, with_for_update=True)
    if device is None or device.revoked_at is not None:
        return None
    if not same_digest(device.secret_hash, token_digest(secret)):
        return None
    return device


# ---------- routes ----------


@router.post("/connexion", response_model=Me)
def login(
    body: Credentials,
    request: Request,
    response: Response,
    db: AuthDb,
    settings: SettingsDep,
) -> Me:
    try:
        phone = normalize_phone(body.phone)
    except RuleError as exc:
        raise field_error(status.HTTP_422_UNPROCESSABLE_CONTENT, exc, "phone") from exc
    user = db.scalar(select(User).where(User.phone == phone).with_for_update())

    if user is None or user.locked_at is not None:
        verify_secret(None, body.password)  # même durée de réponse, compte connu ou non
        _event(
            db,
            request,
            method=LoginMethod.PASSWORD,
            success=False,
            user=user,
            phone=phone,
            reason="compte_bloque" if user else "numero_inconnu",
        )
        db.commit()
        if user is None:
            raise error(status.HTTP_401_UNAUTHORIZED, WRONG_CREDENTIALS)
        raise error(status.HTTP_423_LOCKED, ACCOUNT_LOCKED)

    if not verify_secret(user.password_hash, body.password):
        user.failed_attempts += 1
        locked = user.failed_attempts >= settings.max_failed_attempts
        _event(db, request, method=LoginMethod.PASSWORD, success=False, user=user, reason="erreur")
        if locked:
            user.locked_at = utcnow()
            _revoke_sessions(db, user.id)
            record_audit(
                db,
                action="compte.bloquer",
                object_type="utilisateur",
                object_id=str(user.id),
                after=user.audit_view(),
                ip_address=client_ip(request),
                reason=f"{user.failed_attempts} erreurs de mot de passe",
            )
        db.commit()
        if locked:
            raise error(status.HTTP_423_LOCKED, ACCOUNT_LOCKED)
        raise error(status.HTTP_401_UNAUTHORIZED, WRONG_CREDENTIALS)

    if not user.is_active or (user.tenant is not None and not user.tenant.is_active):
        _event(
            db, request, method=LoginMethod.PASSWORD, success=False, user=user, reason="desactive"
        )
        db.commit()
        raise error(status.HTTP_403_FORBIDDEN, ACCOUNT_DISABLED)

    user.failed_attempts = 0
    if needs_rehash(user.password_hash):
        user.password_hash = hash_secret(body.password)
    session = _open_session(db, request, response, settings, user, method=LoginMethod.PASSWORD)
    return _me(session, settings)


@router.post("/pin", response_model=Me)
def login_with_pin(
    body: PinLogin,
    request: Request,
    response: Response,
    db: AuthDb,
    settings: SettingsDep,
) -> Me:
    device = _device_from_cookie(db, request.cookies.get(settings.device_cookie))
    if device is None or device.pin_hash is None:
        raise error(status.HTTP_403_FORBIDDEN, PIN_UNAVAILABLE)
    user = device.user
    if device.pin_locked_at is not None:
        raise error(status.HTTP_423_LOCKED, PIN_LOCKED)
    if user.locked_at is not None:
        raise error(status.HTTP_423_LOCKED, ACCOUNT_LOCKED)
    tenant_off = user.tenant is not None and not user.tenant.is_active
    if not user.is_active or tenant_off or user.role is None or not user.role.pin_allowed:
        raise error(status.HTTP_403_FORBIDDEN, ACCOUNT_DISABLED)

    if not verify_secret(device.pin_hash, body.pin):
        device.pin_failed_attempts += 1
        locked = device.pin_failed_attempts >= settings.max_failed_attempts
        _event(db, request, method=LoginMethod.PIN, success=False, user=user, reason="erreur")
        if locked:
            device.pin_locked_at = utcnow()
            record_audit(
                db,
                action="appareil.bloquer_pin",
                object_type="appareil",
                object_id=str(device.id),
                actor_id=str(user.id),
                after={"device": device.name, "user": user.phone},
                ip_address=client_ip(request),
                reason=f"{device.pin_failed_attempts} erreurs de code PIN",
            )
        db.commit()
        if locked:
            raise error(status.HTTP_423_LOCKED, PIN_LOCKED)
        raise error(status.HTTP_401_UNAUTHORIZED, WRONG_PIN)

    device.pin_failed_attempts = 0
    device.last_used_at = utcnow()
    session = _open_session(
        db, request, response, settings, user, method=LoginMethod.PIN, device=device
    )
    return _me(session, settings)


@router.get("/appareil", response_model=DeviceStatus)
def device_status(request: Request, db: AuthDb, settings: SettingsDep) -> DeviceStatus:
    """Indique à l'écran de connexion s'il peut proposer le code PIN sur cet appareil."""
    device = _device_from_cookie(db, request.cookies.get(settings.device_cookie))
    db.rollback()  # lecture seule : libère le verrou pris sur l'appareil
    if device is None or device.pin_hash is None or device.pin_locked_at is not None:
        return DeviceStatus(pin_available=False)
    if not device.user.is_active or device.user.locked_at is not None:
        return DeviceStatus(pin_available=False)
    return DeviceStatus(pin_available=True, first_name=device.user.first_name)


@router.post("/appareil/pin", status_code=status.HTTP_204_NO_CONTENT)
def set_device_pin(
    body: PinSetup,
    request: Request,
    response: Response,
    principal: CurrentDep,
    db: AuthDb,
    settings: SettingsDep,
) -> None:
    """Autorise cet appareil et y active (ou change) le code PIN du caissier connecté."""
    user = principal.session.user
    if user.role is None or not user.role.pin_allowed:
        raise error(status.HTTP_403_FORBIDDEN, PIN_CASHIERS_ONLY)
    if principal.session.method is not LoginMethod.PASSWORD:
        raise error(status.HTTP_403_FORBIDDEN, PIN_NEEDS_LOGIN)
    try:
        check_pin(body.pin)
    except RuleError as exc:
        raise field_error(status.HTTP_422_UNPROCESSABLE_CONTENT, exc, "pin") from exc

    device = _device_from_cookie(db, request.cookies.get(settings.device_cookie))
    action = "appareil.changer_pin"
    if device is None or device.user_id != user.id:
        secret = new_token()
        device = TrustedDevice(
            user_id=user.id, name=body.device_name.strip(), secret_hash=token_digest(secret)
        )
        db.add(device)
        db.flush()
        action = "appareil.autoriser"
        response.set_cookie(
            settings.device_cookie,
            f"{device.id}.{secret}",
            max_age=DEVICE_COOKIE_DAYS * 86400,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            path="/auth",
        )
    device.pin_hash = hash_secret(body.pin)
    device.pin_failed_attempts = 0
    device.pin_locked_at = None
    record_audit(
        db,
        action=action,
        object_type="appareil",
        object_id=str(device.id),
        actor_id=principal.user_id,
        after={"device": device.name, "user": user.phone},
        ip_address=client_ip(request),
    )
    db.commit()


@router.get("/moi", response_model=Me)
def whoami(principal: PendingOkDep, settings: SettingsDep) -> Me:
    return _me(principal.session, settings)


@router.post("/deconnexion", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: AuthDb, settings: SettingsDep) -> None:
    token = request.cookies.get(settings.session_cookie)
    if token:
        db.execute(
            update(UserSession)
            .where(UserSession.token_hash == token_digest(token), UserSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        db.commit()
    response.delete_cookie(
        settings.session_cookie,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


@router.post("/mot-de-passe", response_model=Me)
def change_password(
    body: PasswordChange,
    request: Request,
    principal: AnySessionDep,
    db: AuthDb,
    settings: SettingsDep,
) -> Me:
    """Change le mot de passe ; ferme les autres sessions de la personne."""
    user = principal.session.user
    if not verify_secret(user.password_hash, body.current_password):
        raise error(
            status.HTTP_422_UNPROCESSABLE_CONTENT, CURRENT_MISMATCH, field="current_password"
        )
    if body.new_password == body.current_password:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "same_password", field="new_password")
    try:
        check_password(body.new_password, phone=user.phone)
    except RuleError as exc:
        raise field_error(status.HTTP_422_UNPROCESSABLE_CONTENT, exc, "new_password") from exc
    user.password_hash = hash_secret(body.new_password)
    user.must_change_password = False
    _revoke_sessions(db, user.id, keep=principal.session.id)
    record_audit(
        db,
        action="mot_de_passe.changer",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=str(user.id),
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(principal.session)
    return _me(principal.session, settings)


@router.get("/historique", response_model=list[LoginEventOut])
def my_history(principal: CurrentDep, db: AuthDb) -> list[LoginEventOut]:
    """Les 20 dernières tentatives de connexion sur mon compte."""
    events = db.scalars(
        select(LoginEvent)
        .where(LoginEvent.user_id == principal.session.user_id)
        .order_by(LoginEvent.id.desc())
        .limit(20)
    )
    return [
        LoginEventOut(
            occurred_at=e.occurred_at.isoformat(),
            method=e.method,
            success=e.success,
            reason=e.reason,
            ip_address=str(e.ip_address) if e.ip_address else None,
            user_agent=e.user_agent,
        )
        for e in events
    ]
