"""Runtime configuration, read from environment variables with the ``SENTINEL_`` prefix."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINEL_", env_file=None, extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
