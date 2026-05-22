"""Alembic environment. Uses psycopg (sync) since migrator is short-lived."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import engine_from_config, pool


def _dsn() -> str:
    dsn = os.environ.get(
        "PG_DSN", "postgresql://app:app@postgres:5432/textbookproject"
    )
    # Alembic/SQLAlchemy use the psycopg3 driver via the explicit prefix.
    if dsn.startswith("postgresql+asyncpg://"):
        dsn = "postgresql+psycopg://" + dsn[len("postgresql+asyncpg://") :]
    elif dsn.startswith("postgresql://"):
        dsn = "postgresql+psycopg://" + dsn[len("postgresql://") :]
    return dsn


config = context.config
config.set_main_option("sqlalchemy.url", _dsn())


def run_migrations_offline() -> None:
    context.configure(url=config.get_main_option("sqlalchemy.url"), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
