"""Dépendances communes des routes : base, adresse du client, utilisateur connecté."""

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.config import Settings
from hgmubarak_api.db import get_session, use_bypass, use_tenant
from hgmubarak_api.i18n import error
from hgmubarak_api.models.user import User, UserSession
from hgmubarak_api.permissions import Action, Module
from hgmubarak_api.security import token_digest


def app_settings(request: Request) -> Settings:
    """Réglages de l'application en cours (ceux passés à create_app, y compris en test)."""
    settings: Settings = request.app.state.settings
    return settings


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(app_settings)]

NOT_LOGGED_IN = "not_logged_in"
EXPIRED = "expired"
MUST_CHANGE = "must_change"
FORBIDDEN = "forbidden"


def client_ip(request: Request) -> str | None:
    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None


def user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    return value[:255] if value else None


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Principal:
    """La personne connectée, sa session, ses droits et son périmètre."""

    session: UserSession

    @property
    def user(self) -> User:
        return self.session.user

    @property
    def user_id(self) -> str:
        return str(self.session.user_id)

    @property
    def is_admin(self) -> bool:
        return self.user.role is not None and self.user.role.is_admin

    def can(self, module: Module, action: Action) -> bool:
        return self.user.role is not None and self.user.role.allows(module, action)

    @property
    def scope_code(self) -> str | None:
        """Code de l'entité de rattachement ; None = toute l'organisation."""
        return self.user.entity.code if self.user.entity else None

    def covers(self, code: str) -> bool:
        """L'entité `code` est-elle dans le périmètre de cette personne ?"""
        scope = self.scope_code
        if scope is None:
            return True
        if code == scope:
            return True
        role = self.user.role
        return role is not None and role.include_children and code.startswith(scope + "-")


def load_session(request: Request, db: Session, settings: Settings) -> UserSession:
    """Session valide du cookie, sinon 401. Prolonge la session (inactivité) à chaque appel."""
    token = request.cookies.get(settings.session_cookie)
    if not token:
        raise error(status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN)
    use_bypass(db)  # la session se cherche par son jeton, avant de connaître l'organisation
    found = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_digest(token), UserSession.revoked_at.is_(None)
        )
    )
    if found is None:
        raise error(status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN)
    now = utcnow()
    idle_limit = found.last_seen_at + timedelta(minutes=settings.session_idle_minutes)
    user = found.user
    tenant_off = user.tenant is not None and not user.tenant.is_active
    if (
        now > found.expires_at
        or now > idle_limit
        or not user.is_active
        or user.locked_at
        or tenant_off
    ):
        found.revoked_at = now
        db.commit()
        raise error(status.HTTP_401_UNAUTHORIZED, EXPIRED)
    found.last_seen_at = now
    db.commit()
    # Ensuite, la personne ne voit que son organisation (la plateforme : aucune).
    use_tenant(db, user.tenant_id)
    return found


def _pending_ok(request: Request, db: SessionDep, settings: SettingsDep) -> Principal:
    return Principal(load_session(request, db, settings))


def _any_session(principal: Annotated[Principal, Depends(_pending_ok)]) -> Principal:
    """Session complète : la double authentification, si elle est attendue, a été faite."""
    if principal.session.mfa_pending:
        key = "mfa_required" if principal.user.totp_secret else "mfa_enroll_first"
        raise error(status.HTTP_403_FORBIDDEN, key)
    return principal


def current_principal(principal: Annotated[Principal, Depends(_any_session)]) -> Principal:
    if principal.session.user.must_change_password:
        raise error(status.HTTP_403_FORBIDDEN, MUST_CHANGE)
    return principal


def _admin(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    if not principal.is_admin:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    return principal


def require(module: Module, action: Action) -> Callable[[Principal], Principal]:
    """Dépendance : la personne doit avoir le droit `action` sur `module` (grille DRT)."""

    def check(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if not principal.can(module, action):
            raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
        return principal

    return check


# Connecté, même si le mot de passe provisoire n'a pas encore été changé.
AnySessionDep = Annotated[Principal, Depends(_any_session)]
# Mot de passe juste mais code de double authentification encore attendu (routes /auth/2fa).
PendingOkDep = Annotated[Principal, Depends(_pending_ok)]
# Connecté avec un mot de passe définitif : la règle par défaut de toutes les routes métier.
CurrentDep = Annotated[Principal, Depends(current_principal)]
# Super administrateur : seul à modifier les rôles et la grille des droits.
AdminDep = Annotated[Principal, Depends(_admin)]


def _auth_session(db: SessionDep) -> Session:
    """Routes de connexion : elles cherchent un compte par numéro, jeton ou appareil."""
    use_bypass(db)
    return db


# À déclarer APRÈS la personne connectée dans les paramètres d'une route.
AuthDb = Annotated[Session, Depends(_auth_session)]
