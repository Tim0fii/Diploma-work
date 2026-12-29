"""Logs, traces, dependency graph and client resilience (FR-06..FR-08, NFR-03)."""

import base64
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from sentinel.clients.loki import build_logql
from sentinel.clients.tempo import build_traceql
from tests.conftest import FakeBackends

TRACE_ID = "0857e7a0053c90e4c6e96a1962d2d7cc"


# -------------------------------------------------------------------- logs ----
def test_logql_escapes_user_input() -> None:
    assert build_logql() == '{service_name=~".+"}'
    assert (
        build_logql(service='a"} | x', level="error", text='50% "off" (now)\\', trace_id="ab")
        == r'{service_name="a\"} | x"} |~ "(?i)50%\\ \"off\"\\ \\(now\\)\\\\"'
        ' | detected_level="error" | trace_id="ab"'
    )


def _loki(lines: list[tuple[int, str]]) -> httpx.Response:
    stream = {
        "service_name": "orders",
        "detected_level": "info",
        "trace_id": TRACE_ID,
        "span_id": "9b59501ce3de5e87",
        "scope_name": "order",
        "flags": "1",
    }
    values = [[str(ts), line] for ts, line in lines]
    return httpx.Response(200, json={"data": {"result": [{"stream": stream, "values": values}]}})


async def test_logs_are_newest_first_with_trace_link(
    viewer: AsyncClient, backends: FakeBackends
) -> None:
    base = 1798548227958336000
    backends.handlers["loki"] = lambda _: _loki([(base, "first"), (base + 5, "second")])
    body = (await viewer.get("/api/logs", params={"service": "orders", "text": "x"})).json()
    assert [e["message"] for e in body["entries"]] == ["second", "first"]
    assert body["entries"][0]["trace_id"] == TRACE_ID
    assert body["entries"][0]["attributes"] == {"scope_name": "order"}
    assert body["next_before"] is None
    assert backends.requests[-1].url.params["direction"] == "backward"


