"""FastAPI application factory: ``uvicorn --factory sentinel.api.main:create_app``."""

from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sentinel import __version__
from sentinel.api.deps import Resources, get_current_user
from sentinel.api.errors import register_error_handlers
from sentinel.api.routers import (
    api_keys,
    auth,
    graph,
    health,
    ingest,
    logs,
    services,
    traces,
    users,
)
from sentinel.clients.loki import LokiClient
from sentinel.clients.prometheus import PrometheusClient
from sentinel.clients.tempo import TempoClient
from sentinel.config import Settings, get_settings
from sentinel.logging import configure_logging


@asynccontextmanager
async def open_resources(
    settings: Settings, transports: Mapping[str, httpx.AsyncBaseTransport]
) -> AsyncIterator[Resources]:
    async with AsyncExitStack() as stack:

        async def http(base_url: str) -> httpx.AsyncClient:
            return await stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=base_url,
                    timeout=settings.telemetry_timeout_s,
                    transport=transports.get(base_url),
                )
            )

        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        stack.push_async_callback(engine.dispose)
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        stack.push_async_callback(redis.aclose)
        budget = settings.telemetry_timeout_s
        yield Resources(
            settings=settings,
            engine=engine,
            sessions=async_sessionmaker(engine, expire_on_commit=False),
            redis=redis,
            prometheus=PrometheusClient(await http(settings.prometheus_url), budget),
            loki=LokiClient(await http(settings.loki_url), budget),
            tempo=TempoClient(await http(settings.tempo_url), budget),
            collector=await http(settings.collector_url),
        )


def create_app(
    settings: Settings | None = None,
    transports: Mapping[str, httpx.AsyncBaseTransport] | None = None,
) -> FastAPI:
    """``transports`` replaces the network per base URL (tests)."""
    settings = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with open_resources(settings, transports or {}) as resources:
            app.state.resources = resources
            yield

    app = FastAPI(
        title="Sentinel API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router, prefix="/api")
    app.include_router(ingest.router, prefix="/api")  # authenticated by API key, not by user
    for module in (users, api_keys, services, logs, traces, graph):
        app.include_router(module.router, prefix="/api", dependencies=[Depends(get_current_user)])
    return app
