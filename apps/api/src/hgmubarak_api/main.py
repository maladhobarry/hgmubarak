"""Point d'entrée de l'API."""

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from hgmubarak_api import (
    __version__,
    auth,
    caisses,
    clients,
    droits,
    entites,
    mfa,
    parametres,
    tenants,
    utilisateurs,
)
from hgmubarak_api.config import Settings, get_settings
from hgmubarak_api.i18n import FieldHTTPException, set_language, tr
from hgmubarak_api.logging import configure_logging, get_logger
from hgmubarak_api.rates import http_json

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}

# Protection CSRF (ADR 0007) : toute écriture doit porter cet en-tête. Un site tiers ne peut pas
# l'ajouter sans autorisation CORS, que seules les origines de HGM_CORS_ORIGINS reçoivent.
CLIENT_HEADER = "X-HGM-Client"
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.check_production_safety()
    configure_logging(settings.log_level.value, json_output=settings.is_production)
    log = get_logger("hgmubarak_api.http")

    app = FastAPI(
        title="HGMubarak API",
        version=__version__,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.fetch_rates = http_json  # remplacé dans les tests

    @app.exception_handler(FieldHTTPException)
    async def field_error_handler(_request: Request, exc: FieldHTTPException) -> JSONResponse:
        return JSONResponse({"detail": exc.detail, "field": exc.field}, status_code=exc.status_code)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT"],
        allow_headers=["Content-Type", "X-Request-ID", "Accept-Language", CLIENT_HEADER],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        lang = set_language(request.headers.get("Accept-Language"))
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        try:
            if request.method in WRITE_METHODS and not request.headers.get(CLIENT_HEADER):
                response: Response = JSONResponse({"detail": tr("client_refused")}, status_code=403)
            else:
                response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        log.info(
            "requete",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
            request_id=request_id,
        )
        response.headers["X-Request-ID"] = request_id
        response.headers["Content-Language"] = lang.value
        response.headers.update(SECURITY_HEADERS)
        return response

    app.include_router(auth.router)
    app.include_router(mfa.router)
    app.include_router(utilisateurs.router)
    app.include_router(droits.router)
    app.include_router(tenants.router)
    app.include_router(entites.router)
    app.include_router(parametres.router)
    app.include_router(caisses.router)
    app.include_router(clients.router)
    app.include_router(clients.persons)

    @app.get("/health", tags=["supervision"])
    def health() -> dict[str, str]:
        """Indique que l'API répond. Ne touche pas la base (sonde de vie)."""
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
