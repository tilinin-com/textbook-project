"""initial schema: data table, received_at index, pgmq 'new' queue

Revision ID: 00010
Revises: None

Creates everything the runtime needs in a single idempotent revision:
the `data` table (see requirements/database_schema.md), the
`idx_data_received_at_desc` secondary index, and the pgmq `new` queue
via `pgmq.create('new')` (idempotent on its own). The DDL uses
`IF NOT EXISTS` so a partially-applied revision can be re-run cleanly.
"""

from __future__ import annotations

from alembic import op

revision = "00010"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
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
    op.execute("SELECT pgmq.create('new')")


def downgrade() -> None:
    op.execute("SELECT pgmq.drop_queue('new')")
    op.execute("DROP INDEX IF EXISTS idx_data_received_at_desc")
    op.execute("DROP TABLE IF EXISTS data")
