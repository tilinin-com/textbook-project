"""asyncpg pool factory with a short retry loop.

Even though docker-compose `depends_on: condition: service_healthy` waits for
`pg_isready`, the database may still refuse the first one or two connections
immediately after the healthcheck passes. A handful of retries hides that race
from every consumer.
"""

from __future__ import annotations

import asyncio
import logging

import asyncpg

log = logging.getLogger(__name__)


async def make_pool(
    dsn: str,
    *,
    min_size: int = 1,
    max_size: int = 4,
    max_attempts: int = 20,
    base_delay: float = 0.5,
) -> asyncpg.Pool:
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await asyncpg.create_pool(
                dsn=dsn, min_size=min_size, max_size=max_size
            )
        except (OSError, asyncpg.PostgresError) as exc:
            last_exc = exc
            log.warning(
                "asyncpg.create_pool attempt %d/%d failed: %s",
                attempt, max_attempts, exc,
            )
            await asyncio.sleep(base_delay)
    assert last_exc is not None
    raise last_exc
