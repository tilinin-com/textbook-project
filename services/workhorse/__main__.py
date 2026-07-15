"""Workhorse entrypoint.

Runs one asyncio event loop hosting (a) a minimal aiohttp app for /metrics +
health probes and (b) the background pgmq processing loop. On SIGTERM it sets a
shutdown flag and cancels any in-flight compute so the row is finalized as
"interrupted by worker shutdown" before the process exits 0. See
docs/mvp/requirements/workflows.md *Workhorse* and docs/mvp/requirements/deployment.md.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from aiohttp import web
from server import Worker, build_app

from project_library import env, log
from project_library.db import create_pool

logger = logging.getLogger("workhorse")


async def amain() -> None:
    log.setup("workhorse")
    logger.info("workhorse starting", extra=env.pool_startup_fields())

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
    worker = Worker(pool, shutdown)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, worker.request_shutdown)

    logger.info("workhorse ready", extra=env.pool_startup_fields())
    try:
        await worker.run()
    finally:
        await runner.cleanup()
        await pool.close()
        logger.info("workhorse shut down")


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()
