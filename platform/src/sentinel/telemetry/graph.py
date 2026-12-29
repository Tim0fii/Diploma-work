"""Service dependency graph from Tempo service-graph metrics (FR-08, ADR-0002)."""

import asyncio
import enum
from dataclasses import dataclass

from sentinel.clients.prometheus import PrometheusClient, Sample
from sentinel.config import Settings
from sentinel.telemetry.red import WINDOW

_METRIC = "traces_service_graph_request"
EdgeKey = tuple[str, str]


class NodeKind(enum.StrEnum):
    SERVICE = "service"
    DATABASE = "database"
    EXTERNAL = "external"  # caller or callee without telemetry of its own, e.g. "user"


class EdgeState(enum.StrEnum):
    OK = "ok"
    SLOW = "slow"
    ERROR = "error"
    IDLE = "idle"


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    rps: float
    error_ratio: float | None
    p95_ms: float | None
    state: EdgeState
    reason: str


@dataclass(frozen=True)
class DependencyGraph:
    nodes: dict[str, NodeKind]
    edges: list[Edge]


async def dependency_graph(prometheus: PrometheusClient, settings: Settings) -> DependencyGraph:
    by_edge = "sum by (client, server)"
    topology, rps, failed, client_p95, server_p95 = await asyncio.gather(
        # Edges seen within the last hour stay visible (as idle) when traffic stops.
        prometheus.query(
            "group by (client, server, connection_type, client_sentinel_source, "
            "server_sentinel_source) "
            f"(last_over_time({_METRIC}_total[1h]))"
        ),
        prometheus.query(f"{by_edge} (rate({_METRIC}_total[{WINDOW}]))"),
        prometheus.query(f"{by_edge} (rate({_METRIC}_failed_total[{WINDOW}]))"),
        prometheus.query(_p95("client")),
        prometheus.query(_p95("server")),
    )
    rates, failures = _by_edge(rps), _by_edge(failed)
    client_side, server_side = _by_edge(client_p95), _by_edge(server_p95)

    nodes: dict[str, NodeKind] = {}
    keys: set[EdgeKey] = set()
    for sample in topology:
        client, server = sample.labels.get("client"), sample.labels.get("server")
        if not client or not server:
            continue
        keys.add((client, server))
        connection = sample.labels.get("connection_type")
        _add(nodes, client, _kind(sample, "client", connection))
        database = connection == "database"
        _add(nodes, server, NodeKind.DATABASE if database else _kind(sample, "server", connection))

    def p95(key: EdgeKey) -> float | None:
        # The client side includes the network (Toxiproxy latency is only visible there). A caller
        # without telemetry has no client span, and Tempo records 0 s for it: use the server side.
        return (server_side if nodes[key[0]] is NodeKind.EXTERNAL else client_side).get(key)

    return DependencyGraph(
        nodes=nodes,
        edges=[
            _edge(key, rates.get(key, 0.0), failures.get(key, 0.0), p95(key), settings)
            for key in sorted(keys)
        ],
    )


def _kind(sample: Sample, side: str, connection: str | None) -> NodeKind:
    """The collector stamps sentinel.source on all telemetry; a virtual side has none."""
    virtual = connection == "virtual_node" and not sample.labels.get(f"{side}_sentinel_source")
    return NodeKind.EXTERNAL if virtual else NodeKind.SERVICE


def _add(nodes: dict[str, NodeKind], name: str, kind: NodeKind) -> None:
    # The same node can look external on one edge (unpaired span) and real on another: real wins.
    if nodes.get(name, NodeKind.EXTERNAL) is NodeKind.EXTERNAL:
        nodes[name] = kind


def _p95(side: str) -> str:
    return (
        "1000 * histogram_quantile(0.95, sum by (client, server, le) "
        f"(rate({_METRIC}_{side}_seconds_bucket[{WINDOW}])))"
    )


def _by_edge(samples: list[Sample]) -> dict[EdgeKey, float]:
    return {(s.labels.get("client", ""), s.labels.get("server", "")): s.value for s in samples}


def _edge(
    key: EdgeKey, rps: float, failed: float, p95_ms: float | None, settings: Settings
) -> Edge:
    error_ratio = min(1.0, failed / rps) if rps else None
    if error_ratio is None:
        state, reason = EdgeState.IDLE, "No calls in the last 2 minutes"
    elif error_ratio >= settings.health_error_ratio:
        state = EdgeState.ERROR
        reason = f"{error_ratio:.1%} of calls fail (limit {settings.health_error_ratio:.0%})"
    elif p95_ms is not None and p95_ms >= settings.health_p95_ms:
        state = EdgeState.SLOW
        reason = f"p95 latency {p95_ms:.0f} ms (limit {settings.health_p95_ms:.0f} ms)"
    else:
        state, reason = EdgeState.OK, "Error ratio and p95 latency are within limits"
    return Edge(key[0], key[1], rps, error_ratio, p95_ms, state, reason)
