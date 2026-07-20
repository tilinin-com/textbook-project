"""Housekeeper database access: the retention sweep.

Deletes finalized rows (processing_stop IS NOT NULL) outside the keep-set: the newest
MAX_DATA_COUNT rows by received_at among those finalized within MAX_DATA_AGE. In-flight
rows (processing_stop IS NULL) are never deleted. See ADR-0140 and
docs/mvp/requirements/workflows.md *Housekeeper*.
"""

from __future__ import annotations

import asyncpg
from prometheus_client import Counter, Histogram

DB_OPERATION_DURATION = Histogram(
    "housekeeper_db_operation_duration_seconds",
    "Duration of database operations.",
    ["context", "statement", "table"],
)
DB_OPERATION_ERRORS = Counter(
    "housekeeper_db_operation_errors_total",
    "Number of database operation errors.",
    ["context", "statement", "table"],
)

_SWEEP_SQL = """
WITH keep_safe AS (
    SELECT id FROM data WHERE processing_stop > now() - make_interval(secs => $1) ORDER BY received_at DESC LIMIT $2
)
DELETE FROM data d
WHERE d.processing_stop IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM keep_safe k WHERE k.id = d.id
  )
"""


def _affected(status_tag: str) -> int:
    """Parse the row count out of an asyncpg command tag like 'DELETE 3'."""
    return int(status_tag.rsplit(" ", 1)[-1])


async def sweep(pool: asyncpg.Pool, max_data_age: int, max_data_count: int) -> int:
    try:
        with DB_OPERATION_DURATION.labels(context="sweep", statement="delete", table="data").time():
            tag = await pool.execute(_SWEEP_SQL, max_data_age, max_data_count)
    except Exception:
        DB_OPERATION_ERRORS.labels(context="sweep", statement="delete", table="data").inc()
        raise
    return _affected(tag)
