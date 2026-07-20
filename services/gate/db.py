"""Gate's database access: the transactional INSERT + pgmq enqueue.

The row and the queue message either both appear or neither does (single
transaction). See docs/mvp/requirements/workflows.md *Gate*.
"""

from __future__ import annotations

import uuid

import asyncpg
from prometheus_client import Counter, Histogram

_INSERT_SQL = """
INSERT INTO data (
    received_at, processing_start, processing_stop,
    input, name, type, status, result, correlation_id
)
VALUES (now(), NULL, NULL, $1, $2, $3, 'new', NULL, $4)
RETURNING id
"""

DB_POOL_ACQUIRE_DURATION = Histogram(
    "gate_db_pool_acquire_duration_seconds",
    "Duration of database pool acquire.",
)
DB_POOL_ACQUIRE_ERRORS = Counter(
    "gate_db_pool_acquire_errors_total",
    "Number of database pool acquire errors.",
)

DB_OPERATION_DURATION = Histogram(
    "gate_db_operation_duration_seconds",
    "Duration of database operations.",
    ["context", "statement", "table"],
)
DB_OPERATION_ERRORS = Counter(
    "gate_db_operation_errors_total",
    "Number of database operation errors.",
    ["context", "statement", "table"],
)

PGMQ_OPERATION_DURATION = Histogram(
    "gate_pgmq_operation_duration_seconds",
    "Duration of PGMQ operations.",
    ["context", "statement", "queue"],
)
PGMQ_OPERATION_ERRORS = Counter(
    "gate_pgmq_operation_errors_total",
    "Number of PGMQ operation errors.",
    ["context", "statement", "queue"],
)


async def insert_and_enqueue(
    pool: asyncpg.Pool,
    *,
    input_json: bytes,
    name: str,
    type_: str,
    correlation_id: uuid.UUID,
) -> int:
    conn = None
    try:
        with DB_POOL_ACQUIRE_DURATION.time():
            conn = await pool.acquire(timeout=1)
    except Exception:
        DB_POOL_ACQUIRE_ERRORS.inc()
        raise

    try:
        async with conn.transaction():
            row_id = None
            try:
                with DB_OPERATION_DURATION.labels(context="new_task", statement="insert", table="data").time():
                    row_id: int = await conn.fetchval(_INSERT_SQL, input_json, name, type_, correlation_id)
            except Exception:
                DB_OPERATION_ERRORS.labels(context="new_task", statement="insert", table="data").inc()
                raise

            try:
                with PGMQ_OPERATION_DURATION.labels(context="new_task", statement="send", queue="new").time():
                    await conn.execute("SELECT pgmq.send('new', to_jsonb($1::bigint))", row_id)
            except Exception:
                PGMQ_OPERATION_ERRORS.labels(context="new_task", statement="send", queue="new").inc()
                raise

            return row_id
    finally:
        if conn is not None:
            await pool.release(conn)
