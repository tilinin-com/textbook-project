"""Gate's database access: the transactional INSERT + pgmq enqueue.

The row and the queue message either both appear or neither does (single
transaction). See docs/mvp/requirements/workflows.md *Gate*.
"""

from __future__ import annotations

import uuid

import asyncpg

_INSERT_SQL = """
INSERT INTO data (
    received_at, processing_start, processing_stop,
    input, name, type, status, result, correlation_id
)
VALUES (now(), NULL, NULL, $1, $2, $3, 'new', NULL, $4)
RETURNING id
"""


async def insert_and_enqueue(
    pool: asyncpg.Pool,
    *,
    input_json: bytes,
    name: str,
    type_: str,
    correlation_id: uuid.UUID,
) -> int:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row_id: int = await conn.fetchval(_INSERT_SQL, input_json, name, type_, correlation_id)
            await conn.execute("SELECT pgmq.send('new', to_jsonb($1::bigint))", row_id)
    return row_id
