"""initial schema: data table + pgmq 'new' queue

Revision ID: 0001
Revises:
Create Date: 2026-05-22
"""

from alembic import op


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS data (
            id                bigserial PRIMARY KEY,
            received_at       timestamptz NOT NULL DEFAULT now(),
            processing_start  timestamptz,
            processing_stop   timestamptz,
            input             text        NOT NULL,
            name              text        NOT NULL,
            type              text        NOT NULL,
            status            text        NOT NULL,
            result            text
        );
        """
    )
    # pgmq.create is itself idempotent.
    op.execute("SELECT pgmq.create('new')")


def downgrade() -> None:
    op.execute("SELECT pgmq.drop_queue('new')")
    op.execute("DROP TABLE IF EXISTS data")
