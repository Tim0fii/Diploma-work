"""User administration, API keys and the OTLP gateway that uses them (FR-02, FR-03)."""

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.api.routers import ingest
from sentinel.db.models import ApiKey, Role
from tests.conftest import PASSWORD, FakeBackends, add_user


@pytest.mark.parametrize("role", [Role.VIEWER, Role.ENGINEER])
async def test_only_admins_manage_users_and_keys(
    client: AsyncClient, session: AsyncSession, role: Role
) -> None:
    from tests.conftest import log_in

    user = await add_user(session, role)
    await log_in(client, user.email)
    assert (await client.get("/api/users")).status_code == 403
    assert (await client.post("/api/users", json={})).status_code in (403, 422)
    assert (await client.patch(f"/api/users/{user.id}", json={"role": "admin"})).status_code == 403
    assert (await client.get("/api/api-keys")).status_code == 403
    assert (await client.post("/api/api-keys", json={"name": "x"})).status_code == 403


async def test_create_list_and_update_user(admin: AsyncClient) -> None:
    new = {"email": "New@Example.com", "password": PASSWORD, "role": "engineer"}
    created = await admin.post("/api/users", json=new)
    assert created.status_code == 201
    assert created.json()["email"] == "new@example.com"
    assert (await admin.post("/api/users", json=new)).status_code == 409
    assert (await admin.post("/api/users", json=new | {"password": "short"})).status_code == 422
    assert [u["email"] for u in (await admin.get("/api/users")).json()] == [
        "admin@example.com",
        "new@example.com",
    ]

    url = f"/api/users/{created.json()['id']}"
    assert (await admin.patch(url, json={"role": "viewer"})).json()["role"] == "viewer"
    missing = "/api/users/00000000-0000-0000-0000-000000000000"
    assert (await admin.patch(missing, json={})).status_code == 404


async def test_password_reset_ends_existing_sessions(
    admin: AsyncClient, session: AsyncSession, app: object
) -> None:
    user = await add_user(session, Role.VIEWER)
    login = {"email": user.email, "password": PASSWORD}
    token = (await admin.post("/api/auth/login", json=login)).json()["access_token"]
    as_user = {"Authorization": f"Bearer {token}"}
    assert (await admin.get("/api/auth/me", headers=as_user)).status_code == 200

    await admin.patch(f"/api/users/{user.id}", json={"password": "another long password"})
    assert (await admin.get("/api/auth/me", headers=as_user)).status_code == 401
    assert (await admin.post("/api/auth/login", json=login)).status_code == 401


@pytest.mark.parametrize("change", [{"is_active": False}, {"role": "viewer"}])
async def test_admin_cannot_lock_themself_out(
    admin: AsyncClient, change: dict[str, object]
) -> None:
    me = (await admin.get("/api/auth/me")).json()
    assert (await admin.patch(f"/api/users/{me['id']}", json=change)).status_code == 409


async def _create_key(admin: AsyncClient, **body: str) -> dict[str, str]:
    response = await admin.post("/api/api-keys", json={"name": "shop"} | body)
    assert response.status_code == 201
    created: dict[str, str] = response.json()
    return created


async def test_api_key_is_shown_once_and_stored_hashed(
    admin: AsyncClient, session: AsyncSession
) -> None:
    created = await _create_key(admin)
    assert created["key"].startswith(created["prefix"])
    listed = (await admin.get("/api/api-keys")).json()
    assert created["key"] not in str(listed)
    record = (await session.scalars(select(ApiKey))).one()
    assert created["key"] not in (record.key_hash, record.prefix)


async def test_ingest_forwards_otlp_with_scope_and_platform_token(
    admin: AsyncClient, backends: FakeBackends
) -> None:
    backends.handlers["collector"] = lambda _: httpx.Response(
        200, content=b"ok", headers={"content-type": "application/x-protobuf"}
    )
    created = await _create_key(admin, service_scope="partner-shop")
    response = await admin.post(
        "/api/ingest/v1/traces",
        content=b"\x0a\x00",
        headers={
            "Authorization": f"Bearer {created['key']}",
            "Content-Type": "application/x-protobuf",
            "Content-Encoding": "gzip",
            "X-Sentinel-Service-Scope": "spoofed",
        },
    )

    assert (response.status_code, response.content) == (200, b"ok")
    forwarded = backends.requests[-1]
    assert forwarded.url.path == "/v1/traces"
    assert forwarded.content == b"\x0a\x00"
    assert forwarded.headers["authorization"] == "Bearer collector-token"
    assert forwarded.headers["content-encoding"] == "gzip"
    assert forwarded.headers["x-sentinel-service-scope"] == "partner-shop"
    assert (await admin.get("/api/api-keys")).json()[0]["last_used_at"] is not None


async def test_ingest_without_scope_drops_a_client_supplied_scope(
    admin: AsyncClient, backends: FakeBackends
) -> None:
    backends.handlers["collector"] = lambda _: httpx.Response(200)
    created = await _create_key(admin)
    headers = {"Authorization": f"Bearer {created['key']}", "X-Sentinel-Service-Scope": "spoofed"}
    assert (await admin.post("/api/ingest/v1/logs", headers=headers)).status_code == 200
    assert "x-sentinel-service-scope" not in backends.requests[-1].headers


async def test_ingest_rejects_unknown_and_revoked_keys(
    admin: AsyncClient, backends: FakeBackends
) -> None:
    backends.handlers["collector"] = lambda _: httpx.Response(200)
    created = await _create_key(admin)
    key = {"Authorization": f"Bearer {created['key']}"}
    assert (await admin.post("/api/ingest/v1/metrics", headers=key)).status_code == 200

    revoke = f"/api/api-keys/{created['id']}"
    assert (await admin.delete(revoke)).status_code == 204
    assert (await admin.delete(revoke)).status_code == 204  # idempotent
    seen = len(backends.requests)
    # The admin's own login token is not an API key either.
    for headers in (key, {"Authorization": "Bearer snt_x"}, {"Authorization": "snt_x"}, {}):
        response = await admin.post("/api/ingest/v1/metrics", headers=headers)
        assert response.status_code == 401
    assert len(backends.requests) == seen


async def test_ingest_failures(
    admin: AsyncClient, backends: FakeBackends, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = await _create_key(admin)
    key = {"Authorization": f"Bearer {created['key']}"}
    # No handler: connection refused -> retryable for OTLP exporters.
    assert (await admin.post("/api/ingest/v1/logs", headers=key)).status_code == 503
    backends.handlers["collector"] = lambda _: httpx.Response(401)
    assert (await admin.post("/api/ingest/v1/logs", headers=key)).status_code == 502
    monkeypatch.setattr(ingest, "MAX_BODY_BYTES", 10)
    response = await admin.post("/api/ingest/v1/logs", headers=key, content=b"x" * 11)
    assert response.status_code == 413
    assert (await admin.post("/api/ingest/v1/profiles", headers=key)).status_code == 422
