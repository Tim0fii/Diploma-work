"""Maps infrastructure failures to clear JSON errors instead of a generic 500 (NFR-03)."""

import structlog
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import InterfaceError, OperationalError

from sentinel.clients.base import TelemetryQueryError, TelemetryUnavailableError

log = structlog.get_logger(__name__)


async def _telemetry_unavailable(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, TelemetryUnavailableError)  # noqa: S101
    return JSONResponse(
        {"detail": f"{exc.backend} is unavailable ({exc.message})", "backend": exc.backend},
        status.HTTP_503_SERVICE_UNAVAILABLE,
    )


async def _telemetry_query(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, TelemetryQueryError)  # noqa: S101
    log.error("telemetry query failed", backend=exc.backend, error=exc.message)
    return JSONResponse(
        {"detail": f"{exc.backend} could not answer the query", "backend": exc.backend},
        status.HTTP_502_BAD_GATEWAY,
    )


async def _state_store(_: Request, exc: Exception) -> JSONResponse:
    log.error("database or Redis unavailable", error=repr(exc))
    return JSONResponse(
        {"detail": "The platform database is unavailable"}, status.HTTP_503_SERVICE_UNAVAILABLE
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TelemetryUnavailableError, _telemetry_unavailable)
    app.add_exception_handler(TelemetryQueryError, _telemetry_query)
    # asyncpg reports a refused connection as a plain ConnectionError.
    for error in (RedisError, OperationalError, InterfaceError, ConnectionError):
        app.add_exception_handler(error, _state_store)
