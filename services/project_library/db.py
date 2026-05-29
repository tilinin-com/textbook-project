"""asyncpg connection-pool helper. No ORM; raw SQL everywhere."""

from __future__ import annotations

import asyncpg


async def create_pool(
    dsn: str,
    *,
    min_size: int,
    max_size: int,
    **kwargs,
) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=dsn,
        min_size=min_size,
        max_size=max_size,
        **kwargs,
    )
