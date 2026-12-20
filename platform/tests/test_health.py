from httpx import ASGITransport, AsyncClient

from sentinel import __version__
from sentinel.api.main import create_app
from sentinel.config import Settings


async def test_healthz_returns_ok() -> None:
    app = create_app(Settings(env="test"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
