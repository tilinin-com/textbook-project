""" data.result => bytea

Revision ID: 00030
Revises: 00020

Changes the `data.result` column from `text` to `bytea`. This allows to use orjson to serialize the result without utf-8 conversion.
"""

# ADR-0050: data.result text->bytea for orjson compatibility. See docs/adr/00050-store-data-columns-as-bytea-with-orjson.md.

from __future__ import annotations

from alembic import op

revision = "00030"
down_revision = "00020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE data ALTER COLUMN result TYPE bytea USING result::bytea;
        """
    )

def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE data ALTER COLUMN result TYPE text USING convert_from(result, 'UTF8');
        """
    )
