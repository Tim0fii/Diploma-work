"""Loki HTTP API: log search. LogQL is built here, callers never pass raw query text."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sentinel.clients.base import TelemetryClient, TelemetryQueryError, quote, to_ns

# Loki's own `detected_level` normalises INFO/info/30 etc. to these values.
LEVELS = ("trace", "debug", "info", "warn", "error", "fatal", "critical", "unknown")

# Index labels and structured metadata that are shown as columns or carry no information.
_HIDDEN_LABELS = {
    "service_name", "detected_level", "trace_id", "span_id", "severity_text", "severity_number",
    "flags", "observed_timestamp", "telemetry_sdk_language", "telemetry_sdk_name",
    "telemetry_sdk_version",
}  # fmt: skip


@dataclass(frozen=True)
class LogEntry:
    timestamp_ns: int
    service: str
    level: str
    message: str
    trace_id: str | None
    span_id: str | None
    attributes: dict[str, str] = field(default_factory=dict)

    @property
    def timestamp(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp_ns / 1e9, UTC)


def build_logql(
    *,
    service: str | None = None,
    level: str | None = None,
    text: str | None = None,
    trace_id: str | None = None,
) -> str:
    query = "{service_name=" + (quote(service) if service else '~".+"') + "}"
    if text:  # case-insensitive substring; user input is escaped, not interpreted as a regex
        query += f" |~ {quote('(?i)' + re.escape(text))}"
    if level:
        query += f" | detected_level={quote(level)}"
    if trace_id:
        query += f" | trace_id={quote(trace_id)}"
    return query


class LokiClient(TelemetryClient):
    backend = "Loki"

    async def search(
        self, logql: str, start: datetime, end_ns: int, limit: int
    ) -> tuple[list[LogEntry], int | None]:
        """Newest first; ``end_ns`` is exclusive. Also returns ``end_ns`` of the next page."""
        body = await self._get_json(
            "/loki/api/v1/query_range",
            {
                "query": logql,
                "start": to_ns(start),
                "end": end_ns,
                "limit": limit,
                "direction": "backward",
            },
        )
        try:
            entries = [
                _entry(stream["stream"], int(ts), line)
                for stream in body["data"]["result"]
                for ts, line, *_ in stream["values"]
            ]
        except (KeyError, TypeError, ValueError) as error:
            raise TelemetryQueryError(self.backend, "unexpected response shape") from error
        entries.sort(key=lambda entry: entry.timestamp_ns, reverse=True)
        return _paginate(entries, limit)


def _paginate(entries: list[LogEntry], limit: int) -> tuple[list[LogEntry], int | None]:
    if len(entries) < limit:
        return entries, None
    # The page may end in the middle of several entries with the same timestamp (pino logs have only
    # millisecond precision). Leave that last group to the next page, so nothing is skipped.
    oldest = entries[-1].timestamp_ns
    complete = [entry for entry in entries if entry.timestamp_ns > oldest]
    return (complete, oldest + 1) if complete else (entries, oldest)


def _entry(labels: dict[str, str], timestamp_ns: int, line: str) -> LogEntry:
    return LogEntry(
        timestamp_ns=timestamp_ns,
        service=labels.get("service_name", "unknown"),
        level=labels.get("detected_level", "unknown"),
        message=line,
        trace_id=labels.get("trace_id"),
        span_id=labels.get("span_id"),
        attributes={k: v for k, v in sorted(labels.items()) if k not in _HIDDEN_LABELS},
    )
