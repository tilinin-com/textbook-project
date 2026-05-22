"""Housekeeper. Periodically deletes finalized rows that are both
(a) older than MAX_DATA_AGE seconds, and (b) not among the MAX_DATA_COUNT
most-recent rows by received_at.

Rows with processing_stop IS NULL (status 'new' or 'processing') are never
deleted: SQL's NULL semantics naturally exclude them from the predicate.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from _shared.db import make_pool
from _shared.env import getenv_int, getenv_str

log = logging.getLogger("housekeeper")

DELETE_SQL = """
DELETE FROM data
WHERE processing_stop IS NOT NULL
  AND processing_stop < now() - make_interval(secs => $1)
  AND id NOT IN (
      SELECT id FROM data ORDER BY received_at DESC LIMIT $2
  )
"""


async def run() -> None:
    dsn = getenv_str("PG_DSN", "postgresql://app:app@postgres:5432/textbookproject")
    max_age = getenv_int("MAX_DATA_AGE", 3600)
    max_count = getenv_int("MAX_DATA_COUNT", 10)
    interval = getenv_int("DATA_POLL_INTERVAL", 300)

    log.info(
        "starting: MAX_DATA_AGE=%ss MAX_DATA_COUNT=%s DATA_POLL_INTERVAL=%ss",
        max_age, max_count, interval,
    )

    pool = await make_pool(dsn)
    stop = asyncio.Event()

    def _on_signal() -> None:
        log.info("shutdown signal received")
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _on_signal)

    try:
        while not stop.is_set():
            try:
                async with pool.acquire() as conn:
                    result = await conn.execute(DELETE_SQL, max_age, max_count)
                log.info("sweep: %s", result)
            except Exception:
                log.exception("sweep failed; continuing")
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
    finally:
        await pool.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
