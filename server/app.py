"""FastAPI application factory: the local API plus the built web client (web/dist)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from server.api.library import router as library_router
from server.api.filters import router as filters_router
from server.api.dashboard import router as dashboard_router
from server.api.matches import router as matches_router
from server.api.settings import router as settings_router
from server.api.imports import router as imports_router
from server.api.jobs import router as jobs_router
from server.api.system import router as system_router
from server.api.profiles import router as profiles_router
from server.api.accounts import router as accounts_router
from server.security import LocalSecurityMiddleware, new_token
from server.services.events import EventHub
from server.services.cache import DemoLRU
from server.services.dashstats import StatsQueue
from server.services.jobs import JobManager


def _web_dist_dir() -> Path:
    """Resolve the Vite build in source and PyInstaller one-file layouts."""
    frozen_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    candidates = (frozen_root / "web" / "dist", Path(__file__).resolve().parents[1] / "web" / "dist")
    return next((path for path in candidates if (path / "index.html").is_file()), candidates[0])


def create_app(*, token: str | None = None) -> FastAPI:
    """Create the local API without starting a server."""
    demo_cache = DemoLRU(maxsize=3, workers=2)
    jobs = JobManager(workers=2)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            demo_cache.close()
            jobs.close()

    app = FastAPI(
        title="CS2 AimAudit API",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.api_token = token or new_token()
    app.state.event_hub = EventHub()
    app.state.demo_cache = demo_cache
    app.state.jobs = jobs
    app.state.stats_queue = StatsQueue()
    app.add_middleware(LocalSecurityMiddleware)
    app.include_router(system_router)
    app.include_router(profiles_router)
    app.include_router(library_router)
    app.include_router(filters_router)
    app.include_router(dashboard_router)
    app.include_router(matches_router)
    app.include_router(settings_router)
    app.include_router(imports_router)
    app.include_router(jobs_router)
    app.include_router(accounts_router)

    web_dist = _web_dist_dir()
    web_index = web_dist / "index.html"
    assets_dir = web_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="web-assets")

    @app.get("/", include_in_schema=False)
    def web_index_page():
        if not web_index.is_file():
            return JSONResponse({"message": "React build not found; run the web build first."}, status_code=503)
        return FileResponse(web_index)

    @app.get("/{full_path:path}", include_in_schema=False)
    def web_spa_fallback(full_path: str):
        if full_path.startswith("api/") or not web_index.is_file():
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(web_index)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            {"code": f"http_{exc.status_code}", "message": str(exc.detail)},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            {"code": "validation_error", "message": "Request validation failed", "details": exc.errors()},
            status_code=422,
        )

    return app
