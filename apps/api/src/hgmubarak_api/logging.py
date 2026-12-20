"""Journaux techniques structurés en JSON.

Règle : aucun mot de passe, PIN, jeton ni secret ne doit apparaître dans un journal.
Les clés sensibles sont masquées automatiquement, même si un appel les transmet par erreur.
"""

import logging
from collections.abc import MutableMapping
from typing import Any

import structlog

SENSITIVE_KEYS = frozenset(
    {"password", "mot_de_passe", "pin", "token", "secret", "authorization", "cookie", "otp"}
)
MASK = "***"


def redact_sensitive(
    _logger: Any, _method: str, event: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Remplace la valeur de toute clé sensible, à tous les niveaux d'imbrication."""
    for key, value in list(event.items()):
        if any(word in key.lower() for word in SENSITIVE_KEYS):
            event[key] = MASK
        elif isinstance(value, dict):
            event[key] = dict(redact_sensitive(None, "", dict(value)))
    return event


def configure_logging(level: str = "info", *, json_output: bool = True) -> None:
    numeric_level = logging.getLevelNamesMapping()[level.upper()]
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_sensitive,
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.typing.FilteringBoundLogger:
    logger: structlog.typing.FilteringBoundLogger = structlog.get_logger(name)
    return logger
