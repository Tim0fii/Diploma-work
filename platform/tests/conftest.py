"""Fixtures: API tests run against real PostgreSQL and Redis, telemetry backends are faked.

Start them with the compose stack (CI uses service containers). Other addresses can be given with
SENTINEL_TEST_DATABASE_URL and SENTINEL_TEST_REDIS_URL. The database is created when missing.
"""

import asyncio
import os
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from alembic import command
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from sentinel.api.deps import Resources
from sentinel.api.main import create_app
from sentinel.auth.passwords import hash_password
from sentinel.cli import alembic_config
from sentinel.config import Settings
from sentinel.db.models import Base, Role, User

DATABASE_URL = os.environ.get(
    "SENTINEL_TEST_DATABASE_URL",
    "postgresql+asyncpg://sentinel:change-me@localhost:5432/sentinel_test",
)
REDIS_URL = os.environ.get("SENTINEL_TEST_REDIS_URL", "redis://localhost:6379/15")
PASSWORD = "correct horse battery"


async def _create_database_if_missing() -> None:
    url = make_url(DATABASE_URL)
    assert url.database
    assert url.database.endswith("_test"), "refusing to run tests against a non-test database"
    engine = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        exists = await connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    await engine.dispose()


@pytest.fixture(scope="session")
def database() -> str:
    """Database with the schema produced by the migrations (not by metadata.create_all)."""
    asyncio.run(_create_database_if_missing())
    config = alembic_config(DATABASE_URL)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return DATABASE_URL


class FakeBackends:
    """Answers telemetry requests. Handlers are plain functions, set by each test."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.handlers: dict[str, Callable[[httpx.Request], httpx.Response]] = {}
        self._prometheus: list[tuple[re.Pattern[str], list[dict[str, Any]]]] = []

    def transport(self, name: str) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            handler = self.handlers.get(name)
            if handler is None:
                raise httpx.ConnectError("connection refused")
            return handler(request)

        return httpx.MockTransport(handle)

    def on_promql(self, pattern: str, *samples: tuple[dict[str, str], float]) -> None:
        """First matching pattern wins; unmatched queries return an empty result."""
        self.handlers["prometheus"] = self._answer_promql
        result = [{"metric": labels, "value": [0, str(value)]} for labels, value in samples]
        self._prometheus.append((re.compile(pattern), result))

    def _answer_promql(self, request: httpx.Request) -> httpx.Response:
        query = request.url.params["query"]
        result = next((r for pattern, r in self._prometheus if pattern.search(query)), [])
        return httpx.Response(200, json={"status": "success", "data": {"result": result}})


@pytest.fixture
def backends() -> FakeBackends:
    return FakeBackends()


@pytest.fixture
def settings(database: str) -> Settings:
    return Settings(
        env="test",
        database_url=database,
        redis_url=REDIS_URL,
        jwt_secret="test-secret-test-secret-test-secret",
        otlp_token="collector-token",
        telemetry_timeout_s=2,
    )


@pytest.fixture
async def app(settings: Settings, backends: FakeBackends) -> AsyncIterator[FastAPI]:
    app = create_app(
        settings,
        transports={
            settings.prometheus_url: backends.transport("prometheus"),
            settings.loki_url: backends.transport("loki"),
            settings.tempo_url: backends.transport("tempo"),
            settings.collector_url: backends.transport("collector"),
        },
    )
    async with app.router.lifespan_context(app):
        resources: Resources = app.state.resources
        await resources.redis.flushdb()
        yield app
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        async with resources.engine.begin() as connection:
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.resources.sessions() as session:
        yield session


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Unauthenticated client."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def add_user(session: AsyncSession, role: Role, email: str | None = None) -> User:
    user = User(
        email=email or f"{role.value}@example.com",
        password_hash=await hash_password(PASSWORD),
        role=role,
    )
    session.add(user)
    await session.commit()
    return user


async def log_in(client: AsyncClient, email: str) -> None:
    response = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


@pytest.fixture
async def viewer(client: AsyncClient, session: AsyncSession) -> AsyncClient:
    await add_user(session, Role.VIEWER)
    await log_in(client, "viewer@example.com")
    return client


@pytest.fixture
async def admin(client: AsyncClient, session: AsyncSession) -> AsyncClient:
    await add_user(session, Role.ADMIN)
    await log_in(client, "admin@example.com")
    return client
