"""Settings from environment variables (and backend/.env in development)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_access_minutes: int = 60

    @model_validator(mode="after")
    def _real_secret_in_production(self) -> Settings:
        if self.app_env == "production" and (
            self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32
        ):
            raise ValueError("JWT_SECRET must be a random string of 32+ characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
