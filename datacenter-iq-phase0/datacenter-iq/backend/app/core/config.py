"""Environment-based application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_name: str = "DataCenter IQ"
    app_version: str = "0.2.0"
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    database_url: str = os.getenv("DATABASE_URL", "")
    sqlite_fallback_path: str = os.getenv("SQLITE_FALLBACK_PATH", ":memory:")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    dc001_seed_path: Path = (
        Path(__file__).resolve().parents[3] / "data" / "synthetic" / "dc001" / "dc001_seed.json"
    )


def get_settings() -> Settings:
    return Settings()
