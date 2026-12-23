"""FastAPI application factory.

Run with:  uvicorn backend.main:app --reload
Tests build isolated instances via ``create_app(db_path=...)``.
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import __version__
from backend.config import Settings, get_settings
from backend.database import connect, init_db
from backend.routers import admin, analytics, approvals, assistant, auth, integrations, tickets, workflows
from backend.security import RateLimiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, db_path: str | Path | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Enterprise AI Automation Hub API",
        description="Intelligent IT Operations & Workflow Automation Platform. "
                    "Educational portfolio project — synthetic data only.",
        version=__version__,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
        allow_methods=["*"], allow_headers=["*"],
    )

    path = Path(db_path) if db_path else settings.resolved_database_path()
    conn = connect(path)
    init_db(conn)
    app.state.db = conn
    app.state.settings = settings
    app.state.rate_limiter = RateLimiter()

    for module in (auth, tickets, workflows, approvals, assistant, analytics, integrations, admin):
        app.include_router(module.router)

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "version": __version__, "llm_provider": settings.llm_provider}

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)[:300]})

    @app.exception_handler(Exception)
    async def safe_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # Safe error messages: log details server-side, never leak internals.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    return app


app = create_app()
