"""Housekeeper database access: the retention sweep.

Deletes finalized rows older than MAX_DATA_AGE or not in the latest MAX_DATA_COUNT rows
(ordered by received_at). Rows with processing_stop IS NULL (status new /
processing) are excluded by SQL's NULL comparison semantics — they are never deleted.
See docs/mvp/requirements/workflows.md *Housekeeper*.
"""

from __future__ import annotations

import asyncpg

_SWEEP_SQL = """
DELETE FROM data
WHERE processing_stop < now() - make_interval(secs => $1)
  OR id NOT IN (
    SELECT id FROM data ORDER BY received_at DESC LIMIT $2
  )
"""


def _affected(status_tag: str) -> int:
    """Parse the row count out of an asyncpg command tag like 'DELETE 3'."""
    return int(status_tag.rsplit(" ", 1)[-1])


async def sweep(pool: asyncpg.Pool, max_data_age: int, max_data_count: int) -> int:
    tag = await pool.execute(_SWEEP_SQL, max_data_age, max_data_count)
    return _affected(tag)
