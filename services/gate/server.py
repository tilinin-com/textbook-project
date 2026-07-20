"""Gate aiohttp app factory: middleware wiring, asyncpg pool lifecycle, routes.

See docs/mvp/requirements/http_api.md, docs/mvp/requirements/workflows.md *Gate*, and
docs/mvp/requirements/observability.md.
"""

from __future__ import annotations

import logging
import time

import handlers
from aiohttp import web
from prometheus_client import (
    GC_COLLECTOR,
    PLATFORM_COLLECTOR,
    PROCESS_COLLECTOR,
    REGISTRY,
    Counter,
    Histogram,
)

from project_library import env
from project_library.correlation import correlation_id_middleware
from project_library.db import create_pool
from project_library.log import PROBE_PATHS, access_log_middleware
from project_library.metrics import register_default_routes

logger = logging.getLogger("gate")

# Disable generic prometheus_client collectors (GC, platform, process).
REGISTRY.unregister(GC_COLLECTOR)
REGISTRY.unregister(PLATFORM_COLLECTOR)
REGISTRY.unregister(PROCESS_COLLECTOR)

HTTP_REQUESTS = Counter(
    "gate_http_requests_total",
    "HTTP requests by path, method and status",
    ["path", "method", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "gate_http_request_duration_seconds",
    "Request latency by path and method",
    ["path", "method"],
)


@web.middleware
async def metrics_middleware(request: web.Request, handler):
    start = time.monotonic()
    try:
        response = await handler(request)
        status = response.status
    except web.HTTPException as exc:
        status = exc.status
        _record(request, status, start)
        raise
    except Exception:
        _record(request, 500, start)
        raise
    _record(request, status, start)
    return response


def _record(request: web.Request, status: int, start: float) -> None:
    path = _route_template(request)
    if path is None or path in PROBE_PATHS:
        return
    duration = time.monotonic() - start
    HTTP_REQUESTS.labels(path=path, method=request.method, status=str(status)).inc()
    HTTP_REQUEST_DURATION.labels(path=path, method=request.method).observe(duration)


def _route_template(request: web.Request) -> str | None:
    match_info = request.match_info
    if match_info is None or match_info.route.resource is None:
        return None
    canonical = match_info.route.resource.canonical
    return canonical


@web.middleware
async def body_size_limit_middleware(request: web.Request, handler):
    """Rewrite aiohttp's plain-text 413 into the project's JSON error shape."""
    try:
        return await handler(request)
    except web.HTTPRequestEntityTooLarge:
        return web.json_response(
            {"error": f"request body exceeds {env.CLIENT_MAX_BODY_SIZE} bytes"},
            status=413,
        )


async def _on_startup(app: web.Application) -> None:
    app["pool"] = await create_pool(
        env.PG_DSN,
        min_size=env.PG_POOL_MIN_SIZE,
        max_size=env.PG_POOL_MAX_SIZE,
    )
    logger.info("gate ready", extra=env.pool_startup_fields())


async def _on_cleanup(app: web.Application) -> None:
    pool = app.get("pool")
    if pool is not None:
        await pool.close()
    logger.info("gate shut down")


def build_app() -> web.Application:
    app = web.Application(
        client_max_size=env.CLIENT_MAX_BODY_SIZE,
        middlewares=[
            correlation_id_middleware,
            metrics_middleware,
            access_log_middleware,
            body_size_limit_middleware,
        ],
    )
    app.router.add_put("/submit", handlers.submit)
    register_default_routes(app)
    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app
