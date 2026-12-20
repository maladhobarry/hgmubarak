"""Dépendances communes des routes : base, adresse du client, utilisateur connecté."""

import ipaddress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.config import Settings
from hgmubarak_api.db import get_session
from hgmubarak_api.models.user import UserRole, UserSession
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
    """La personne connectée et sa session."""

    session: UserSession

    @property
    def user_id(self) -> str:
        return str(self.session.user_id)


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
    if principal.session.user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    return principal


# Connecté, même si le mot de passe provisoire n'a pas encore été changé.
AnySessionDep = Annotated[Principal, Depends(_any_session)]
# Connecté avec un mot de passe définitif : la règle par défaut de toutes les routes métier.
CurrentDep = Annotated[Principal, Depends(_current)]
# Administrateur. Remplacé par la grille des droits avec le module DRT.
AdminDep = Annotated[Principal, Depends(_admin)]
