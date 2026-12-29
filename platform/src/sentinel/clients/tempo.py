"""Tempo HTTP API: trace search (TraceQL) and single traces, normalised for the UI."""

import base64
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sentinel.clients.base import TelemetryClient, TelemetryQueryError, quote

AttributeValue = str | int | float | bool | list[Any] | None


@dataclass(frozen=True)
class TraceSummary:
    trace_id: str
    root_service: str
    root_name: str
    start: datetime
    duration_ms: float
    span_count: int
    error_count: int
    services: list[str]


@dataclass(frozen=True)
class SpanEvent:
    name: str
    offset_ms: float  # relative to the start of the trace
    attributes: dict[str, AttributeValue]


@dataclass(frozen=True)
class Span:
    span_id: str
    parent_id: str | None
    service: str
    name: str
    kind: str
    offset_ms: float  # relative to the start of the trace
    duration_ms: float
    is_error: bool
    status_message: str | None
    attributes: dict[str, AttributeValue]
    events: list[SpanEvent]


@dataclass(frozen=True)
class Trace:
    trace_id: str
    start: datetime
    duration_ms: float
    spans: list[Span]  # by start time


def build_traceql(
    *, service: str | None = None, min_duration_ms: int | None = None, errors_only: bool = False
) -> str:
    conditions = []
    if service:
        conditions.append(f"resource.service.name={quote(service)}")
    if errors_only:
        conditions.append("status=error")
    if min_duration_ms:
        conditions.append(f"trace:duration >= {min_duration_ms}ms")
    return "{" + " && ".join(conditions) + "} with (most_recent=true)"


class TempoClient(TelemetryClient):
    backend = "Tempo"

    async def search(
        self, traceql: str, start: datetime, end: datetime, limit: int
    ) -> list[TraceSummary]:
        body = await self._get_json(
            "/api/search",
            {
                "q": traceql,
                "start": int(start.timestamp()),
                "end": int(end.timestamp()) + 1,
                "limit": limit,
                "spss": 1,  # spans per span set: only the summary is needed
            },
        )
        try:
            summaries = [_summary(item) for item in body.get("traces") or []]
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise TelemetryQueryError(self.backend, "unexpected response shape") from error
        return sorted(summaries, key=lambda trace: trace.start, reverse=True)

    async def trace(self, trace_id: str) -> Trace | None:
        body = await self._get_json(f"/api/v2/traces/{trace_id}", {})
        try:
            # An unknown trace id is answered with 200 and an empty trace.
            resource_spans = (body.get("trace") or {}).get("resourceSpans") or []
            return _trace(trace_id, resource_spans) if resource_spans else None
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise TelemetryQueryError(self.backend, "unexpected response shape") from error


def _from_ns(nanoseconds: int) -> datetime:
    return datetime.fromtimestamp(nanoseconds / 1e9, UTC)


def _summary(item: dict[str, Any]) -> TraceSummary:
    stats: dict[str, dict[str, int]] = item.get("serviceStats") or {}
    return TraceSummary(
        trace_id=str(item["traceID"]).zfill(32),  # Tempo strips leading zeros here
        root_service=item.get("rootServiceName") or "unknown",
        root_name=item.get("rootTraceName") or "unknown",
        start=_from_ns(int(item["startTimeUnixNano"])),
        duration_ms=float(item.get("durationMs", 0)),
        span_count=sum(s.get("spanCount", 0) for s in stats.values()),
        error_count=sum(s.get("errorCount", 0) for s in stats.values()),
        services=sorted(stats),
    )


def _trace(trace_id: str, resource_spans: list[dict[str, Any]]) -> Trace:
    raw = [
        (_attributes(rs.get("resource") or {}).get("service.name") or "unknown", span)
        for rs in resource_spans
        for scope in rs.get("scopeSpans") or []
        for span in scope.get("spans") or []
    ]
    start_ns = min(int(span["startTimeUnixNano"]) for _, span in raw)
    end_ns = max(int(span["endTimeUnixNano"]) for _, span in raw)
    spans = [_span(str(service), span, start_ns) for service, span in raw]
    return Trace(
        trace_id=trace_id.zfill(32),
        start=_from_ns(start_ns),
        duration_ms=(end_ns - start_ns) / 1e6,
        spans=sorted(spans, key=lambda span: span.offset_ms),
    )


def _span(service: str, span: dict[str, Any], trace_start_ns: int) -> Span:
    start_ns = int(span["startTimeUnixNano"])
    status = span.get("status") or {}
    return Span(
        span_id=_hex_id(span["spanId"]) or "",
        parent_id=_hex_id(span.get("parentSpanId")),
        service=service,
        name=span.get("name") or "unnamed",
        kind=str(span.get("kind", "")).removeprefix("SPAN_KIND_").lower() or "internal",
        offset_ms=(start_ns - trace_start_ns) / 1e6,
        duration_ms=max(0, int(span["endTimeUnixNano"]) - start_ns) / 1e6,
        is_error=status.get("code") == "STATUS_CODE_ERROR",
        status_message=status.get("message") or None,
        attributes=_attributes(span),
        events=[
            SpanEvent(
                name=event.get("name") or "event",
                offset_ms=(int(event["timeUnixNano"]) - trace_start_ns) / 1e6,
                attributes=_attributes(event),
            )
            for event in span.get("events") or []
        ],
    )


def _hex_id(encoded: str | None) -> str | None:
    """Tempo returns protobuf JSON, where byte fields are base64."""
    return base64.b64decode(encoded).hex() if encoded else None


def _attributes(holder: dict[str, Any]) -> dict[str, AttributeValue]:
    return {item["key"]: _value(item.get("value") or {}) for item in holder.get("attributes") or []}


def _value(value: dict[str, Any]) -> AttributeValue:
    match next(iter(value.items()), None):
        case ("intValue", raw):  # int64 is a string in protobuf JSON
            return int(raw)
        case ("arrayValue", raw):
            return [_value(item) for item in raw.get("values") or []]
        case (_, str() | int() | float() | bool() as raw):
            return raw
        case (_, raw):
            return str(raw)
        case _:
            return None
