"""Log search (FR-06)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from sentinel.api.deps import ResourcesDep, TimeRangeDep
from sentinel.clients.base import to_ns
from sentinel.clients.loki import build_logql

router = APIRouter(prefix="/logs", tags=["logs"])

TraceId = Annotated[str, Query(pattern=r"^[0-9a-fA-F]{16,32}$")]


class LogEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    timestamp: datetime
    service: str
    level: str
    message: str
    trace_id: str | None
    span_id: str | None
    attributes: dict[str, str]


class LogPage(BaseModel):
    entries: list[LogEntryOut]
    # Pass as `before` to get older entries. A string, as nanoseconds exceed JS safe integers.
    next_before: str | None


@router.get("")
async def search_logs(
    time_range: TimeRangeDep,
    resources: ResourcesDep,
    service: Annotated[str | None, Query(max_length=200)] = None,
    level: Literal["trace", "debug", "info", "warn", "error", "fatal", "critical"] | None = None,
    text: Annotated[str | None, Query(max_length=500)] = None,
    trace_id: TraceId | None = None,
    before: Annotated[str | None, Query(pattern=r"^\d{19}$")] = None,
    limit: Annotated[int, Query(ge=2, le=1000)] = 200,
) -> LogPage:
    logql = build_logql(
        service=service, level=level, text=text, trace_id=trace_id.lower() if trace_id else None
    )
    end_ns = int(before) if before else to_ns(time_range.end)
    entries, next_end = await resources.loki.search(logql, time_range.start, end_ns, limit)
    return LogPage(
        entries=[LogEntryOut.model_validate(entry) for entry in entries],
        next_before=str(next_end) if next_end else None,
    )
