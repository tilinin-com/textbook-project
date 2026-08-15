"""Migrator entrypoint: a retry wrapper around `alembic upgrade head`.

Runs to completion on startup. Retries up to MIGRATION_RETRIES_COUNT times with
MIGRATION_RETRY_INTERVAL seconds between attempts (constant, no back-off), logging each
retry at WARNING and the final failure at CRITICAL before a non-zero exit.
See docs/mvp/requirements/configuration.md *Migrator* and docs/mvp/requirements/dependencies.md.
"""

from __future__ import annotations

import logging
import sys
import time

from project_library import env, log

logger = logging.getLogger("migrator")


def _run_upgrade() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config("/app/alembic.ini")
    command.upgrade(cfg, "head")


def main() -> int:
    log.setup("migrator")
    logger.info(
        "migrator starting",
        extra={
            "retries": env.MIGRATION_RETRIES_COUNT,
            "retry_interval": env.MIGRATION_RETRY_INTERVAL,
            "pg_host": env.PGHOST,
            "pg_port": env.PGPORT,
            "pg_database": env.PGDATABASE,
            "pg_user": env.PGUSER,
        },
    )

    attempts = env.MIGRATION_RETRIES_COUNT
    for attempt in range(1, attempts + 1):
        try:
            _run_upgrade()
        except Exception as exc:  # noqa: BLE001 - we classify+log all driver/Alembic errors
            error = f"{type(exc).__name__}: {exc}"
            if attempt < attempts:
                logger.warning(
                    "migration attempt failed; retrying",
                    extra={
                        "attempt": attempt,
                        "error": error,
                        "retry_interval": env.MIGRATION_RETRY_INTERVAL,
                    },
                )
                time.sleep(env.MIGRATION_RETRY_INTERVAL)
            else:
                logger.critical(
                    "migration failed permanently",
                    extra={"attempt": attempt, "error": error},
                )
                return 1
        else:
            logger.info("migration complete", extra={"attempt": attempt})
            return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
