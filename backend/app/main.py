"""FastAPI application factory for DataCenter IQ (API + Live Enterprise Dashboard)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.routes import router as v1_router
from app.core.config import get_settings
from app.db.repository import DataRepository

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = REPO_ROOT / "docs"
ASSETS_DIR = DOCS_DIR / "assets"
ENTERPRISE_UI_PATH = DOCS_DIR / "index.html"
SNAPSHOT_PATH = DOCS_DIR / "dc001_snapshot.json"
LEGACY_DASHBOARD_PATH = Path(__file__).resolve().parent / "ui" / "dashboard.html"


def create_app(
    db_path: str | None = None,
    seed_path: Path | None = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI-Native Data Center NPI & Infrastructure Intelligence Platform",
    )
    repo = DataRepository(db_path=db_path or settings.sqlite_fallback_path)
    effective_seed = seed_path or settings.dc001_seed_path
    if effective_seed.exists():
        repo.seed_from_json(effective_seed)
    app.state.repo = repo
    app.include_router(v1_router)

    if ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")

    @app.get("/dc001_snapshot.json", include_in_schema=False)
    def serve_snapshot() -> FileResponse:
        return FileResponse(SNAPSHOT_PATH, media_type="application/json")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def serve_dashboard() -> HTMLResponse:
        target = ENTERPRISE_UI_PATH if ENTERPRISE_UI_PATH.exists() else LEGACY_DASHBOARD_PATH
        return HTMLResponse(content=target.read_text(encoding="utf-8"))

    return app


app = create_app()
