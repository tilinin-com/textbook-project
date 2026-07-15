"""Workhorse database access: pgmq queue ops + the data-row status state machine.

All status UPDATEs are conditional on the expected current status so concurrent
replicas (and abandonment recovery) never clobber a finalized row. See
docs/mvp/requirements/workflows.md *Workhorse*.
"""

from __future__ import annotations

import asyncpg

QUEUE = "new"


def _affected(status_tag: str) -> int:
    """Parse the row count out of an asyncpg command tag like 'UPDATE 1'."""
    return int(status_tag.rsplit(" ", 1)[-1])


async def read_message(pool: asyncpg.Pool, vt_seconds: int) -> asyncpg.Record | None:
    return await pool.fetchrow(
        "SELECT msg_id, message FROM pgmq.read($1, $2, 1)", QUEUE, vt_seconds
    )


async def delete_message(pool: asyncpg.Pool, msg_id: int) -> None:
    await pool.execute("SELECT pgmq.delete($1, $2::bigint)", QUEUE, msg_id)


async def set_vt(pool: asyncpg.Pool, msg_id: int, vt_seconds: int) -> None:
    await pool.execute(
        "SELECT pgmq.set_vt($1::text, $2::bigint, $3::integer)", QUEUE, msg_id, vt_seconds
    )


async def get_row(pool: asyncpg.Pool, data_id: int) -> asyncpg.Record | None:
    return await pool.fetchrow(
        "SELECT id, status, type, input, correlation_id FROM data WHERE id = $1", data_id
    )


async def mark_processing(pool: asyncpg.Pool, data_id: int) -> bool:
    tag = await pool.execute(
        "UPDATE data SET status='processing', processing_start=now() WHERE id=$1 AND status='new'",
        data_id,
    )
    return _affected(tag) > 0


async def mark_abandoned(pool: asyncpg.Pool, data_id: int) -> bool:
    tag = await pool.execute(
        "UPDATE data SET status='error', result='{\"error\":\"abandoned after timeout\"}', "
        "processing_stop=now() WHERE id=$1 AND status='processing'",
        data_id,
    )
    return _affected(tag) > 0


async def finalize(pool: asyncpg.Pool, data_id: int, status: str, result_json: str) -> bool:
    tag = await pool.execute(
        "UPDATE data SET status=$1, result=$2, processing_stop=now() "
        "WHERE id=$3 AND status='processing'",
        status,
        result_json,
        data_id,
    )
    return _affected(tag) > 0