async def test_log_pages_do_not_lose_entries_with_equal_timestamps(
    viewer: AsyncClient, backends: FakeBackends
) -> None:
    base = 1798548227000000000
    stored = [(base + 2, "d"), (base + 1, "c"), (base + 1, "b"), (base, "a")]

    def loki(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        matching = [line for line in stored if line[0] < int(params["end"])]
        return _loki(matching[: int(params["limit"])])

    backends.handlers["loki"] = loki
    seen: list[str] = []
    params = {"limit": "2", "end": "2026-12-29T13:00:00Z", "start": "2026-12-29T12:00:00Z"}
    params["before"] = str(base + 10)
    for _ in range(5):
        body = (await viewer.get("/api/logs", params=params)).json()
        seen += [e["message"] for e in body["entries"]]
        if body["next_before"] is None:
            break
        params["before"] = body["next_before"]
    assert sorted(seen) == ["a", "b", "c", "d"]  # nothing lost, nothing twice


# ------------------------------------------------------------------ traces ----
def test_traceql() -> None:
    assert build_traceql() == "{} with (most_recent=true)"
    assert build_traceql(service="orders", min_duration_ms=250, errors_only=True) == (
        '{resource.service.name="orders" && status=error && trace:duration >= 250ms}'
        " with (most_recent=true)"
    )


async def test_trace_search(viewer: AsyncClient, backends: FakeBackends) -> None:
    def item(trace_id: str, start: int, errors: int) -> dict[str, Any]:
        stats: dict[str, Any] = {"orders": {"spanCount": 5}, "gateway": {"spanCount": 7}}
        if errors:
            stats["orders"]["errorCount"] = errors
        return {
            "traceID": trace_id,
            "rootServiceName": "gateway",
            "rootTraceName": "POST /api/checkout",
            "startTimeUnixNano": str(start),
            "durationMs": 52,
            "serviceStats": stats,
        }

    traces = [
        item(TRACE_ID.lstrip("0"), 1798548191947000000, 0),
        item("f" * 32, 1798548193697000000, 2),
    ]
    backends.handlers["tempo"] = lambda _: httpx.Response(200, json={"traces": traces})
    body = (await viewer.get("/api/traces", params={"errors_only": True})).json()
    assert [t["trace_id"] for t in body] == ["f" * 32, TRACE_ID]  # newest first, zeros restored
    assert body[0]["span_count"] == 12
    assert body[0]["error_count"] == 2
    assert body[1]["services"] == ["gateway", "orders"]
    assert "status=error" in backends.requests[-1].url.params["q"]


def _b64(hex_id: str) -> str:
    return base64.b64encode(bytes.fromhex(hex_id)).decode()


async def test_trace_details(viewer: AsyncClient, backends: FakeBackends) -> None:
    start = 1798548193697000000
    root = {
        "spanId": _b64("246eb0a102f50eb9"),
        "name": "POST /api/checkout",
        "kind": "SPAN_KIND_SERVER",
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(start + 52_000_000),
        "attributes": [
            {"key": "http.response.status_code", "value": {"intValue": "200"}},
            {"key": "flag", "value": {"boolValue": True}},
            {"key": "args", "value": {"arrayValue": {"values": [{"stringValue": "a"}]}}},
            {"key": "empty", "value": {}},
        ],
        "status": {},
    }
    child = {
        "spanId": _b64("fadf33df15dc93f8"),
        "parentSpanId": root["spanId"],
        "name": "INSERT",
        "kind": "SPAN_KIND_CLIENT",
        "startTimeUnixNano": str(start + 10_000_000),
        "endTimeUnixNano": str(start + 12_500_000),
        "status": {"code": "STATUS_CODE_ERROR", "message": "deadlock"},
        "events": [{"name": "exception", "timeUnixNano": str(start + 12_000_000)}],
    }

    def resource(name: str, span: dict[str, Any]) -> dict[str, Any]:
        attributes = [{"key": "service.name", "value": {"stringValue": name}}]
        return {"resource": {"attributes": attributes}, "scopeSpans": [{"spans": [span]}]}

    trace = {"resourceSpans": [resource("orders", child), resource("gateway", root)]}
    backends.handlers["tempo"] = lambda _: httpx.Response(200, json={"trace": trace})
    body = (await viewer.get(f"/api/traces/{TRACE_ID}")).json()

    assert body["duration_ms"] == 52
    first, second = body["spans"]
    assert (first["service"], first["parent_id"], first["kind"]) == ("gateway", None, "server")
    assert first["attributes"] == {
        "http.response.status_code": 200,
        "flag": True,
        "args": ["a"],
        "empty": None,
    }
    assert second["parent_id"] == first["span_id"] == "246eb0a102f50eb9"
    assert (second["offset_ms"], second["duration_ms"]) == (10, 2.5)
    assert (second["is_error"], second["status_message"]) == (True, "deadlock")
    assert second["events"][0]["offset_ms"] == 12


async def test_unknown_trace_is_404(viewer: AsyncClient, backends: FakeBackends) -> None:
    # Tempo answers 200 with an empty trace.
    backends.handlers["tempo"] = lambda _: httpx.Response(200, json={"trace": {}, "metrics": {}})
    assert (await viewer.get(f"/api/traces/{TRACE_ID}")).status_code == 404
    assert (await viewer.get("/api/traces/not-hex")).status_code == 422


# ------------------------------------------------------------------- graph ----
async def test_dependency_graph(viewer: AsyncClient, backends: FakeBackends) -> None:
    def edge(client: str, server: str, **labels: str) -> dict[str, str]:
        return {"client": client, "server": server, **labels}

    backends.on_promql(
        r"last_over_time",
        (edge("user", "gateway", connection_type="virtual_node", server_sentinel_source="lab"), 1),
        (edge("orders", "mail", connection_type="virtual_node", client_sentinel_source="lab"), 1),
        (edge("gateway", "orders"), 1),
        (edge("gateway", "payment"), 1),
        (edge("orders", "shop-db", connection_type="database"), 1),
        (edge("orders", "legacy"), 1),
        ({"client": "broken"}, 1),
    )
    backends.on_promql(r"request_failed_total", (edge("gateway", "payment"), 2.0))
    backends.on_promql(
        r"request_total\[2m",
        (edge("user", "gateway"), 8),
        (edge("gateway", "orders"), 8),
        (edge("gateway", "payment"), 4),
        (edge("orders", "shop-db"), 20),
    )
    backends.on_promql(
        r"client_seconds",
        (edge("orders", "shop-db"), 640),
        (edge("gateway", "orders"), 90),
        (edge("user", "gateway"), 0.95),  # Tempo records 0 s for a client without a span
    )
    backends.on_promql(
        r"server_seconds", (edge("orders", "shop-db"), 3), (edge("user", "gateway"), 95)
    )
    backends.on_promql(r"timestamp\(target_info", ({"service_name": "gateway"}, 2.0))

    body = (await viewer.get("/api/graph")).json()
    nodes = {n["name"]: n for n in body["nodes"]}
    assert {name: n["kind"] for name, n in nodes.items()} == {
        "user": "external",
        "gateway": "service",
        "orders": "service",
        "payment": "service",
        "legacy": "service",
        "mail": "external",
        "shop-db": "database",
    }
    assert nodes["gateway"]["health"]["status"] == "healthy"
    assert nodes["orders"]["health"]["status"] == "down"
    assert nodes["shop-db"]["health"] is None

    edges = {(e["source"], e["target"]): e for e in body["edges"]}
    assert edges["gateway", "payment"]["state"] == "error"
    assert "50.0% of calls fail" in edges["gateway", "payment"]["reason"]
    # The client side sees the slow network, the server side does not.
    assert edges["orders", "shop-db"]["state"] == "slow"
    assert edges["orders", "shop-db"]["p95_ms"] == 640
    assert edges["user", "gateway"]["p95_ms"] == 95
    assert edges["gateway", "orders"]["state"] == "ok"
    assert edges["orders", "legacy"]["state"] == "idle"


# -------------------------------------------------------------- resilience ----
async def test_transient_errors_are_retried(viewer: AsyncClient, backends: FakeBackends) -> None:
    answers = [httpx.Response(503), httpx.Response(200, json={"traces": []})]
    backends.handlers["tempo"] = lambda _: answers.pop(0)
    response = await viewer.get("/api/traces")
    assert (response.status_code, response.json()) == (200, [])


async def test_unreachable_backend_is_503_after_three_attempts(
    viewer: AsyncClient, backends: FakeBackends
) -> None:
    response = await viewer.get("/api/logs")
    assert response.status_code == 503
    assert response.json()["backend"] == "Loki"
    assert "Loki is unavailable" in response.json()["detail"]
    assert len(backends.requests) == 3


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(400, text="parse error"),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"unexpected": 1}),
    ],
)
async def test_rejected_query_is_502_without_retry(
    viewer: AsyncClient, backends: FakeBackends, answer: httpx.Response
) -> None:
    backends.handlers["loki"] = lambda _: answer
    response = await viewer.get("/api/logs")
    assert response.status_code == 502
    assert response.json()["detail"] == "Loki could not answer the query"
    assert len(backends.requests) == 1


async def test_slow_backend_hits_the_total_time_budget(
    viewer: AsyncClient, backends: FakeBackends, app: Any
) -> None:
    import asyncio
    import dataclasses

    from sentinel.clients.tempo import TempoClient

    async def slow(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    async with httpx.AsyncClient(
        base_url="http://tempo", transport=httpx.MockTransport(slow)
    ) as http:
        app.state.resources = dataclasses.replace(
            app.state.resources, tempo=TempoClient(http, 0.05)
        )
        response = await viewer.get("/api/traces")
    assert response.status_code == 503
    assert "timed out" in response.json()["detail"]
