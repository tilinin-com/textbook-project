"""initial schema: data table, received_at index, pgmq 'new' queue

Revision ID: 00010
Revises: None

Creates everything the runtime needs in a single idempotent revision:
the `data` table (see docs/mvp/requirements/database_schema.md), the
`idx_data_received_at_desc` secondary index, and the pgmq `new` queue
via `pgmq.create('new')` (idempotent on its own). The DDL uses
`IF NOT EXISTS` so a partially-applied revision can be re-run cleanly.
"""
from __future__ import annotations

from alembic import op

from pathlib import Path

revision = "00010"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ADR-0020: pgmq vendored as raw SQL, not CREATE EXTENSION'd. See docs/adr/00020-vendor-pgmq-as-raw-sql-not-extension.md.
    # This is pgmq 1.11.1,
    # see https://github.com/pgmq/pgmq/tree/main/pgmq-extension/sql for versions history.

    try:
        pgmq_sql_file = Path(__file__).parent.joinpath("00010_pgmq-v1.11.1.sql")
        with pgmq_sql_file.open() as f:
            op.execute(f.read())
    except Exception as e:
        print(f"Error executing {pgmq_sql_file}: {e}")
        raise e

    op.execute("SELECT pgmq.create('new')")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS data (
            id               bigserial PRIMARY KEY,
            received_at      timestamptz NOT NULL DEFAULT now(),
            processing_start timestamptz,
            processing_stop  timestamptz,
            input            text NOT NULL,
            name             text NOT NULL,
            type             text NOT NULL,
            status           text NOT NULL,
            result           text,
            correlation_id   uuid NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_data_received_at_desc "
        "ON data (received_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_data_received_at_desc")
    op.execute("DROP TABLE IF EXISTS data")
    op.execute("DROP SCHEMA IF EXISTS pgmq CASCADE")
