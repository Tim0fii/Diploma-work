"""Service list, health classification and metric history (FR-04, FR-05, NFR-03)."""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.config import Settings
from sentinel.db.models import Service, ServiceSource
from sentinel.telemetry.red import Health, RedSnapshot, classify
from tests.conftest import FakeBackends


def _target(name: str, language: str = "go", source: str = "lab") -> dict[str, str]:
    return {
        "service_name": name,
        "telemetry_sdk_language": language,
        "sentinel_source": source,
    }


@pytest.mark.parametrize(
    ("red", "status", "reason"),
    [
        (RedSnapshot(10, 0.0, 80, 5), Health.HEALTHY, "within limits"),
        (RedSnapshot(None, None, None, 5), Health.HEALTHY, "no requests"),
        (RedSnapshot(10, 0.049, 499, 5), Health.HEALTHY, "within limits"),
        (RedSnapshot(10, 0.40, 80, 5), Health.DEGRADED, "Error ratio 40.0% (limit 5%)"),
        (RedSnapshot(10, 0.0, 812, 5), Health.DEGRADED, "P95 latency 812 ms (limit 500 ms)"),
        (RedSnapshot(10, 0.1, 812, 5), Health.DEGRADED, "and p95 latency"),
        (RedSnapshot(10, 1.0, 80, 5), Health.DOWN, "100% of requests fail"),
        (RedSnapshot(10, 0.0, 80, 120), Health.DOWN, "No telemetry for 120 s"),
        (RedSnapshot(), Health.DOWN, "last 5 minutes"),
    ],
)
def test_health_always_has_a_reason(
    settings: Settings, red: RedSnapshot, status: Health, reason: str
) -> None:
    verdict = classify(red, settings)
    assert verdict.status is status
    assert reason in verdict.reason


async def test_service_list_merges_metrics_and_registry(
    viewer: AsyncClient, backends: FakeBackends, session: AsyncSession
) -> None:
    session.add(Service(name="old-service", source=ServiceSource.CONNECTED, language="java"))
    await session.commit()
    backends.on_promql(
        r"last_over_time\(target_info",
        (_target("payment"), 1),
        (_target("orders", "python"), 1),
        ({"service_name": "collector-self"}, 1),  # no sentinel_source: not a monitored service
        (_target("odd", source="elsewhere"), 1),
    )
    by_name = [({"service_name": "payment"}, 8.0), ({"service_name": "orders"}, 4.0)]
    backends.on_promql(r"^sum by .*_count\{http_response", ({"service_name": "payment"}, 2.0))
    backends.on_promql(r"^sum by .*_count\[", *by_name)
    backends.on_promql(r"histogram_quantile", ({"service_name": "orders"}, 0.75))
    backends.on_promql(r"timestamp", *[(labels, 3.0) for labels, _ in by_name])

    response = await viewer.get("/api/services")
    assert response.status_code == 200
    services = {s["name"]: s for s in response.json()}
    assert list(services) == ["old-service", "orders", "payment"]
    assert services["payment"]["error_ratio"] == 0.25
    assert services["payment"]["health"]["status"] == "degraded"
    assert services["orders"]["p95_ms"] == 750
    assert services["orders"]["error_ratio"] == 0
    assert services["orders"]["language"] == "python"
    assert services["old-service"]["health"]["status"] == "down"


async def test_changed_language_is_updated(
    viewer: AsyncClient, backends: FakeBackends, session: AsyncSession
) -> None:
    session.add(Service(name="payment", source=ServiceSource.LAB, language="python"))
    await session.commit()
    backends.on_promql(r"last_over_time\(target_info", (_target("payment", "go"), 1))
    for _ in range(2):
        assert (await viewer.get("/api/services")).json()[0]["language"] == "go"


async def test_service_list_survives_prometheus_outage(
    viewer: AsyncClient, session: AsyncSession
) -> None:
    session.add(Service(name="orders", source=ServiceSource.LAB, language="python"))
    await session.commit()
    response = await viewer.get("/api/services")
    assert response.status_code == 200
    assert response.json()[0]["health"] == {
        "status": "unknown",
        "reason": "Prometheus is unavailable",
    }


async def test_metric_history_is_aligned_and_keeps_gaps(
    viewer: AsyncClient, backends: FakeBackends, session: AsyncSession
) -> None:
    session.add(Service(name="orders", source=ServiceSource.LAB, language="python"))
    await session.commit()
    start = int(datetime(2027, 1, 26, 10, tzinfo=UTC).timestamp())

    def answer(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        assert (params["start"], params["step"]) == (str(start), "15")
        assert 'service_name="orders"' in params["query"]
        result = []
        if "histogram_quantile(0.95" in params["query"]:
            result = [{"metric": {}, "values": [[start, "12.5"], [start + 15, "NaN"]]}]
        return httpx.Response(200, json={"status": "success", "data": {"result": result}})

    backends.handlers["prometheus"] = answer
    response = await viewer.get(
        "/api/services/orders/metrics",
        params={"start": "2027-01-26T10:00:07Z", "end": "2027-01-26T10:00:30Z"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["timestamps"] == [
        "2027-01-26T10:00:00Z",
        "2027-01-26T10:00:15Z",
        "2027-01-26T10:00:30Z",
    ]
    assert body["series"]["p95_ms"] == [12.5, None, None]
    assert body["series"]["cpu_percent"] == [None, None, None]
    assert set(body["series"]) == {
        "rps", "error_ratio", "p50_ms", "p95_ms", "p99_ms", "cpu_percent", "memory_bytes",
    }  # fmt: skip


async def test_metric_history_of_a_service_nobody_listed_yet(
    viewer: AsyncClient, backends: FakeBackends
) -> None:
    backends.on_promql(r"last_over_time\(target_info", (_target("payment"), 1))
    assert (await viewer.get("/api/services/nope/metrics")).status_code == 404
    assert (await viewer.get("/api/services/payment/metrics")).status_code == 200


async def test_metric_history_errors(viewer: AsyncClient, session: AsyncSession) -> None:
    session.add(Service(name="orders", source=ServiceSource.LAB))
    await session.commit()
    response = await viewer.get("/api/services/orders/metrics")  # Prometheus not reachable
    assert response.status_code == 503
    assert response.json()["backend"] == "Prometheus"


@pytest.mark.parametrize(
    ("params", "problem"),
    [
        ({"start": "2027-01-26T10:00:00"}, "UTC offset"),
        ({"start": "2027-01-26T10:00:00Z", "end": "2027-01-26T09:00:00Z"}, "before end"),
        ({"start": "2027-01-01T00:00:00Z", "end": "2027-01-26T00:00:00Z"}, "limited to 7 days"),
    ],
)
async def test_invalid_time_ranges(
    viewer: AsyncClient, params: dict[str, str], problem: str
) -> None:
    response = await viewer.get("/api/logs", params=params)
    assert response.status_code == 422
    assert problem in response.json()["detail"]
