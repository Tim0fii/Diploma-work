"""Trace search and trace details for the waterfall (FR-07)."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict

from sentinel.api.deps import ResourcesDep, TimeRangeDep
from sentinel.clients.tempo import build_traceql

router = APIRouter(prefix="/traces", tags=["traces"])


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TraceSummaryOut(_Out):
    trace_id: str
    root_service: str
    root_name: str
    start: datetime
    duration_ms: float
    span_count: int
    error_count: int
    services: list[str]


class SpanEventOut(_Out):
    name: str
    offset_ms: float
    attributes: dict[str, Any]


class SpanOut(_Out):
    span_id: str
    parent_id: str | None
    service: str
    name: str
    kind: str
    offset_ms: float
    duration_ms: float
    is_error: bool
    status_message: str | None
    attributes: dict[str, Any]
    events: list[SpanEventOut]


class TraceOut(_Out):
    trace_id: str
    start: datetime
    duration_ms: float
    spans: list[SpanOut]


@router.get("")
async def search_traces(
    time_range: TimeRangeDep,
    resources: ResourcesDep,
    service: Annotated[str | None, Query(max_length=200)] = None,
    min_duration_ms: Annotated[int | None, Query(ge=0, le=600_000)] = None,
    errors_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TraceSummaryOut]:
    traceql = build_traceql(
        service=service, min_duration_ms=min_duration_ms, errors_only=errors_only
    )
    traces = await resources.tempo.search(traceql, time_range.start, time_range.end, limit)
    return [TraceSummaryOut.model_validate(trace) for trace in traces]


@router.get("/{trace_id}")
async def get_trace(
    trace_id: Annotated[str, Path(pattern=r"^[0-9a-fA-F]{16,32}$")], resources: ResourcesDep
) -> TraceOut:
    trace = await resources.tempo.trace(trace_id.lower())
    if trace is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Trace not found (it may have expired or is not stored yet)"
        )
    return TraceOut.model_validate(trace)
