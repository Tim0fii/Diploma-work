import time

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.auth import rate_limit, tokens
from sentinel.auth.tokens import ROTATION_GRACE_S
from sentinel.config import Settings
from sentinel.db.models import Role
from tests.conftest import PASSWORD, add_user, log_in

COOKIE = "sentinel_refresh"


async def test_login_returns_user_and_strict_http_only_cookie(
    client: AsyncClient, session: AsyncSession
) -> None:
    await add_user(session, Role.ENGINEER)
    response = await client.post(
        "/api/auth/login", json={"email": "Engineer@Example.com", "password": PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "engineer@example.com"
    assert body["user"]["last_login_at"] is not None
    assert "password" not in str(body)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/auth" in cookie


@pytest.mark.parametrize("email", ["engineer@example.com", "nobody@example.com"])
async def test_wrong_credentials_give_the_same_answer(
    client: AsyncClient, session: AsyncSession, email: str
) -> None:
    await add_user(session, Role.ENGINEER)
    response = await client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong e-mail or password"}


async def test_login_is_throttled(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rate_limit, "MAX_FAILURES", 2)
    await add_user(session, Role.VIEWER)
    wrong = {"email": "viewer@example.com", "password": "wrong"}
    assert [(await client.post("/api/auth/login", json=wrong)).status_code for _ in range(3)] == [
        401,
        401,
        429,
    ]
    # Even the right password has to wait.
    response = await client.post("/api/auth/login", json=wrong | {"password": PASSWORD})
    assert response.status_code == 429
    assert 0 < int(response.headers["retry-after"]) <= rate_limit.WINDOW_S


async def test_protected_route_needs_a_valid_access_token(
    client: AsyncClient, session: AsyncSession, settings: Settings
) -> None:
    user = await add_user(session, Role.VIEWER)
    refresh = tokens.issue(user, "refresh", settings)
    expired = tokens.issue(user, "access", settings.model_copy(update={"access_token_ttl_s": -1}))
    for header in (None, "Bearer nonsense", f"Bearer {refresh}", f"Bearer {expired}"):
        headers = {"Authorization": header} if header else {}
        assert (await client.get("/api/auth/me", headers=headers)).status_code == 401

    valid = tokens.issue(user, "access", settings)
    response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {valid}"})
    assert response.json()["email"] == "viewer@example.com"


async def test_refresh_rotates_and_rejects_reuse(
    viewer: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = viewer.cookies[COOKIE]
    response = await viewer.post("/api/auth/refresh")
    assert response.status_code == 200
    new = viewer.cookies[COOKIE]
    assert new != old

    async def refresh_with(token: str) -> int:
        viewer.cookies.clear()
        response = await viewer.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={token}"})
        return response.status_code

    assert await refresh_with(old) == 200  # a second tab within the grace period
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + ROTATION_GRACE_S + 1)
    assert await refresh_with(old) == 401
    assert await refresh_with(new) == 200


async def test_logout_revokes_the_refresh_token(viewer: AsyncClient) -> None:
    token = viewer.cookies[COOKIE]
    assert (await viewer.post("/api/auth/logout")).status_code == 204
    assert COOKIE not in viewer.cookies
    response = await viewer.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={token}"})
    assert response.status_code == 401


async def test_refresh_without_cookie(client: AsyncClient) -> None:
    assert (await client.post("/api/auth/refresh")).status_code == 401
    assert (await client.post("/api/auth/logout")).status_code == 204


async def test_all_data_routes_need_a_login(client: AsyncClient) -> None:
    for path in ("services", "services/x/metrics", "logs", "traces", "traces/" + "0" * 32,
                 "graph", "users", "api-keys"):  # fmt: skip
        assert (await client.get(f"/api/{path}")).status_code == 401, path


async def test_cors_allows_only_the_configured_origin(client: AsyncClient) -> None:
    for origin, allowed in (("http://localhost:5173", True), ("http://evil.example", False)):
        response = await client.get("/healthz", headers={"Origin": origin})
        assert ("access-control-allow-origin" in response.headers) is allowed


async def test_redis_outage_is_a_clear_503(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from redis.exceptions import ConnectionError as RedisConnectionError

    async def broken(*_: object) -> None:
        raise RedisConnectionError("refused")

    await add_user(session, Role.VIEWER)
    monkeypatch.setattr(rate_limit.LoginLimiter, "retry_after", broken)
    response = await client.post(
        "/api/auth/login", json={"email": "viewer@example.com", "password": PASSWORD}
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "The platform database is unavailable"}


async def test_role_order() -> None:
    assert Role.ADMIN.includes(Role.ENGINEER)
    assert Role.ENGINEER.includes(Role.ENGINEER)
    assert not Role.VIEWER.includes(Role.ENGINEER)


async def test_deactivated_user_cannot_log_in(client: AsyncClient, session: AsyncSession) -> None:
    user = await add_user(session, Role.VIEWER)
    await log_in(client, user.email)
    user.is_active = False
    await session.commit()
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 401
    response = await client.post(
        "/api/auth/login", json={"email": user.email, "password": PASSWORD}
    )
    assert response.status_code == 401
