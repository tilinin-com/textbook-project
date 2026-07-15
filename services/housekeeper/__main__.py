"""Housekeeper entrypoint.

Runs one asyncio event loop hosting (a) a minimal aiohttp app for /metrics +
health probes and (b) the background retention sweep loop. See
docs/mvp/requirements/workflows.md *Housekeeper*.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from aiohttp import web
from server import Sweeper, build_app

from project_library import env, log
from project_library.db import create_pool

logger = logging.getLogger("housekeeper")


async def amain() -> None:
    log.setup("housekeeper")
    logger.info("housekeeper starting", extra=env.pool_startup_fields())

    pool = await create_pool(
        env.PG_DSN,
        min_size=env.PG_POOL_MIN_SIZE,
        max_size=env.PG_POOL_MAX_SIZE,
    )

    runner = web.AppRunner(build_app(), access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", env.HTTP_LISTEN_PORT)
    await site.start()

    shutdown = asyncio.Event()
    sweeper = Sweeper(pool, shutdown)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, sweeper.request_shutdown)

    logger.info("housekeeper ready", extra=env.pool_startup_fields())
    try:
        await sweeper.run()
    finally:
        await runner.cleanup()
        await pool.close()
        logger.info("housekeeper shut down")


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()
