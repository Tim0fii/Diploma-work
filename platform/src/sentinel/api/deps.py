"""Dependency injection: shared resources, database session, current user and role checks."""

from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import httpx
from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from sentinel.auth import tokens
from sentinel.clients.loki import LokiClient
from sentinel.clients.prometheus import PrometheusClient
from sentinel.clients.tempo import TempoClient
from sentinel.config import Settings
from sentinel.db.models import Role, User


@dataclass(frozen=True)
class Resources:
    """Everything with a connection pool; created once per process in the app lifespan."""

    settings: Settings
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis
    prometheus: PrometheusClient
    loki: LokiClient
    tempo: TempoClient
    collector: httpx.AsyncClient


def get_resources(request: Request) -> Resources:
    resources: Resources = request.app.state.resources
    return resources


ResourcesDep = Annotated[Resources, Depends(get_resources)]


async def get_session(resources: ResourcesDep) -> AsyncIterator[AsyncSession]:
    async with resources.sessions() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]

_bearer = HTTPBearer(auto_error=False, description="Access token from POST /api/auth/login")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: SessionDep,
    resources: ResourcesDep,
) -> User:
    """The user is loaded on every request, so role changes and deactivation apply immediately."""
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Not authenticated or session expired",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        claims = tokens.decode(credentials.credentials, "access", resources.settings)
    except tokens.InvalidTokenError as error:
        raise unauthorized from error
    user = await session.get(User, claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(role: Role) -> Callable[[User], Coroutine[Any, Any, User]]:
    async def check(user: CurrentUser) -> User:
        if not user.role.includes(role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires the {role.value} role")
        return user

    return check


AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]


# ------------------------------------------------------------ time range ----
_MAX_RANGE = timedelta(days=7)


@dataclass(frozen=True)
class TimeRange:
    start: datetime
    end: datetime


def get_time_range(
    start: Annotated[datetime | None, Query(description="ISO 8601 with offset")] = None,
    end: Annotated[datetime | None, Query(description="ISO 8601 with offset")] = None,
) -> TimeRange:
    """Defaults to the last hour."""
    problem = None
    if any(moment is not None and moment.tzinfo is None for moment in (start, end)):
        problem = "start and end need a UTC offset, e.g. 2027-01-26T10:00:00Z"
    else:
        end = (end or datetime.now(UTC)).astimezone(UTC)
        start = start.astimezone(UTC) if start else end - timedelta(hours=1)
        if start >= end:
            problem = "start must be before end"
        elif end - start > _MAX_RANGE:
            problem = f"the time range is limited to {_MAX_RANGE.days} days"
        else:
            return TimeRange(start, end)
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)


TimeRangeDep = Annotated[TimeRange, Depends(get_time_range)]
