"""FastAPI application factory for DataCenter IQ (API + Live Enterprise Dashboard)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.v1.routes import router as v1_router
from app.core.config import get_settings
from app.db.repository import DataRepository

DASHBOARD_PATH = Path(__file__).resolve().parent / "ui" / "dashboard.html"


def create_app(
    db_path: Optional[str] = None,
    seed_path: Optional[Path] = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="AI-Native Data Center NPI & Infrastructure Intelligence Platform",
    )
    repo = DataRepository(db_path=db_path or settings.sqlite_fallback_path)
    effective_seed = seed_path or settings.dc001_seed_path
    if effective_seed.exists():
        repo.seed_from_json(effective_seed)
    app.state.repo = repo
    app.include_router(v1_router)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def serve_dashboard() -> HTMLResponse:
        return HTMLResponse(content=DASHBOARD_PATH.read_text(encoding="utf-8"))

    return app


app = create_app()
