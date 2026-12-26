"""In-service fault flags (ADR-0003): errors, CPU saturation, memory growth.

HTTP contract (identical in the Node, Go and Python services):

    GET    /__fault           current state
    PUT    /__fault/errors    {"rate": 0.4}                      -> fraction of requests answered with HTTP 500
    PUT    /__fault/cpu       {"workers": 1}                     -> busy-loop workers (0 = off)
    PUT    /__fault/memory    {"mb_per_sec": 5, "max_mb": 256}   -> allocate and hold memory (0 = off, frees)
    DELETE /__fault           clear every fault

Every change is logged and answered with `applied_at` (UTC). Ground truth (`fault_injections`) is written
by the platform's lab-control API (Phase 3), which is the only intended caller of these endpoints.
"""

import logging
import os
import random
import threading
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger("sentinel.fault")

_UNFAULTED_PATHS = ("/__fault", "/healthz")


class ErrorsFault(BaseModel):
    rate: float = Field(ge=0.0, le=1.0)


class CpuFault(BaseModel):
    workers: int = Field(ge=0, le=8)


class MemoryFault(BaseModel):
    mb_per_sec: int = Field(ge=0, le=100)
    max_mb: int = Field(default=256, ge=1, le=2048)


class FaultState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rng = random.Random(int(os.environ.get("FAULT_SEED", "42")))
        self.error_rate = 0.0
        self.cpu_workers = 0
        self.mem_mb_per_sec = 0
        self.mem_max_mb = 0
        self._memory: list[bytes] = []
        self._cpu_stop = threading.Event()
        self._cpu_threads: list[threading.Thread] = []
        self._mem_stop = threading.Event()
        self._mem_thread: threading.Thread | None = None
        self.updated_at = datetime.now(UTC)

    # ------------------------------------------------------------------ errors
    def should_fail(self) -> bool:
        if self.error_rate <= 0.0:
            return False
        with self._lock:
            return self._rng.random() < self.error_rate

    def set_errors(self, rate: float) -> None:
        self.error_rate = rate

    # --------------------------------------------------------------------- cpu
    def set_cpu(self, workers: int) -> None:
        self._cpu_stop.set()
        for t in self._cpu_threads:
            t.join(timeout=2)
        self._cpu_threads = []
        self._cpu_stop = threading.Event()
        self.cpu_workers = workers
        for i in range(workers):
            t = threading.Thread(target=_burn_cpu, args=(self._cpu_stop,), name=f"fault-cpu-{i}")
            t.daemon = True
            t.start()
            self._cpu_threads.append(t)

    # ------------------------------------------------------------------ memory
    def set_memory(self, mb_per_sec: int, max_mb: int) -> None:
        self._mem_stop.set()
        if self._mem_thread is not None:
            self._mem_thread.join(timeout=2)
        self._mem_thread = None
        self._memory = []  # releasing the references frees the memory
        self.mem_mb_per_sec = mb_per_sec
        self.mem_max_mb = max_mb if mb_per_sec > 0 else 0
        if mb_per_sec > 0:
            self._mem_stop = threading.Event()
            self._mem_thread = threading.Thread(
                target=self._grow_memory, args=(self._mem_stop,), name="fault-memory", daemon=True
            )
            self._mem_thread.start()

    def _grow_memory(self, stop: threading.Event) -> None:
        chunk = 1024 * 1024
        while not stop.wait(1.0):
            for _ in range(self.mem_mb_per_sec):
                if len(self._memory) >= self.mem_max_mb:
                    break
                self._memory.append(b"\x01" * chunk)  # written bytes -> resident memory

    def clear(self) -> None:
        self.set_errors(0.0)
        self.set_cpu(0)
        self.set_memory(0, 0)

    def snapshot(self) -> dict[str, Any]:
        return {
            "errors": {"rate": self.error_rate},
            "cpu": {"workers": self.cpu_workers},
            "memory": {
                "mb_per_sec": self.mem_mb_per_sec,
                "max_mb": self.mem_max_mb,
                "allocated_mb": len(self._memory),
            },
            "updated_at": self.updated_at.isoformat(),
        }


def _burn_cpu(stop: threading.Event) -> None:
    while not stop.is_set():
        x = 0
        for i in range(20_000):
            x += i * i
        time.sleep(0)  # yield the GIL briefly; the loop still saturates one core


def install_faults(app: FastAPI) -> FaultState:
    """Register /__fault endpoints and the error-injection middleware on `app`."""
    state = FaultState()
    router = APIRouter(prefix="/__fault", tags=["fault"])

    def changed(kind: str, params: dict[str, Any]) -> dict[str, Any]:
        state.updated_at = datetime.now(UTC)
        logger.warning(
            "fault flag changed kind=%s params=%s applied_at=%s",
            kind,
            params,
            state.updated_at.isoformat(),
        )
        return {"applied_at": state.updated_at.isoformat(), "state": state.snapshot()}

    @router.get("")
    async def get_faults() -> dict[str, Any]:
        return state.snapshot()

    @router.put("/errors")
    async def put_errors(body: ErrorsFault) -> dict[str, Any]:
        state.set_errors(body.rate)
        return changed("errors", body.model_dump())

    @router.put("/cpu")
    async def put_cpu(body: CpuFault) -> dict[str, Any]:
        state.set_cpu(body.workers)
        return changed("cpu", body.model_dump())

    @router.put("/memory")
    async def put_memory(body: MemoryFault) -> dict[str, Any]:
        state.set_memory(body.mb_per_sec, body.max_mb)
        return changed("memory", body.model_dump())

    @router.delete("")
    async def clear_faults() -> dict[str, Any]:
        state.clear()
        return changed("clear", {})

    app.include_router(router)

    @app.middleware("http")
    async def inject_errors(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not request.url.path.startswith(_UNFAULTED_PATHS) and state.should_fail():
            logger.error("injected fault: returning HTTP 500 for %s", request.url.path)
            return JSONResponse({"error": "injected fault"}, status_code=500)
        return await call_next(request)

    return state
