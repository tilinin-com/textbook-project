---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Bootstrap Postgres role via swiss-army-knife

## Context and Problem Statement

Postgres now boots as generic superuser `postgres/postgres/postgres` (from `docker-compose.yml` `ROOT_PGUSER`/`ROOT_PGPASSWORD`/`ROOT_PGDATABASE`) rather than MVP's `app/app/textbookproject`. A new `create_db_user` compose service built from `services/swiss-army-knife/` runs `create-postgresql-user-and-db` to create the `app` role and `textbookproject` database before `migrator` runs.

## Decision

Bootstrap the `app` role and database with a dedicated one-shot sidecar service instead of baking `POSTGRES_USER=app` into the Postgres service's own environment.

**Non-goals:** This ADR does not govern runtime service connectivity — see [ADR-0040](00040-assemble-pg-dsn-from-discrete-env-vars.md) for the `PG*` contract used after bootstrap.

## Consequences

* Good, because the vanilla `postgres:18.4-trixie` image is used unmodified — no custom entrypoint scripts baked into a Postgres image layer
* Bad, because there is an extra compose service and extra startup latency (`INITDB_TIMEOUT: 60`) in the dependency chain before `migrator` can run
* Neutral, because the script is idempotent (checks `pg_user`/`pg_database` before creating) so re-runs on existing volumes are safe

## Implementation Plan

* **Affected paths**: `docker-compose.yml` (`create_db_user` service), `services/swiss-army-knife/`
* **Configuration**: `ROOT_PGUSER`, `ROOT_PGPASSWORD`, `ROOT_PGDATABASE`, `INITDB_TIMEOUT` env vars — bootstrap-only, never used by runtime services
* **Patterns to follow**: `create_db_user` depends on `postgres` healthy; `migrator` depends on `create_db_user` completed successfully
* **Patterns to avoid**: Do not set `POSTGRES_USER=app` on the postgres service — that was the MVP pattern, replaced by this bootstrap

### Verification

- [ ] `docker compose up` succeeds from a cold volume
- [ ] `psql -U app -d textbookproject -c 'select 1'` succeeds after `create_db_user` completes
- [ ] Re-running `docker compose up` against an existing `pgdata` volume does not error

## Alternatives Considered

* **MVP pattern (`POSTGRES_USER=app` on postgres service)**: Rejected because it couples app-role creation to the Postgres image's first-boot init and conflicts with using an unmodified vanilla image with a generic superuser.

## More Information

* MVP baseline: [`docs/mvp/requirements/deployment.md`](../mvp/requirements/deployment.md)
* Related: [ADR-0040](00040-assemble-pg-dsn-from-discrete-env-vars.md) for runtime `PG*` vars vs `ROOT_PG*` bootstrap vars
