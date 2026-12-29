"""OTLP/HTTP gateway for connected applications (operating mode 3, ADR-0007).

Checks the API key, then forwards the unchanged OTLP body to the collector's authenticated receiver.
Client setup: ``OTEL_EXPORTER_OTLP_ENDPOINT=<platform>/api/ingest`` and
``OTEL_EXPORTER_OTLP_HEADERS=Authorization=Bearer <key>``.
"""

from datetime import timedelta
from enum import StrEnum
from typing import Annotated

import httpx
import structlog
from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from sqlalchemy import or_, select, update

from sentinel.api.deps import ResourcesDep, SessionDep
from sentinel.auth.api_keys import hash_key
from sentinel.db.models import ApiKey, utcnow

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/ingest", tags=["ingest"])

MAX_BODY_BYTES = 8 * 1024 * 1024
SCOPE_HEADER = "x-sentinel-service-scope"  # the collector overwrites service.name with it


class Signal(StrEnum):
    TRACES = "traces"
    METRICS = "metrics"
    LOGS = "logs"


@router.post("/v1/{signal}")
async def ingest(
    signal: Signal,
    request: Request,
    session: SessionDep,
    resources: ResourcesDep,
    authorization: Annotated[str, Header()] = "",
) -> Response:
    scheme, _, key = authorization.partition(" ")
    record = None
    if scheme.lower() == "bearer" and key:
        record = await session.scalar(
            select(ApiKey).where(ApiKey.key_hash == hash_key(key), ApiKey.revoked_at.is_(None))
        )
    if record is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown or revoked API key")

    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "OTLP payload too large")

    now = utcnow()
    stale = or_(ApiKey.last_used_at.is_(None), ApiKey.last_used_at < now - timedelta(minutes=1))
    await session.execute(
        update(ApiKey).where(ApiKey.id == record.id, stale).values(last_used_at=now)
    )
    await session.commit()

    headers = {
        name: value
        for name in ("content-type", "content-encoding")
        if (value := request.headers.get(name))
    }
    headers["authorization"] = f"Bearer {resources.settings.otlp_token.get_secret_value()}"
    if record.service_scope:
        headers[SCOPE_HEADER] = record.service_scope
    try:
        upstream = await resources.collector.post(
            f"/v1/{signal}", content=bytes(body), headers=headers
        )
    except httpx.TransportError as error:
        log.warning("collector unavailable", error=repr(error))
        # 503 is retryable for OTLP exporters, so no telemetry is lost during a short outage.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Telemetry collector is unavailable"
        ) from error
    if upstream.status_code in (401, 403):
        # Our own token is wrong; the client's key was fine and must not be blamed.
        log.error("collector rejected SENTINEL_OTLP_TOKEN")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Telemetry collector refused the platform")
    return Response(
        upstream.content, upstream.status_code, media_type=upstream.headers.get("content-type")
    )
