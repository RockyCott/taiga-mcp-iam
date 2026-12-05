"""ASGI entry point combining Streamable HTTP MCP and protected browser routes."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import structlog
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastmcp.utilities.lifespan import combine_lifespans
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from taiga_mcp.bootstrap import build_container
from taiga_mcp.config.logging import configure_logging
from taiga_mcp.config.settings import get_settings
from taiga_mcp.presentation.http.preview_routes import (
    router as preview_router,
)
from taiga_mcp.presentation.http.routes import create_router
from taiga_mcp.presentation.http.web.api_docs import mount_api_docs
from taiga_mcp.presentation.mcp.server import create_mcp_server

settings = get_settings()
configure_logging(settings.log_level)
container = build_container(settings)
mcp = create_mcp_server(container.services, container.auth)
mcp_app = mcp.http_app(
    path="/mcp",
    transport="http",
    stateless_http=True,
    json_response=True,
    host_origin_protection=True,
    allowed_hosts=settings.allowed_hosts,
    allowed_origins=settings.allowed_origins,
)


@asynccontextmanager
async def application_lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await container.close()


app = FastAPI(
    title="Taiga MCP multiusuario",
    version="0.1.0",
    lifespan=combine_lifespans(
        application_lifespan,
        mcp_app.lifespan,
    ),
    docs_url=None,
    redoc_url=None,
    openapi_url=None if settings.environment == "production" else "/openapi.json",
)

if settings.environment != "production":
    mount_api_docs(app)

app.include_router(create_router(container.services, container.auth))

# Taiga MCP IAM browser assets.
WEB_DIR = Path(__file__).resolve().parent / "presentation" / "http" / "web"

app.mount(
    "/static/ui",
    StaticFiles(directory=WEB_DIR / "static"),
    name="portal-static",
)


if settings.environment == "development":
    app.include_router(preview_router)

# Mount the complete MCP ASGI application.
# Keep this catch-all mount after the specific routes.
app.mount("/", mcp_app)


class SecurityMiddleware(BaseHTTPMiddleware):
    """Add request IDs, payload bounds, security headers, and per-replica IP rate limits."""

    def __init__(self, asgi_app: Any) -> None:
        super().__init__(asgi_app)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or __import__("uuid").uuid4().hex
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > 1_048_576:
            return JSONResponse(
                {
                    "error": "payload_too_large",
                    "message": "The request body is too large.",
                    "request_id": request_id,
                },
                status_code=413,
            )
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        async with self._lock:
            hits = self._hits[client]
            while hits and hits[0] < now - 60:
                hits.popleft()
            if len(hits) >= settings.rate_limit_per_minute:
                return JSONResponse(
                    {
                        "error": "rate_limited",
                        "message": "The request rate limit was exceeded.",
                        "request_id": request_id,
                    },
                    status_code=429,
                )
            hits.append(now)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            structlog.get_logger().exception(
                "request_failed", request_id=request_id, path=request.url.path
            )
            raise
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        structlog.get_logger().info(
            "request_complete",
            request_id=request_id,
            path=request.url.path,
            method=request.method,
            status=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
        return response


app.add_middleware(SecurityMiddleware)


def run() -> None:
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        access_log=False,
        proxy_headers=True,
        forwarded_allow_ips=",".join(settings.trusted_proxy_ips),
        root_path=settings.root_path,
    )


if __name__ == "__main__":
    run()
