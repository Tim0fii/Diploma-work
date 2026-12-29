"""Service list with health (FR-04) and metric history per service (FR-05)."""

import asyncio
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from sentinel.api.deps import ResourcesDep, SessionDep, TimeRangeDep
from sentinel.clients.base import TelemetryError
from sentinel.db.models import Service, ServiceSource
from sentinel.telemetry.red import (
    Health,
    HealthVerdict,
    RedSnapshot,
    classify,
    current_red,
    discover_services,
    metric_history,
)
from sentinel.telemetry.registry import known_services, register_discovered, service_exists

router = APIRouter(prefix="/services", tags=["services"])


class HealthOut(BaseModel):
    status: Health
    reason: str


class ServiceOut(BaseModel):
    name: str
    source: ServiceSource
    language: str | None
    health: HealthOut
    rps: float | None
    error_ratio: float | None
    p95_ms: float | None


class ServiceMetricsOut(BaseModel):
    service: str
    step_s: int
    timestamps: list[datetime]
    series: dict[str, list[float | None]]


def _out(service: Service, red: RedSnapshot, verdict: HealthVerdict) -> ServiceOut:
    return ServiceOut(
        name=service.name,
        source=service.source,
        language=service.language,
        health=HealthOut(status=verdict.status, reason=verdict.reason),
        rps=red.rps,
        error_ratio=red.error_ratio,
        p95_ms=red.p95_ms,
    )


@router.get("")
async def list_services(resources: ResourcesDep, session: SessionDep) -> list[ServiceOut]:
    """Known services stay listed with status `unknown` while Prometheus is unavailable."""
    try:
        discovered, red = await asyncio.gather(
            discover_services(resources.prometheus), current_red(resources.prometheus)
        )
    except TelemetryError as error:
        verdict = HealthVerdict(Health.UNKNOWN, f"{error.backend} is unavailable")
        return [_out(s, RedSnapshot(), verdict) for s in await known_services(session)]
    services = await register_discovered(session, discovered)
    snapshots = [(service, red.get(service.name, RedSnapshot())) for service in services]
    return [_out(service, snap, classify(snap, resources.settings)) for service, snap in snapshots]


@router.get("/{name}/metrics")
async def service_metrics(
    name: str, time_range: TimeRangeDep, resources: ResourcesDep, session: SessionDep
) -> ServiceMetricsOut:
    if not await service_exists(session, name):
        # The registry is filled by the service list; a direct link may come first.
        discovered = await discover_services(resources.prometheus)
        if name not in {service.name for service in await register_discovered(session, discovered)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Service not found")
    history = await metric_history(resources.prometheus, name, time_range.start, time_range.end)
    return ServiceMetricsOut(
        service=name,
        step_s=history.step_s,
        timestamps=history.timestamps,
        series=history.series,
    )
