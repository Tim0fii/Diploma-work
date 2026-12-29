"""Prometheus HTTP API (instant and range queries)."""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sentinel.clients.base import TelemetryClient, TelemetryQueryError


@dataclass(frozen=True)
class Sample:
    labels: dict[str, str]
    value: float


@dataclass(frozen=True)
class Series:
    labels: dict[str, str]
    points: dict[int, float]  # unix seconds -> value


def _finite(raw: str) -> float | None:
    value = float(raw)
    return value if math.isfinite(value) else None


class PrometheusClient(TelemetryClient):
    backend = "Prometheus"

    async def query(self, promql: str) -> list[Sample]:
        """Instant query. NaN and Inf samples (e.g. a quantile without traffic) are dropped."""
        result = await self._result("/api/v1/query", {"query": promql})
        samples = ((item["metric"], _finite(item["value"][1])) for item in result)
        return [Sample(labels, value) for labels, value in samples if value is not None]

    async def query_range(
        self, promql: str, start: datetime, end: datetime, step_s: int
    ) -> list[Series]:
        params: dict[str, str | int | float] = {
            "query": promql,
            "start": int(start.timestamp()),
            "end": int(end.timestamp()),
            "step": step_s,
        }
        result = await self._result("/api/v1/query_range", params)
        return [
            Series(
                item["metric"],
                {
                    int(ts): value
                    for ts, raw in item["values"]
                    if (value := _finite(raw)) is not None
                },
            )
            for item in result
        ]

    async def _result(self, path: str, params: dict[str, str | int | float]) -> list[Any]:
        body = await self._get_json(path, params)
        try:
            return list(body["data"]["result"])
        except (KeyError, TypeError) as error:
            raise TelemetryQueryError(self.backend, "unexpected response shape") from error
