"""Configuration lue dans les variables d'environnement (préfixe HGM_).

Aucun secret n'a de valeur par défaut utilisable en production.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du dépôt : le fichier .env y est lu (apps/api/src/hgmubarak_api -> racine).
REPO_ROOT = Path(__file__).resolve().parents[4]


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HGM_", env_file=(REPO_ROOT / ".env", ".env"), extra="ignore"
    )

    environment: Environment = Environment.DEVELOPMENT
    log_level: LogLevel = LogLevel.INFO
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+psycopg://hgm:hgm@localhost:5432/hgm"),
    )
    secret_key: SecretStr = SecretStr("dev-only-change-me")
    cors_origins: list[str] = ["http://localhost:5173"]
    # Connexion (AUT) : déconnexion après inactivité, durée maximale d'une session.
    session_idle_minutes: int = Field(default=15, ge=1, le=240)
    session_max_hours: int = Field(default=12, ge=1, le=72)
    max_failed_attempts: int = Field(default=5, ge=3, le=10)
    # Double authentification obligatoire (administrateurs, auditeurs, plateforme).
    mfa_enforced: bool = True
    # Délai avant de pouvoir purger les traces d'un compte supprimé (jours).
    purge_after_days: int = Field(default=365, ge=1, le=3650)

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def cookie_secure(self) -> bool:
        """Cookies réservés au HTTPS hors développement et tests (http://localhost)."""
        return self.environment in (Environment.STAGING, Environment.PRODUCTION)

    @property
    def session_cookie(self) -> str:
        return "__Host-hgm_session" if self.cookie_secure else "hgm_session"

    @property
    def device_cookie(self) -> str:
        return "__Secure-hgm_device" if self.cookie_secure else "hgm_device"

    def check_production_safety(self) -> None:
        """Refuse de démarrer en production avec la clé de développement."""
        if self.is_production and self.secret_key.get_secret_value() == "dev-only-change-me":
            raise RuntimeError("HGM_SECRET_KEY doit être défini en production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
