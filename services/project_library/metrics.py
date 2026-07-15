"""Prometheus /metrics endpoint and the /livez /readyz /startupz health probes.

Identical across all four custom services. Uses the default global REGISTRY so a single
process (e.g. workhorse: HTTP server + background loop) exposes aggregated metrics.
See docs/mvp/requirements/observability.md *Metrics* and *Health probes*.
"""

from __future__ import annotations

import logging

from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

_logger = logging.getLogger("metrics")


async def metrics_handler(request: web.Request) -> web.Response:
    try:
        body = generate_latest(REGISTRY)
    except Exception:
        _logger.exception("failed to generate metrics")
        raise
    return web.Response(body=body, headers={"Content-Type": CONTENT_TYPE_LATEST})


async def livez_handler(request: web.Request) -> web.Response:
    return web.Response(text="ok\n")


async def readyz_handler(request: web.Request) -> web.Response:
    return web.Response(text="ok\n")


async def startupz_handler(request: web.Request) -> web.Response:
    return web.Response(text="ok\n")


def register_default_routes(app: web.Application) -> None:
    """Attach /metrics and the three health probes to an aiohttp app."""
    app.router.add_get("/metrics", metrics_handler)
    app.router.add_get("/livez", livez_handler)
    app.router.add_get("/readyz", readyz_handler)
    app.router.add_get("/startupz", startupz_handler)
