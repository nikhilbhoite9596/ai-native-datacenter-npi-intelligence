"""FastAPI application factory for DataCenter IQ."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI

from app.api.v1.routes import router as v1_router
from app.core.config import get_settings
from app.db.repository import DataRepository


def create_app(
    db_path: Optional[str] = None,
    seed_path: Optional[Path] = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI-Native Data Center NPI & Infrastructure Intelligence API",
    )
    repo = DataRepository(db_path=db_path or settings.sqlite_fallback_path)
    effective_seed = seed_path or settings.dc001_seed_path
    if effective_seed.exists():
        repo.seed_from_json(effective_seed)
    app.state.repo = repo
    app.include_router(v1_router)
    return app


app = create_app()
