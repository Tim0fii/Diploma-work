# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""End-to-end telemetry smoke test for the lab stack (Phase 1 "done when" criteria).

Run from the repo root once core + lab are up:
    uv run infra/scripts/smoke_telemetry.py

Checks, each printed with a human-readable explanation:
  1. One checkout through api-gateway produces ONE trace in Tempo that spans all four services
     and at least three SDK languages (nodejs, python, go).
  2. Loki holds log records carrying that same trace_id from every service.
  3. Tempo's metrics-generator remote-writes service-graph edges (traces_service_graph_request_total)
     to Prometheus, including api-gateway -> order-service and the shop-db database edge.
  4. All four services export the same stable HTTP server metric (http_server_request_duration_seconds).
  5. The collector's docker_stats receiver reports container metrics labelled with the service name.
Exit code 0 when everything passes, 1 otherwise.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080")
TEMPO = os.environ.get("TEMPO_URL", "http://localhost:3200")
LOKI = os.environ.get("LOKI_URL", "http://localhost:3100")
PROMETHEUS = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")

SERVICES = {"api-gateway", "order-service", "inventory-service", "payment-service"}
CHECKOUT = {"items": [{"product_id": 1, "quantity": 1}, {"product_id": 2, "quantity": 2}]}


def http(method: str, url: str, body: Any = None) -> tuple[int, dict[str, str], Any]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("content-type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read()
            return (
                response.status,
                dict(response.headers),
                json.loads(raw) if raw else None,
            )
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), None


def get_json(base: str, path: str, params: dict[str, str] | None = None) -> Any:
    query = f"?{urllib.parse.urlencode(params)}" if params else ""
    status, _, body = http("GET", f"{base}{path}{query}")
    return body if status == 200 else None


def poll[T](what: str, attempt: Callable[[], T | None], timeout_s: float, every_s: float = 3) -> T:
    """Retry `attempt` until it returns a truthy value; telemetry is batched and arrives seconds later."""
    deadline = time.monotonic() + timeout_s
    while True:
        result = attempt()
        if result:
            return result
        if time.monotonic() > deadline:
            raise TimeoutError(f"{what}: not satisfied within {timeout_s:.0f}s")
        time.sleep(every_s)


def walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def resource_attributes(trace: Any) -> list[dict[str, str]]:
    """Every resource in a Tempo trace (OTLP JSON) as a flat {key: value} dict."""
    resources = []
    for node in walk(trace):
        resource = node.get("resource")
        if isinstance(resource, dict) and isinstance(resource.get("attributes"), list):
            resources.append(
                {
                    a["key"]: next(iter(a.get("value", {}).values()), "")
                    for a in resource["attributes"]
                    if isinstance(a, dict) and "key" in a
                }
            )
    return resources


def prom_vector(query: str) -> list[dict[str, Any]]:
    body = get_json(PROMETHEUS, "/api/v1/query", {"query": query})
    return body["data"]["result"] if body and body.get("status") == "success" else []


# ------------------------------------------------------------------ checks ----
def send_checkout() -> str:
    def attempt() -> str | None:
        status, headers, body = http("POST", f"{GATEWAY}/api/checkout", CHECKOUT)
        trace_id = {k.lower(): v for k, v in headers.items()}.get("x-trace-id")
        return trace_id if status == 200 and trace_id and body else None

    trace_id = poll("checkout through api-gateway returns 200 with x-trace-id", attempt, 120, 5)
    print(f"  checkout ok, trace_id={trace_id}")
    return trace_id


def check_trace(trace_id: str) -> str:
    def attempt() -> tuple[set[str], set[str]] | None:
        trace = get_json(TEMPO, f"/api/v2/traces/{trace_id}")
        if not trace:
            return None
        resources = resource_attributes(trace)
        services = {r.get("service.name", "") for r in resources}
        languages = {r.get("telemetry.sdk.language", "") for r in resources} - {""}
        return (
            (services, languages) if services.issuperset(SERVICES) and len(languages) >= 3 else None
        )

    services, languages = poll("Tempo trace with all four services", attempt, 90)
    return (
        f"trace {trace_id} contains spans from {sorted(services & SERVICES)} "
        f"written in {sorted(languages)}: context propagated across languages"
    )


def check_logs(trace_id: str) -> str:
    start_ns = str(time.time_ns() - 15 * 60 * 10**9)

    def attempt() -> set[str] | None:
        body = get_json(
            LOKI,
            "/loki/api/v1/query_range",
            {
                "query": f'{{service_namespace="shop"}} | trace_id="{trace_id}"',
                "start": start_ns,
                "limit": "200",
            },
        )
        if not body:
            return None
        found = {s["stream"].get("service_name", "") for s in body["data"]["result"]}
        return found if found.issuperset(SERVICES) else None

    found = poll("Loki logs with the same trace_id from all services", attempt, 90)
    return f"Loki has log records with trace_id={trace_id} from {sorted(found & SERVICES)}"


def check_service_graph() -> str:
    wanted = {
        ("api-gateway", "order-service"),
        ("api-gateway", "payment-service"),
        ("order-service", "inventory-service"),
        ("inventory-service", "shop-db"),
    }

    def attempt() -> set[tuple[str, str]] | None:
        # Edges are completed after the generator's wait (10 s) and collected every 15 s: keep traffic flowing.
        http("POST", f"{GATEWAY}/api/checkout", CHECKOUT)
        series = prom_vector("sum by (client, server) (traces_service_graph_request_total)")
        edges = {(s["metric"].get("client", ""), s["metric"].get("server", "")) for s in series}
        return edges if wanted <= edges else None

    edges = poll("traces_service_graph_request_total edges in Prometheus", attempt, 180, 5)
    shown = ", ".join(f"{c}->{s}" for c, s in sorted(edges & wanted))
    return f"Tempo metrics-generator wrote service-graph edges to Prometheus: {shown}"


def check_http_metrics() -> str:
    def attempt() -> set[str] | None:
        series = prom_vector("count by (service_name) (http_server_request_duration_seconds_count)")
        found = {s["metric"].get("service_name", "") for s in series}
        return found if found.issuperset(SERVICES) else None

    found = poll("http_server_request_duration_seconds from every service", attempt, 60)
    return f"stable HTTP semconv metric http_server_request_duration_seconds exported by {sorted(found & SERVICES)}"


def check_container_metrics() -> str:
    def attempt() -> set[str] | None:
        series = prom_vector("count by (service_name) (container_memory_usage_total_bytes)")
        found = {s["metric"].get("service_name", "") for s in series}
        return found if SERVICES | {"shop-db"} <= found else None

    found = poll("docker_stats container metrics per service", attempt, 60)
    return (
        f"docker_stats reports container metrics for {len(found)} containers incl. all lab services"
    )


def main() -> int:
    print(f"Sentinel telemetry smoke test (gateway {GATEWAY})")
    failures = 0
    try:
        trace_id = send_checkout()
    except TimeoutError as error:
        print(f"FAIL {error}")
        return 1
    checks: list[tuple[str, Callable[[], str]]] = [
        ("one trace across three languages", lambda: check_trace(trace_id)),
        ("logs share the trace_id", lambda: check_logs(trace_id)),
        ("service graph in Prometheus", check_service_graph),
        ("HTTP server metrics", check_http_metrics),
        ("container metrics", check_container_metrics),
    ]
    for name, check in checks:
        try:
            print(f"PASS {name}: {check()}")
        except TimeoutError as error:
            failures += 1
            print(f"FAIL {name}: {error}")
    print("all checks passed" if failures == 0 else f"{failures} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
