"""Dependency graph derived from traces (FR-08)."""

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from sentinel.api.deps import ResourcesDep
from sentinel.api.routers.services import HealthOut
from sentinel.telemetry.graph import EdgeState, NodeKind, dependency_graph
from sentinel.telemetry.red import RedSnapshot, classify, current_red

router = APIRouter(prefix="/graph", tags=["graph"])


class NodeOut(BaseModel):
    name: str
    kind: NodeKind
    health: HealthOut | None  # only services report their own health


class EdgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    target: str
    rps: float
    error_ratio: float | None
    p95_ms: float | None
    state: EdgeState
    reason: str


class GraphOut(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]


@router.get("")
async def get_graph(resources: ResourcesDep) -> GraphOut:
    graph, red = await asyncio.gather(
        dependency_graph(resources.prometheus, resources.settings),
        current_red(resources.prometheus),
    )
    nodes = []
    for name, kind in sorted(graph.nodes.items()):
        health = None
        if kind is NodeKind.SERVICE:
            verdict = classify(red.get(name, RedSnapshot()), resources.settings)
            health = HealthOut(status=verdict.status, reason=verdict.reason)
        nodes.append(NodeOut(name=name, kind=kind, health=health))
    return GraphOut(nodes=nodes, edges=[EdgeOut.model_validate(edge) for edge in graph.edges])
