# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
"""End-to-end smoke test of the platform API on live telemetry (Phase 2 "done when" criteria).

Run from the repo root once core + lab are up:
    uv run infra/scripts/smoke_platform.py

Covers login and roles (FR-01..FR-03), service health (FR-04), metric history (FR-05), logs (FR-06), traces
(FR-07), the dependency graph (FR-08) and telemetry of a connected application sent with an API key.
It leaves one revoked API key named "smoke test" behind. Exit code 0 when everything passes.
"""

import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

API = os.environ.get("API_URL", "http://localhost:8000")
GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080")
EMAIL = os.environ.get("SENTINEL_ADMIN_EMAIL", "admin@example.com")
PASSWORD = os.environ.get("SENTINEL_ADMIN_PASSWORD", "change-me-admin")

SERVICES = {"api-gateway", "order-service", "inventory-service", "payment-service"}
EDGES = {
    ("user", "api-gateway"),
    ("api-gateway", "order-service"),
    ("api-gateway", "payment-service"),
    ("order-service", "inventory-service"),
    ("order-service", "shop-db"),
    ("inventory-service", "shop-db"),
}
SCOPE = "smoke-partner"


class Failed(Exception):
    pass


def call(method: str, url: str, body: Any = None, token: str = "") -> tuple[int, Any]:
    request = urllib.request.Request(url, method=method)
    if body is not None:
        request.data = json.dumps(body).encode()
        request.add_header("content-type", "application/json")
    if token:
        request.add_header("authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        return error.code, None


def expect(condition: object, message: str) -> None:
    if not condition:
        raise Failed(message)


class Api:
    def __init__(self) -> None:
        status, body = call("POST", f"{API}/api/auth/login", {"email": EMAIL, "password": PASSWORD})
        expect(status == 200, f"login as {EMAIL} returned HTTP {status}")
        self.token: str = body["access_token"]

    def get(self, path: str, **params: object) -> Any:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        status, body = call("GET", f"{API}/api/{path}{query}", token=self.token)
        expect(status == 200, f"GET /api/{path} returned HTTP {status}")
        return body


def poll[T](attempt: Callable[[], T | None], problem: str, timeout_s: float = 90) -> T:
    """Telemetry is batched and arrives seconds later; keep a little traffic flowing meanwhile."""
    deadline = time.monotonic() + timeout_s
    while True:
        checkout()
        if result := attempt():
            return result
        expect(time.monotonic() < deadline, f"{problem} (waited {timeout_s:.0f} s)")
        time.sleep(3)


def checkout() -> None:
    call("POST", f"{GATEWAY}/api/checkout", {"items": [{"product_id": 1, "quantity": 1}]})


def check_auth(_: Api) -> str:
    expect(call("GET", f"{API}/api/services")[0] == 401, "anonymous access was not rejected")
    status, _body = call("POST", f"{API}/api/auth/login", {"email": EMAIL, "password": "wrong"})
    expect(status == 401, f"a wrong password returned HTTP {status}")
    return "admin can log in, wrong password and anonymous access are rejected"


def check_services(api: Api) -> str:
    def attempt() -> dict[str, Any] | None:
        found = {s["name"]: s for s in api.get("services") if s["name"] in SERVICES}
        ready = len(found) == 4 and all(s["rps"] and s["p95_ms"] for s in found.values())
        return found if ready else None

    found = poll(attempt, "not all four lab services report RED metrics")
    return ", ".join(f"{n}: {s['health']['status']} ({s['language']})" for n, s in found.items())


def check_metrics(api: Api) -> str:
    wanted = ("rps", "error_ratio", "p50_ms", "p95_ms", "p99_ms", "cpu_percent", "memory_bytes")

    def attempt() -> dict[str, Any] | None:
        series: dict[str, Any] = api.get("services/order-service/metrics")["series"]
        complete = all(any(v is not None for v in series[key]) for key in wanted)
        return series if complete else None

    poll(attempt, "order-service has an empty chart")
    return f"order-service has data for {', '.join(wanted)}"


def check_logs_and_trace(api: Api) -> str:
    def attempt() -> str | None:
        # Lines a few seconds old: the trace of the very newest ones is not stored completely yet.
        settled = datetime.now(UTC) - timedelta(seconds=20)
        entries = api.get(
            "logs", service="order-service", text="ORDER", level="info", end=settled.isoformat()
        )["entries"]
        for entry in entries[:5]:
            status, trace = call("GET", f"{API}/api/traces/{entry['trace_id']}", token=api.token)
            if status == 200 and {s["service"] for s in trace["spans"]} >= SERVICES:
                return str(entry["trace_id"])
        return None

    trace_id = poll(attempt, "no order-service log line leads to a complete trace")
    # Search shows a trace later than access by ID (query_end_cutoff in tempo.yaml).
    found = poll(
        lambda: api.get("traces", service="payment-service", min_duration_ms=1),
        "trace search by service and duration found nothing",
    )
    return f"log line -> trace {trace_id} with all four services; search found {len(found)} traces"


def check_graph(api: Api) -> str:
    def attempt() -> int | None:
        graph = api.get("graph")
        rps = {(e["source"], e["target"]): e["rps"] for e in graph["edges"] if e["rps"]}
        # Edges and services are counted by different pipelines and must agree; they do not when
        # Tempo restarts its service-graph processor (dev-log 2026-12-29).
        served = {s["name"]: s["rps"] for s in api.get("services")}.get("payment-service") or 0
        called = rps.get(("api-gateway", "payment-service"), 0)
        agree = served > 0 and abs(called - served) <= 0.3 * served
        return len(graph["edges"]) if rps.keys() >= EDGES and agree else None

    # The rates cover 2 minutes, so they need that long to settle after a restart.
    count = poll(attempt, "edges are missing or their call rate is wrong", timeout_s=150)
    return f"{count} edges, call rates agree with the service metrics"


def otlp_trace(trace_id: str) -> dict[str, Any]:
    now = time.time_ns()
    span = {
        "traceId": trace_id,
        "spanId": secrets.token_hex(8),
        "name": "smoke",
        "kind": 2,
        "startTimeUnixNano": str(now - 5_000_000),
        "endTimeUnixNano": str(now),
    }
    claimed = {"key": "service.name", "value": {"stringValue": "payment-service"}}
    return {
        "resourceSpans": [
            {"resource": {"attributes": [claimed]}, "scopeSpans": [{"spans": [span]}]}
        ]
    }


def check_connected_app(api: Api) -> str:
    status, key = call(
        "POST",
        f"{API}/api/api-keys",
        {"name": "smoke test", "service_scope": SCOPE},
        api.token,
    )
    expect(status == 201, f"creating an API key returned HTTP {status}")
    ingest, trace_id = f"{API}/api/ingest/v1/traces", secrets.token_hex(16)
    try:
        status, _body = call("POST", ingest, otlp_trace(trace_id), key["key"])
        expect(status == 200, f"OTLP with a valid API key returned HTTP {status}")

        def attempt() -> str | None:
            status, trace = call("GET", f"{API}/api/traces/{trace_id}", token=api.token)
            return trace["spans"][0]["service"] if status == 200 else None

        service = poll(attempt, "the trace of the connected application did not arrive")
        expect(service == SCOPE, f"the key's service scope was ignored, got {service}")
    finally:
        call("DELETE", f"{API}/api/api-keys/{key['id']}", token=api.token)
    status, _body = call("POST", ingest, otlp_trace(trace_id), key["key"])
    expect(status == 401, f"a revoked API key returned HTTP {status}")
    return f"trace accepted and attributed to {SCOPE}; the revoked key is rejected"


def main() -> int:
    print(f"Sentinel platform smoke test ({API})")
    checks = {
        "login": check_auth,
        "service health": check_services,
        "metric history": check_metrics,
        "logs and traces": check_logs_and_trace,
        "dependency graph": check_graph,
        "connected application": check_connected_app,
    }
    failures = 0
    try:
        api = Api()
    except Failed as error:
        print(f"FAIL {error}")
        return 1
    # The checks are independent and mostly wait for telemetry, so they run side by side.
    with ThreadPoolExecutor(len(checks)) as pool:
        results = {name: pool.submit(check, api) for name, check in checks.items()}
    for name, result in results.items():
        try:
            print(f"PASS {name}: {result.result()}")
        except Failed as error:
            failures += 1
            print(f"FAIL {name}: {error}")
    print("all checks passed" if not failures else f"{failures} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
