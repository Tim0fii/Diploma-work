import pytest

from sentinel.config import Settings


def test_cors_origins_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTINEL_CORS_ORIGINS", raising=False)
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
