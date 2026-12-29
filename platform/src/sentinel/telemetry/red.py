"""Current RED values per service, health classification (FR-04) and metric history (FR-05)."""

import asyncio
import enum
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sentinel.clients.base import quote
from sentinel.clients.prometheus import PrometheusClient, Sample
from sentinel.config import Settings

# SDKs export every 10-60 s, so a shorter window would often contain fewer than two samples.
WINDOW = "2m"
_HTTP = "http_server_request_duration_seconds"
# target_info of an SDK-instrumented service (docker_stats creates target_info without a language).
_SDK_TARGET = 'target_info{telemetry_sdk_language!=""}'


class Health(enum.StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    UNKNOWN = "unknown"  # telemetry backend unavailable


@dataclass(frozen=True)
class DiscoveredService:
    name: str
    source: str
    language: str


@dataclass(frozen=True)
class RedSnapshot:
    rps: float | None = None
    error_ratio: float | None = None
    p95_ms: float | None = None
    silent_for_s: float | None = None  # None: nothing received within Prometheus' 5 min lookback


@dataclass(frozen=True)
class HealthVerdict:
    status: Health
    reason: str


async def discover_services(prometheus: PrometheusClient) -> list[DiscoveredService]:
    samples = await prometheus.query(
        "group by (service_name, sentinel_source, telemetry_sdk_language) "
        f"(last_over_time({_SDK_TARGET}[1h]))"
    )
    return [
        DiscoveredService(
            name=s.labels["service_name"],
            source=s.labels["sentinel_source"],
            language=s.labels["telemetry_sdk_language"],
        )
        for s in samples
        if s.labels.get("service_name") and s.labels.get("sentinel_source")
    ]


async def current_red(prometheus: PrometheusClient) -> dict[str, RedSnapshot]:
    """RED values of all services over the last two minutes, keyed by service name."""
    rps, errors, p95, silent = await asyncio.gather(
        prometheus.query(f"sum by (service_name) (rate({_HTTP}_count[{WINDOW}]))"),
        prometheus.query(
            "sum by (service_name) "
            f'(rate({_HTTP}_count{{http_response_status_code=~"5.."}}[{WINDOW}]))'
        ),
        prometheus.query(
            f"histogram_quantile(0.95, sum by (service_name, le) (rate({_HTTP}_bucket[{WINDOW}])))"
        ),
        prometheus.query(f"time() - max by (service_name) (timestamp({_SDK_TARGET}))"),
    )
    by_name = [_by_service(samples) for samples in (rps, errors, p95, silent)]
    return {name: _snapshot(name, *by_name) for name in set().union(*by_name)}


def _by_service(samples: Iterable[Sample]) -> dict[str, float]:
    return {s.labels["service_name"]: s.value for s in samples if "service_name" in s.labels}


def _snapshot(
    name: str,
    rps: dict[str, float],
    errors: dict[str, float],
    p95: dict[str, float],
    silent: dict[str, float],
) -> RedSnapshot:
    rate = rps.get(name)
    return RedSnapshot(
        rps=rate,
        error_ratio=errors.get(name, 0.0) / rate if rate else None,
        p95_ms=p95[name] * 1000 if name in p95 else None,
        silent_for_s=max(0.0, silent[name]) if name in silent else None,
    )


def classify(red: RedSnapshot, settings: Settings) -> HealthVerdict:
    """Health with a human-readable reason. The most serious finding wins."""
    if red.silent_for_s is None:
        return HealthVerdict(Health.DOWN, "No telemetry received in the last 5 minutes")
    if red.silent_for_s > settings.health_silent_after_s:
        return HealthVerdict(
            Health.DOWN,
            f"No telemetry for {red.silent_for_s:.0f} s "
            f"(limit {settings.health_silent_after_s:.0f} s)",
        )
    errors = red.error_ratio or 0.0
    if errors >= settings.health_down_error_ratio:
        return HealthVerdict(Health.DOWN, f"{errors:.0%} of requests fail with HTTP 5xx")
    findings = []
    if errors >= settings.health_error_ratio:
        findings.append(f"error ratio {errors:.1%} (limit {settings.health_error_ratio:.0%})")
    if red.p95_ms is not None and red.p95_ms >= settings.health_p95_ms:
        findings.append(f"p95 latency {red.p95_ms:.0f} ms (limit {settings.health_p95_ms:.0f} ms)")
    if findings:
        reason = " and ".join(findings)
        return HealthVerdict(Health.DEGRADED, reason[0].upper() + reason[1:])
    if not red.rps:
        return HealthVerdict(Health.HEALTHY, "Reporting telemetry, no requests right now")
    return HealthVerdict(Health.HEALTHY, "Error ratio and p95 latency are within limits")


# ----------------------------------------------------------------- history ----
_MAX_POINTS = 240
_MIN_STEP_S = 15


@dataclass(frozen=True)
class MetricHistory:
    timestamps: list[datetime]
    step_s: int
    series: dict[str, list[float | None]]  # aligned with timestamps; None = no data


def _history_queries(service: str, step_s: int) -> dict[str, str]:
    name = quote(service)
    window = f"{max(120, step_s)}s"
    total = f"sum(rate({_HTTP}_count{{service_name={name}}}[{window}]))"
    failed = (
        f"sum(rate({_HTTP}_count"
        f'{{service_name={name}, http_response_status_code=~"5.."}}[{window}]))'
    )
    buckets = f"sum by (le) (rate({_HTTP}_bucket{{service_name={name}}}[{window}]))"
    return {
        "rps": total,
        "error_ratio": f"({failed} or vector(0)) / ({total} > 0)",
        "p50_ms": f"1000 * histogram_quantile(0.5, {buckets})",
        "p95_ms": f"1000 * histogram_quantile(0.95, {buckets})",
        "p99_ms": f"1000 * histogram_quantile(0.99, {buckets})",
        # Percent of one CPU core, as in `docker stats`. Containers only exist for lab services.
        "cpu_percent": f"sum(container_cpu_utilization_ratio{{service_name={name}}})",
        "memory_bytes": f"sum(container_memory_usage_total_bytes{{service_name={name}}})",
    }


async def metric_history(
    prometheus: PrometheusClient, service: str, start: datetime, end: datetime
) -> MetricHistory:
    span_s = (end - start).total_seconds()
    step_s = max(_MIN_STEP_S, _MIN_STEP_S * round(span_s / _MAX_POINTS / _MIN_STEP_S))
    # Align to the step, so a refreshed chart shows the same points, not slightly shifted ones.
    first = int(start.timestamp()) // step_s * step_s
    last = int(end.timestamp()) // step_s * step_s
    aligned_start = datetime.fromtimestamp(first, UTC)
    aligned_end = datetime.fromtimestamp(last, UTC)

    queries = _history_queries(service, step_s)
    results = await asyncio.gather(
        *(
            prometheus.query_range(query, aligned_start, aligned_end, step_s)
            for query in queries.values()
        )
    )
    grid = range(first, last + 1, step_s)
    return MetricHistory(
        timestamps=[aligned_start + timedelta(seconds=ts - first) for ts in grid],
        step_s=step_s,
        series={
            key: [result[0].points.get(ts) if result else None for ts in grid]
            for key, result in zip(queries, results, strict=True)
        },
    )
