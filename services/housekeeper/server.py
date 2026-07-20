"""Housekeeper core: the periodic retention sweep loop plus the minimal aiohttp
app that serves /metrics + health probes alongside it.

A single asyncio event loop runs both halves in one process; both register against
the default Prometheus REGISTRY. See docs/mvp/requirements/workflows.md *Housekeeper* and
docs/mvp/requirements/observability.md *Metrics*.
"""

from __future__ import annotations

import asyncio
import logging
import time

from aiohttp import web
from prometheus_client import GC_COLLECTOR, PLATFORM_COLLECTOR, PROCESS_COLLECTOR, REGISTRY, Counter

import db
from project_library import env
from project_library.log import access_log_middleware
from project_library.metrics import register_default_routes

logger = logging.getLogger("housekeeper")

# Disable generic prometheus_client collectors (GC, platform, process).
REGISTRY.unregister(GC_COLLECTOR)
REGISTRY.unregister(PLATFORM_COLLECTOR)
REGISTRY.unregister(PROCESS_COLLECTOR)

SWEEPS = Counter(
    "housekeeper_sweeps_total",
    "Number of sweep iterations completed.",
)
ROWS_DELETED = Counter(
    "housekeeper_rows_deleted_total",
    "Cumulative rows deleted from the data table.",
)


class Sweeper:
    def __init__(self, pool, shutdown: asyncio.Event) -> None:
        self.pool = pool
        self.shutdown = shutdown

    def request_shutdown(self) -> None:
        logger.info("shutdown requested")
        self.shutdown.set()

    async def run(self) -> None:
        while not self.shutdown.is_set():
            await self._sweep_once()
            try:
                await asyncio.wait_for(self.shutdown.wait(), env.DATA_POLL_INTERVAL)
            except (asyncio.TimeoutError, TimeoutError):
                pass
        logger.info("sweep loop exited")

    async def _sweep_once(self) -> None:
        start = time.monotonic()
        try:
            deleted = await db.sweep(self.pool, env.MAX_DATA_AGE, env.MAX_DATA_COUNT)
        except Exception:
            SWEEPS.inc()
            logger.exception("sweep failed")
            return
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        SWEEPS.inc()
        ROWS_DELETED.inc(deleted)
        logger.info(
            "sweep completed",
            extra={"rows_deleted": deleted, "duration_ms": duration_ms},
        )


def build_app() -> web.Application:
    app = web.Application(middlewares=[access_log_middleware])
    register_default_routes(app)
    return app
