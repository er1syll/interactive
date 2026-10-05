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

    # AI tutor (docs/06_ai_modules.md §2)
    llm_provider: Literal["auto", "openai", "fake"] = "auto"
    """auto: OpenAI when OPENAI_API_KEY is set, otherwise the offline demo model."""
    openai_api_key: str = ""
    openai_model: str = "gpt-5-mini"
    openai_reasoning_effort: Literal["", "minimal", "low", "medium", "high"] = "low"
    """Sent only if not empty (reasoning models such as gpt-5*)."""
    tutor_messages_per_hour: int = 30
    """Questions one student may ask the tutor per hour."""
    tutor_max_output_tokens: int = 4000
    tutor_history_messages: int = 20
    """Previous messages of the conversation sent with each question."""

    # Course materials for the tutor (RAG, docs/06_ai_modules.md §3)
    storage_dir: Path = BACKEND_DIR / "storage"
    """Uploaded files live here (a Docker volume in containers)."""
    max_upload_mb: int = 20
    embedding_provider: Literal["auto", "openai", "hash"] = "auto"
    """auto: OpenAI embeddings when OPENAI_API_KEY is set, else the offline hashing embedder."""
    openai_embedding_model: str = "text-embedding-3-small"
    rag_top_k: int = 6
    """Excerpts given to the tutor with each question."""

    @model_validator(mode="after")
    def _real_secret_in_production(self) -> Settings:
        if self.app_env == "production" and (
            self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32
        ):
            raise ValueError("JWT_SECRET must be a random string of 32+ characters in production")
        return self

    @property
    def embedding_backend(self) -> Literal["openai", "hash"]:
        if self.embedding_provider == "auto":
            return "openai" if self.openai_api_key else "hash"
        return self.embedding_provider

    @property
    def llm_backend(self) -> Literal["openai", "fake"]:
        if self.llm_provider == "auto":
            return "openai" if self.openai_api_key else "fake"
        return self.llm_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()
