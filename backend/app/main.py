"""FastAPI application factory.

Run locally:   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import admin, chat, health, session, voice
from app.config import Settings, get_settings
from app.container import Container, build_container
from app.logging_setup import configure_logging

logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 8_000_000  # a 5 MB image becomes ~6.7 MB of base64 text


def _content_security_policy(settings: Settings) -> str:
    ancestors = " ".join(["'self'", *settings.embed_origins])
    return "; ".join(
        [
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            "img-src 'self' data: blob: https://img.youtube.com",
            "media-src 'self' blob:",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            f"frame-ancestors {ancestors}",
        ]
    )


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.container = container or build_container(settings)
        yield

    docs = not settings.is_production
    app = FastAPI(
        title="HelloQ Support Assistant",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    if container is not None:
        app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Session-Token"],
    )

    csp = _content_security_policy(settings)

    @app.middleware("http")
    async def limit_body_and_add_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        declared = request.headers.get("content-length")
        if declared is None and "chunked" in request.headers.get("transfer-encoding", "").lower():
            # Without a length we cannot enforce the size limit, so refuse instead of buffering.
            return JSONResponse({"detail": "A Content-Length header is required."}, status_code=411)
        # PDF uploads from the dashboard may be larger than chat requests (images, audio).
        limit = (
            settings.max_upload_mb * 1024 * 1024 + 1_000_000
            if request.url.path == "/api/admin/documents"
            else MAX_BODY_BYTES
        )
        if declared and declared.isdigit() and int(declared) > limit:
            return JSONResponse({"detail": "Request is too large."}, status_code=413)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
        if not request.url.path.startswith(("/docs", "/openapi")):
            response.headers["Content-Security-Policy"] = csp
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    app.include_router(health.router)
    for router in (session.router, chat.router, voice.router, admin.router):
        app.include_router(router, prefix="/api")

    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index() -> HTMLResponse:
        return HTMLResponse(index_html, headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
