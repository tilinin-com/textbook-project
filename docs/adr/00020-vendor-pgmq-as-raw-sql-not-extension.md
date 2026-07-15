---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Vendor pgmq as raw SQL, not extension

## Context and Problem Statement

The MVP baseline used a custom `services/postgres/` Dockerfile that compiled pgmq `v1.11.0` from source and ran `CREATE EXTENSION pgmq`. That directory no longer exists. `docker-compose.yml` now uses vanilla `postgres:18.4-trixie` (was `17-trixie`), and pgmq `v1.11.1` ships as a ~2100-line raw SQL file (`services/migrator/versions/00010_pgmq-v1.11.1.sql`) executed by `services/migrator/versions/00010_initial.py` via `op.execute(f.read())`. `pg_extension` never contains a `pgmq` row — it is a schema of plain functions.

## Decision Drivers

* No compiled-extension coupling to a specific Postgres major version or build toolchain
* Ability to bump Postgres minor/major versions by only swapping the base image tag
* Willingness to accept "not a real Postgres extension" (no `pg_extension` row, no `ALTER EXTENSION` upgrade path) as a tradeoff

## Considered Options

* Keep the custom Dockerfile compiling pgmq from source into a real extension
* Vendor pgmq's raw SQL and run it as an idempotent Alembic revision against a vanilla image (chosen)
* Wait for or require an official prebuilt pgmq-enabled image for `postgres:18.4-trixie`

## Decision Outcome

Chosen option: "Vendor pgmq's raw SQL and run it as an idempotent Alembic revision against a vanilla image", because it decouples the Postgres version bump from a source-compile step and keeps the whole install path inside Alembic's existing revision history (single source of truth for schema state).

### Consequences

* Good, because `docker-compose.yml` no longer needs a custom-built Postgres image
* Bad, because pgmq upgrades now mean manually vendoring a new raw-SQL dump instead of `ALTER EXTENSION pgmq UPDATE`
* Neutral, because `pg_extension` will never show `pgmq` — any future tooling or monitoring that assumes `CREATE EXTENSION pgmq` needs updating

## Implementation Plan

* **Affected paths**: `services/migrator/versions/00010_initial.py`, `services/migrator/versions/00010_pgmq-v1.11.1.sql`, `docker-compose.yml` (`postgres.image`)
* **Patterns to follow**: pgmq version bumps go through a new numbered Alembic revision that replaces the vendored `.sql` file, never a live `ALTER`
* **Patterns to avoid**: Do not add `CREATE EXTENSION pgmq` anywhere — it will fail against the vanilla image's available extension set

### Verification

- [ ] `SELECT * FROM pg_extension WHERE extname='pgmq'` returns zero rows on a fresh `docker compose up`
- [ ] `services/postgres/` does not exist
- [ ] `docker-compose.yml` `postgres.image` starts with `postgres:` (not a custom build)

## Pros and Cons of the Options

### Keep custom Dockerfile with compiled extension

* Good, because pgmq appears in `pg_extension` and standard extension upgrade paths apply
* Bad, because every Postgres major bump requires rebuilding the image and recompiling pgmq against new server dev headers

### Vendor raw SQL via Alembic (chosen)

* Good, because Postgres image swaps are decoupled from pgmq compilation; schema state lives in migration history
* Bad, because pgmq upgrades are manual SQL vendoring, not `ALTER EXTENSION`
* Neutral, because monitoring tools expecting a real extension row need different checks

### Official prebuilt pgmq-enabled image

* Good, because no custom build and real extension semantics
* Bad, because no such image was available or pinned for `postgres:18.4-trixie` at decision time; adds external image dependency

## More Information

* MVP baseline: [`docs/mvp/requirements/requirements.md`](../mvp/requirements/requirements.md) *Service inventory* (custom `services/postgres/` image)
* Code reference: `# ADR-0020` in `services/migrator/versions/00010_initial.py`
