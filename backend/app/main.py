"""App factory. Serves the API under /api and, when built, the React app at /."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded

from app.ai.budget import Budget
from app.ai.providers import planner_model, summary_model
from app.api import router
from app.config import Settings, get_settings
from app.errors import AppError, app_error_handler
from app.limits import limiter, rate_limited_handler
from app.store import Store, sweeper

log = logging.getLogger("databot")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(sweeper(app.state.store))
        try:
            yield
        finally:
            task.cancel()

    app = FastAPI(title="dataBot", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.settings = settings
    app.state.store = Store(ttl_seconds=settings.dataset_ttl_minutes * 60)
    app.state.budget = Budget(settings.ai_daily_cap)
    app.state.planner = planner_model(settings)
    app.state.summarizer = summary_model(settings)
    app.state.limiter = limiter

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RateLimitExceeded, rate_limited_handler)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"code": "bad_request", "message": "The request was not in the expected shape."})

    @app.exception_handler(Exception)
    async def server_error(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")  # the error only: request bodies (file contents) are never logged
        return JSONResponse(status_code=500, content={"code": "server_error", "message": "Something went wrong on our side. Try again in a moment."})

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/config")
    def public_config() -> dict:
        """What the front end may know: which AI is in use and the limits it should state."""
        return {
            "planner": app.state.planner.label if app.state.planner else None,
            "summarizer": app.state.summarizer.label if app.state.summarizer else None,
            "max_upload_mb": settings.max_upload_mb,
            "max_rows": settings.max_rows,
            "ttl_minutes": settings.dataset_ttl_minutes,
        }

    app.include_router(router)

    dist = settings.static_dir
    if dist.is_dir():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse(status_code=404, content={"code": "not_found", "message": "No such API route."})
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
