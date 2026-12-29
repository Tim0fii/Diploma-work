"""Shared behaviour of the telemetry clients: timeouts, retries, typed errors (NFR-03)."""

import asyncio
import random
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import httpx
import structlog

log = structlog.get_logger(__name__)

_ATTEMPTS = 3
_BACKOFF_S = 0.2
_RETRY_STATUS = {429, 502, 503, 504}


class TelemetryError(Exception):
    def __init__(self, backend: str, message: str) -> None:
        super().__init__(f"{backend}: {message}")
        self.backend = backend
        self.message = message


class TelemetryUnavailableError(TelemetryError):
    """The backend cannot be reached, keeps failing or is too slow. Retrying later may help."""


class TelemetryQueryError(TelemetryError):
    """The backend rejected the query or answered with something unexpected."""


class TelemetryClient:
    backend: str

    def __init__(self, http: httpx.AsyncClient, timeout_s: float) -> None:
        self._http = http
        self._timeout_s = timeout_s

    async def _get_json(self, path: str, params: Mapping[str, str | int | float]) -> Any:
        """GET with up to 3 attempts; ``timeout_s`` limits all attempts together."""
        problem = "timed out"
        try:
            async with asyncio.timeout(self._timeout_s):
                for attempt in range(_ATTEMPTS):
                    if attempt:
                        delay = _BACKOFF_S * 2 ** (attempt - 1)
                        await asyncio.sleep(delay * random.uniform(0.5, 1.5))  # noqa: S311
                    try:
                        response = await self._http.get(path, params=dict(params))
                    except httpx.TransportError as error:
                        refused = isinstance(error, httpx.ConnectError)
                        problem = "connection failed" if refused else type(error).__name__
                        continue
                    if response.status_code in _RETRY_STATUS:
                        problem = f"HTTP {response.status_code}"
                        continue
                    if response.is_success:
                        return response.json()
                    raise TelemetryQueryError(
                        self.backend, f"HTTP {response.status_code}: {response.text[:300].strip()}"
                    )
        except TimeoutError:
            pass
        except ValueError as error:  # invalid JSON
            raise TelemetryQueryError(self.backend, "invalid JSON in response") from error
        log.warning("telemetry backend unavailable", backend=self.backend, problem=problem)
        raise TelemetryUnavailableError(self.backend, problem)


def quote(value: str) -> str:
    """Quote a string for PromQL, LogQL and TraceQL (all use Go-style double-quoted strings)."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def to_ns(moment: datetime) -> int:
    return int(moment.timestamp() * 1_000_000) * 1_000
