"""Typed environment-variable helpers and resolved configuration.

Every service reads its configuration from the process environment at startup. The
defaults here mirror docs/mvp/requirements/configuration.md; compose overrides them per service.
"""

from __future__ import annotations

import os


def get_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def get_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return int(value)


def get_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return float(value)


# ADR-0040: PG_DSN is assembled from discrete PGHOST, PGPORT, PGUSER, PGPASSWORD, and PGDATABASE
# environment variables, rather than being read directly from the environment. See
# docs/adr/00040-assemble-pg-dsn-from-discrete-env-vars.md.
# ADR-0150: Non-empty PGSSLMODE and PGSSLROOTCERT are appended to that DSN as sslmode and sslrootcert.
# RDS sets verify-full and /opt/aws/rds/global-bundle.pem. Unset leaves the DSN with no query string. See
# docs/adr/00150-append-optional-amazon-rds-tls-parameters-to-the-computed-pg-dsn.md.
# --- Shared across services ---------------------------------------------------
PGHOST = get_str("PGHOST", "postgres")
PGPORT = get_int("PGPORT", 5432)
PGUSER = get_str("PGUSER", "app")
PGPASSWORD = get_str("PGPASSWORD", "app")
PGDATABASE = get_str("PGDATABASE", "textbookproject")
PG_DSN = f"postgresql://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{PGDATABASE}"

PGSSLMODE = get_str("PGSSLMODE", None)
PGSSLROOTCERT = get_str("PGSSLROOTCERT", None)
pg_dsn_args = []
if PGSSLMODE:
    pg_dsn_args.append(f"sslmode={PGSSLMODE}")
if PGSSLROOTCERT:
    pg_dsn_args.append(f"sslrootcert={PGSSLROOTCERT}")
if pg_dsn_args:
    PG_DSN += f"?{'&'.join(pg_dsn_args)}"

GATE_URL = get_str("GATE_URL", "http://gate:5000")
HTTP_LISTEN_PORT = get_int("HTTP_LISTEN_PORT", 5000)
LOG_FORMAT = get_str("LOG_FORMAT", "json")
LOG_LEVEL = get_str("LOG_LEVEL", "INFO")
CLIENT_MAX_BODY_SIZE = get_int("CLIENT_MAX_BODY_SIZE", 16 * 1024 * 1024)
PG_POOL_MIN_SIZE = get_int("PG_POOL_MIN_SIZE", 1)
PG_POOL_MAX_SIZE = get_int("PG_POOL_MAX_SIZE", 10)

# --- Migrator -----------------------------------------------------------------
MIGRATION_RETRY_INTERVAL = get_float("MIGRATION_RETRY_INTERVAL", 10.0)
MIGRATION_RETRIES_COUNT = get_int("MIGRATION_RETRIES_COUNT", 5)

# --- Workhorse ----------------------------------------------------------------
WORKHORSE_POLL_INTERVAL = get_float("WORKHORSE_POLL_INTERVAL", 3.0)
WORKHORSE_DEFAULT_PROCESSING_TIMEOUT = get_float("WORKHORSE_DEFAULT_PROCESSING_TIMEOUT", 60.0)
WORKHORSE_VT_MARGIN = get_float("WORKHORSE_VT_MARGIN", 10.0)

# --- Housekeeper --------------------------------------------------------------
MAX_DATA_AGE = get_int("MAX_DATA_AGE", 3600)
MAX_DATA_COUNT = get_int("MAX_DATA_COUNT", 10)
DATA_POLL_INTERVAL = get_float("DATA_POLL_INTERVAL", 300.0)

# --- Reception ----------------------------------------------------------------
RECEPTION_REFRESH_INTERVAL_MS = get_int("RECEPTION_REFRESH_INTERVAL_MS", 3000)


def pool_startup_fields() -> dict[str, object]:
    """Common fields included in each service's startup log line."""
    return {
        "listen_port": HTTP_LISTEN_PORT,
        "log_format": LOG_FORMAT,
        "log_level": LOG_LEVEL,
        "pg_pool_min_size": PG_POOL_MIN_SIZE,
        "pg_pool_max_size": PG_POOL_MAX_SIZE,
    }
