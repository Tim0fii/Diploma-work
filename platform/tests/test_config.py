import pytest
from pydantic import ValidationError

from sentinel.config import Settings


@pytest.fixture(autouse=True)
def required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINEL_DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("SENTINEL_JWT_SECRET", "x" * 32)
    monkeypatch.delenv("SENTINEL_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("SENTINEL_ENV", raising=False)


def test_cors_origins_default() -> None:
    assert Settings().cors_origins == ["http://localhost:5173"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://localhost:5173", ["http://localhost:5173"]),
        (
            "http://localhost:5173, http://127.0.0.1:5173",
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        ),
        ("http://a.test,,", ["http://a.test"]),
    ],
)
def test_cors_origins_from_comma_separated_env(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("SENTINEL_CORS_ORIGINS", raw)
    assert Settings().cors_origins == expected


def test_short_jwt_secret_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINEL_JWT_SECRET", "too-short")
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings()


def test_example_secret_is_rejected_only_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINEL_JWT_SECRET", "change-me-to-a-long-random-string")
    assert Settings().env == "dev"
    monkeypatch.setenv("SENTINEL_ENV", "prod")
    with pytest.raises(ValidationError, match="placeholder"):
        Settings()
