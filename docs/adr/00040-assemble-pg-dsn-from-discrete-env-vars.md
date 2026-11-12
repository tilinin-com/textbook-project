---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Assemble PG DSN from discrete env vars

## Context and Problem Statement

The MVP read `PG_DSN` directly from the environment ([`docs/mvp/requirements/configuration.md`](../mvp/requirements/configuration.md)). `services/project_library/env.py` now assembles it from five discrete vars (`PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`), each with its own default.

## Decision

Every service configures Postgres connectivity via five discrete `PG*` vars; `PG_DSN` is a computed constant in `project_library.env`, not a settable environment variable.

**Non-goals:** This ADR does not cover bootstrap superuser vars (`ROOT_PG*`) — see [ADR-0030](00030-bootstrap-postgres-role-via-swiss-army-knife.md).

## Consequences

* Good, because compose and deployment configs (and Kubernetes secrets) can inject username, password, and host independently instead of templating one connection-string secret
* Bad, because there are two names for related configuration (`ROOT_PG*` for bootstrap vs `PG*` for runtime) that must not be confused
* Neutral, because `migrator/env.py` consumes the computed `PG_DSN` via `project_library.env` — no separate env-var contract for migrator

## Implementation Plan

* **Affected paths**: `services/project_library/env.py` (definition), `services/migrator/env.py` (consumes `PG_DSN` for the psycopg2 URL rewrite)
* **Patterns to follow**: All services import `PG_DSN` from `project_library.env` or via `from project_library import env`
* **Patterns to avoid**: Do not reintroduce a raw `PG_DSN` environment variable read anywhere — it must always be derived in `project_library.env`

### Verification

- [ ] `grep -rn "PG_DSN" services/ --include='*.py' | grep -v project_library/env.py` shows only read-usages of the computed constant, never `os.environ.get("PG_DSN")`

## Alternatives Considered

* **Single `PG_DSN` env var (MVP)**: Rejected because discrete vars simplify secret injection in compose and Helm without string templating.

## More Information

* Related: [ADR-0030](00030-bootstrap-postgres-role-via-swiss-army-knife.md) for `ROOT_PG*` bootstrap vars
* Code reference: `# ADR-0040` in `services/project_library/env.py`
* 2026-11-12: [ADR-0150](00150-append-optional-amazon-rds-tls-parameters-to-the-computed-pg-dsn.md) extends this DSN with optional `PGSSLMODE` and `PGSSLROOTCERT`. The five discrete variables are unchanged.
