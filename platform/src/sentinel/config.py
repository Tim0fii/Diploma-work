"""Runtime configuration, read from environment variables with the ``SENTINEL_`` prefix."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINEL_", env_file=None, extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    # Comma-separated in the environment (as in .env.example), e.g.
    # SENTINEL_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # --- State ---
    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    # --- Auth (FR-01) --- HS256 needs a key of at least 32 bytes.
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_ttl_s: int = 15 * 60
    refresh_token_ttl_s: int = 7 * 24 * 3600

    # --- Telemetry backends ---
    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"
    tempo_url: str = "http://localhost:3200"
    # Total budget for one backend call including retries (NFR-03).
    telemetry_timeout_s: float = 10.0

    # --- OTLP ingest gateway for connected applications (ADR-0007) ---
    collector_url: str = "http://localhost:4320"
    otlp_token: SecretStr = SecretStr("")

    # --- Health thresholds (FR-04); same limits as the static detector in docs/05 ---
    health_error_ratio: float = 0.05
    health_down_error_ratio: float = 0.9
    health_p95_ms: float = 500.0
    health_silent_after_s: float = 90.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _no_placeholder_secrets_in_prod(self) -> Self:
        if self.env == "prod" and self.jwt_secret.get_secret_value().startswith("change-me"):
            raise ValueError("SENTINEL_JWT_SECRET still has the .env.example placeholder value")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # required values come from the environment
