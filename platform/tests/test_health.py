from httpx import AsyncClient

from sentinel import __version__


async def test_healthz_needs_no_login(client: AsyncClient) -> None:
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
