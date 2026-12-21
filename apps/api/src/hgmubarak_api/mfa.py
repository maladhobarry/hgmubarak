"""Double authentification (ADR 0010) : activation par code QR, code à 6 chiffres à la connexion,
codes de secours. Obligatoire pour les super administrateurs, les auditeurs et la plateforme.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from hgmubarak_api import totp
from hgmubarak_api.audit import record_audit
from hgmubarak_api.auth import Me, _me, _revoke_sessions
from hgmubarak_api.deps import AnySessionDep, AuthDb, PendingOkDep, SettingsDep, client_ip, utcnow
from hgmubarak_api.i18n import error

router = APIRouter(prefix="/auth/2fa", tags=["double authentification"])


class Code(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class Enrollment(BaseModel):
    secret: str
    uri: str
    qr: str = Field(description="Image SVG du code QR (data URI)")


class Activated(BaseModel):
    recovery_codes: list[str] = Field(description="Affichés une seule fois")
    me: Me


@router.post("", response_model=Me)
def verify_code(
    body: Code, request: Request, principal: PendingOkDep, db: AuthDb, settings: SettingsDep
) -> Me:
    """Deuxième étape de la connexion : code de l'application, ou un code de secours."""
    session, user = principal.session, principal.user
    if not session.mfa_pending:
        return _me(session, settings)
    secret = totp.decrypt(user.totp_secret) if user.totp_secret else None
    if secret is None:
        raise error(status.HTTP_403_FORBIDDEN, "mfa_enroll_first")
    step = totp.verify(secret, body.code, last_step=user.totp_last_step)
    recovery = totp.recovery_digest(body.code)
    if step is not None:
        user.totp_last_step = step
    elif user.totp_recovery and recovery in user.totp_recovery:
        user.totp_recovery = [c for c in user.totp_recovery if c != recovery]
        record_audit(
            db,
            action="mfa.code_secours",
            object_type="utilisateur",
            object_id=str(user.id),
            actor_id=str(user.id),
            ip_address=client_ip(request),
            tenant_id=str(user.tenant_id) if user.tenant_id else None,
        )
    else:
        user.failed_attempts += 1
        if user.failed_attempts >= settings.max_failed_attempts:
            user.locked_at = utcnow()
            _revoke_sessions(db, user.id)
            record_audit(
                db,
                action="compte.bloquer",
                object_type="utilisateur",
                object_id=str(user.id),
                ip_address=client_ip(request),
                reason=f"{user.failed_attempts} erreurs de code de double authentification",
                tenant_id=str(user.tenant_id) if user.tenant_id else None,
            )
            db.commit()
            raise error(status.HTTP_423_LOCKED, "account_locked")
        db.commit()
        raise error(status.HTTP_401_UNAUTHORIZED, "mfa_wrong")
    user.failed_attempts = 0
    session.mfa_pending = False
    db.commit()
    return _me(session, settings)


@router.get("/inscription", response_model=Enrollment)
def start_enrollment(principal: PendingOkDep, db: AuthDb) -> Enrollment:
    """Nouveau secret à scanner ; il ne devient actif qu'après un premier code juste."""
    user = principal.user
    if user.totp_secret:
        raise error(status.HTTP_409_CONFLICT, "mfa_already")
    secret = totp.new_secret()
    user.totp_pending = totp.encrypt(secret)
    db.commit()
    uri = totp.provisioning_uri(secret, user.phone)
    return Enrollment(secret=secret, uri=uri, qr=totp.qr_svg_data_uri(uri))


@router.post("/inscription", response_model=Activated)
def finish_enrollment(
    body: Code, request: Request, principal: PendingOkDep, db: AuthDb, settings: SettingsDep
) -> Activated:
    user = principal.user
    if user.totp_secret:
        raise error(status.HTTP_409_CONFLICT, "mfa_already")
    secret = totp.decrypt(user.totp_pending) if user.totp_pending else None
    if secret is None:
        raise error(status.HTTP_409_CONFLICT, "mfa_no_pending")
    step = totp.verify(secret, body.code, last_step=None)
    if step is None:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "mfa_wrong")
    codes = totp.recovery_codes()
    user.totp_secret = user.totp_pending
    user.totp_pending = None
    user.totp_enabled_at = datetime.now(UTC)
    user.totp_last_step = step
    user.totp_recovery = [totp.recovery_digest(c) for c in codes]
    principal.session.mfa_pending = False
    record_audit(
        db,
        action="mfa.activer",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=str(user.id),
        ip_address=client_ip(request),
        tenant_id=str(user.tenant_id) if user.tenant_id else None,
    )
    db.commit()
    return Activated(recovery_codes=codes, me=_me(principal.session, settings))


@router.post("/desactiver", status_code=status.HTTP_204_NO_CONTENT)
def disable(
    body: Code,
    request: Request,
    response: Response,
    principal: AnySessionDep,
    db: AuthDb,
    settings: SettingsDep,
) -> None:
    """Désactivation volontaire : impossible quand la double authentification est obligatoire."""
    user = principal.user
    if settings.mfa_enforced and user.mfa_required:
        raise error(status.HTTP_403_FORBIDDEN, "forbidden")
    secret = totp.decrypt(user.totp_secret) if user.totp_secret else None
    if secret is None or totp.verify(secret, body.code, last_step=user.totp_last_step) is None:
        raise error(status.HTTP_422_UNPROCESSABLE_CONTENT, "mfa_wrong")
    user.totp_secret = None
    user.totp_recovery = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    record_audit(
        db,
        action="mfa.desactiver",
        object_type="utilisateur",
        object_id=str(user.id),
        actor_id=str(user.id),
        ip_address=client_ip(request),
        tenant_id=str(user.tenant_id) if user.tenant_id else None,
    )
    db.commit()
