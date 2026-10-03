"""Settings from environment variables, then backend/.env and backend/.env.seed (both optional)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me"
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR / ".env.seed"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_access_minutes: int = 60
    jwt_refresh_days: int = 7
    login_failures_per_minute: int = 10
    """Failed logins allowed per email + IP address per minute."""
    engine_frame_rate: float = 30.0
    engine_time_scale: float = 1.0
    """Simulation seconds per wall second for every run (tests use more to run faster)."""
    engine_max_run_s: float = 900.0
    """A run stops by itself after this much simulation time."""
    ws_disconnect_grace_s: float = 60.0
    """When the student's last tab disconnects, the run pauses and stops after this."""
    telemetry_flush_s: float = 1.0
    seed_password: str | None = None
    """Shared password of demo users created by ``python -m app.seed``."""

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
