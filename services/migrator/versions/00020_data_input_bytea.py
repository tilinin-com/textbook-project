""" data.input => bytea

Revision ID: 00020
Revises: 00010

Changes the `data.input` column from `text` to `bytea`. This allows to use orjson to serialize the input without utf-8 conversion.
"""

# ADR-0050: data.input text->bytea for orjson compatibility. See docs/adr/00050-store-data-columns-as-bytea-with-orjson.md.

from __future__ import annotations

from alembic import op

revision = "00020"
down_revision = "00010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE data ALTER COLUMN input TYPE bytea USING input::bytea;
        """
    )

def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE data ALTER COLUMN input TYPE text USING convert_from(input, 'UTF8');
        """
    )
