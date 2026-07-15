"""Alembic environment. Online migrations only, via the synchronous psycopg2 driver.

Deliberately does NOT call logging.fileConfig — the migrator's own project_library
logging setup owns the root logger. Runtime services use asyncpg; only Alembic uses
psycopg2 here. See docs/mvp/requirements/dependencies.md *migrator*.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

from project_library import env as appenv


# ADR-0040: consumes project_library.env.PG_DSN.
def _sqlalchemy_url() -> str:
    url = appenv.PG_DSN
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def run_migrations_online() -> None:
    connectable = create_engine(_sqlalchemy_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("offline migrations are not supported for textbook-project")

run_migrations_online()
