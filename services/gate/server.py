"""Gate aiohttp app factory: middleware wiring, asyncpg pool lifecycle, routes.

See docs/mvp/requirements/http_api.md, docs/mvp/requirements/workflows.md *Gate*, and
docs/mvp/requirements/observability.md.
"""

from __future__ import annotations

import logging

import handlers
from aiohttp import web

from project_library import env
from project_library.correlation import correlation_id_middleware
from project_library.db import create_pool
from project_library.log import access_log_middleware
from project_library.metrics import register_default_routes

logger = logging.getLogger("gate")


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
            access_log_middleware,
            body_size_limit_middleware,
        ],
    )
    app.router.add_put("/submit", handlers.submit)
    register_default_routes(app)
    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app
