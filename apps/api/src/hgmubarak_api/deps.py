"""Dépendances communes des routes : base, adresse du client, utilisateur connecté."""

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.config import Settings
from hgmubarak_api.db import get_session
from hgmubarak_api.models.user import User, UserSession
from hgmubarak_api.permissions import Action, Module
from hgmubarak_api.security import token_digest


def app_settings(request: Request) -> Settings:
    """Réglages de l'application en cours (ceux passés à create_app, y compris en test)."""
    settings: Settings = request.app.state.settings
    return settings


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(app_settings)]

NOT_LOGGED_IN = "Vous n'êtes pas connecté. Connectez-vous pour continuer."
EXPIRED = "Votre session a expiré. Reconnectez-vous."
MUST_CHANGE = "Choisissez d'abord votre nouveau mot de passe."
FORBIDDEN = "Vous n'avez pas le droit de faire cette action."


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
        return self.user.role.is_admin

    def can(self, module: Module, action: Action) -> bool:
        return self.user.role.allows(module, action)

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
        return self.user.role.include_children and code.startswith(scope + "-")


def load_session(request: Request, db: Session, settings: Settings) -> UserSession:
    """Session valide du cookie, sinon 401. Prolonge la session (inactivité) à chaque appel."""
    token = request.cookies.get(settings.session_cookie)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN)
    found = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_digest(token), UserSession.revoked_at.is_(None)
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN)
    now = utcnow()
    idle_limit = found.last_seen_at + timedelta(minutes=settings.session_idle_minutes)
    user = found.user
    if now > found.expires_at or now > idle_limit or not user.is_active or user.locked_at:
        found.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, EXPIRED)
    found.last_seen_at = now
    db.commit()
    return found


def _any_session(request: Request, db: SessionDep, settings: SettingsDep) -> Principal:
    return Principal(load_session(request, db, settings))


def _current(principal: Annotated[Principal, Depends(_any_session)]) -> Principal:
    if principal.session.user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, MUST_CHANGE)
    return principal


def _admin(principal: Annotated[Principal, Depends(_current)]) -> Principal:
    if not principal.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    return principal


def require(module: Module, action: Action) -> Callable[[Principal], Principal]:
    """Dépendance : la personne doit avoir le droit `action` sur `module` (grille DRT)."""

    def check(principal: Annotated[Principal, Depends(_current)]) -> Principal:
        if not principal.can(module, action):
            raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN)
        return principal

    return check


# Connecté, même si le mot de passe provisoire n'a pas encore été changé.
AnySessionDep = Annotated[Principal, Depends(_any_session)]
# Connecté avec un mot de passe définitif : la règle par défaut de toutes les routes métier.
CurrentDep = Annotated[Principal, Depends(_current)]
# Super administrateur : seul à modifier les rôles et la grille des droits.
AdminDep = Annotated[Principal, Depends(_admin)]
