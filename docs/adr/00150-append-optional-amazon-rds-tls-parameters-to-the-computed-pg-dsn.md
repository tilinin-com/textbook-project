---
status: proposed
date: 2026-11-12
decision-makers: project owner
---

# Append optional Amazon RDS TLS parameters to the computed PG_DSN

## Context and Problem Statement

Runtime services reach Postgres only through `PG_DSN`, computed in `services/project_library/env.py` from `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, and `PGDATABASE` ([ADR-0040](00040-assemble-pg-dsn-from-discrete-env-vars.md)). That string had no TLS parameters. Local compose talks to vanilla `postgres:18.4-trixie` with no TLS. The `deployment/a` dev cluster talks to Amazon RDS, which presents a certificate chained to the Amazon RDS global CA bundle and is configured for TLS.

Two drivers must both hold:

1. A deployment aimed at RDS must verify the server certificate and the hostname (`sslmode=verify-full`). Encrypt-only (`require`) accepts a substituted certificate.
2. ADR-0040 still holds: nothing may read a raw `PG_DSN` environment variable. `asyncpg` 0.31 (every runtime service) and the Alembic `postgresql+psycopg2://` URL (migrator) both honor `sslmode` and `sslrootcert` **on the connection string**. `asyncpg` does not turn TLS on from a bare `PGSSLMODE` environment variable.

`psql` / `pg_isready` inside `services/swiss-army-knife/scripts/create-postgresql-user-and-db` are libpq clients. They honor `PGSSLMODE` and `PGSSLROOTCERT` from the process environment, and they need the same CA file on disk when those variables are set.

## Decision

Extend the computed DSN with two optional variables, defaulting to unset:

* `PGSSLMODE` — when non-empty, append `sslmode=<value>` to `PG_DSN`.
* `PGSSLROOTCERT` — when non-empty, append `sslrootcert=<value>` to `PG_DSN`.

Append them in that order, joined by `&`, with a single `?` before the first parameter. When both are unset or empty, `PG_DSN` stays a bare `postgresql://user:pass@host:port/db` with no query string.

Deployments that connect to Amazon RDS set:

* `PGSSLMODE=verify-full`
* `PGSSLROOTCERT=/opt/aws/rds/global-bundle.pem`

Every image that opens a Postgres connection bakes that PEM at build time by downloading `https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem` to `/opt/aws/rds/global-bundle.pem`. The file must be non-empty. Images in this set: `services/gate`, `services/housekeeper`, `services/migrator`, `services/reception`, `services/workhorse`, and `services/swiss-army-knife`.

`deployment/a/values/dev/all.yaml` is the values file that sets the two variables for the dev RDS cluster. `docker-compose.yml` leaves them unset so local Postgres stays non-TLS.

**Non-goals:**

* Do not change ADR-0040's five discrete variables, and do not reintroduce a settable `PG_DSN`.
* Do not enable TLS for the compose `postgres` service.
* Do not put `ssl=` on `asyncpg.create_pool`. The DSN query string is the only TLS switch for runtime services and for migrator's rewritten psycopg2 URL.
* Password rotation is out of this repo. `makers/aws-secretsmanager-password-rotation-lambda/` is a reference image (its README says the running Lambda is the zip package in textbook-infra). Do not deploy that image as the rotator, and do not treat `files/lambda_function.py` as the source of truth for rotation behavior. Its CA path (`/etc/pki/tls/global-bundle.pem`) is not the application path.
* Dev-only External Secrets tweaks are out of scope: `secretstores.yaml` `service: SecretsManager`, the `deployment/a` migrator root-secret key names (`user` / `password` / `dbname`), playlist entries, the compose Postgres command flags, the workhorse `container_name`, and the Actions runner image bump.

## Consequences

* Good, because RDS clients verify both the Amazon CA chain and the server hostname, and local compose keeps working with no TLS configuration.
* Good, because TLS stays inside the ADR-0040 computed DSN, so gate, reception, workhorse, housekeeper, and migrator pick it up without a second connection API.
* Bad, because the PEM is copied by six Dockerfiles (Python `urlretrieve` in the five app images, `curl` in swiss-army-knife). A bundle change or a failed download breaks image builds, and the two recipes can drift.
* Bad, because rotating or pinning the Amazon global bundle requires rebuilding and retagging every image that contains it. The path inside the image is fixed; values files cannot point at a different file without a rebuild.
* Neutral, because swiss-army-knife does not read `project_library.env`. With the same env vars injected, libpq applies `verify-full` on its own, as long as the PEM exists at `PGSSLROOTCERT`.

## Implementation Plan

Postgres TLS behavior is already implemented on the `lambda` branch. Filing this ADR updates the active rules and the `env.py` comment.

* **Affected paths**:
  * `services/project_library/env.py` — `PGSSLMODE`, `PGSSLROOTCERT`, query-string append after the ADR-0040 DSN
  * `services/project_library/db.py` — `create_pool(dsn=...)` only; no `ssl` keyword
  * `services/migrator/env.py` — keeps rewriting `postgresql://` to `postgresql+psycopg2://` and must preserve the query string
  * `services/{gate,housekeeper,migrator,reception,workhorse}/Dockerfile` — download the bundle to `/opt/aws/rds/global-bundle.pem` and assert size `> 0`
  * `services/swiss-army-knife/Dockerfile` — `curl` the same URL to the same path
  * `deployment/a/values/dev/all.yaml` — `PGSSLMODE: verify-full`, `PGSSLROOTCERT: /opt/aws/rds/global-bundle.pem`
* **Dependencies**: no new Python packages. Runtime driver remains `asyncpg==0.31.0`. Migrator remains psycopg2 via SQLAlchemy.
* **Patterns to follow**: add the download block to any new Postgres-client image, at the same absolute path, before the process starts. Set `PGSSLMODE` / `PGSSLROOTCERT` in the shared values file for that cluster, not per service, unless a service must opt out.
* **Patterns to avoid**: reading `PG_DSN` from the environment; passing `ssl` into `create_pool`; mounting a different CA path while leaving the baked path in values; setting `sslmode=require` against RDS; copying the Lambda image's `/etc/pki/tls/global-bundle.pem` path into application images.
* **Configuration**: `PGSSLMODE`, `PGSSLROOTCERT`. Empty string and unset both mean "do not append".
* **Active rules**: `.cursor/rules/environment.mdc` records `PGSSLMODE` / `PGSSLROOTCERT` and the query-string rule. `.cursor/rules/deployment.mdc` records the baked PEM path and the image list. `services/project_library/env.py` carries `# ADR-0040` and `# ADR-0150` comments.

### Verification

- [ ] With `PGSSLMODE` and `PGSSLROOTCERT` unset, `project_library.env.PG_DSN` equals `postgresql://{user}:{password}@{host}:{port}/{db}` and contains no `?`
- [ ] With `PGSSLMODE=verify-full` and `PGSSLROOTCERT=/opt/aws/rds/global-bundle.pem`, `PG_DSN` ends with `?sslmode=verify-full&sslrootcert=/opt/aws/rds/global-bundle.pem`
- [ ] `grep -n "create_pool" services/project_library/db.py` shows no `ssl` argument
- [ ] `deployment/a/values/dev/all.yaml` sets `PGSSLMODE: verify-full` and `PGSSLROOTCERT: /opt/aws/rds/global-bundle.pem`
- [ ] `docker-compose.yml` does not set `PGSSLMODE` or `PGSSLROOTCERT`
- [ ] Each Dockerfile under `services/gate`, `services/housekeeper`, `services/migrator`, `services/reception`, `services/workhorse`, and `services/swiss-army-knife` downloads `https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem` to `/opt/aws/rds/global-bundle.pem`
- [ ] `grep -n os.environ services/project_library/env.py` still has no read of `PG_DSN`

## Alternatives Considered

* **`sslmode=require` without a CA bundle**: Rejected. The dev values use `verify-full` so a proxy presenting a different certificate fails the handshake.
* **Mount the bundle from a ConfigMap and skip the image bake**: Rejected. No chart volume was added. The values file hardcodes `/opt/aws/rds/global-bundle.pem`, so the image is the trust store. A ConfigMap would let the bundle rotate without a rebuild, and is the reason to revisit this ADR if Amazon rotates the global bundle faster than image releases.
* **Rely on ambient `PGSSLMODE` / `PGSSLROOTCERT` and leave `PG_DSN` unchanged**: Rejected for runtime services. `asyncpg` 0.31 applies `sslmode` from the DSN (or an `ssl` argument), not from `PGSSLMODE` alone. Leaving the DSN bare would connect to RDS without TLS while the env vars looked configured. Libpq tools in swiss-army-knife still read the env vars; that is why the PEM must exist even though that image does not import `project_library.env`.

## More Information

* Extends [ADR-0040](00040-assemble-pg-dsn-from-discrete-env-vars.md). Does not supersede it.
* Code reference: `# ADR-0150` in `services/project_library/env.py`
* Revisit if Amazon replaces the global bundle URL or the required path, or if a cluster must trust a CA other than the RDS global bundle.
* Adjacent branch changes this ADR does not govern: External Secrets `service: SecretsManager` and the dev root-secret JSON keys in `deployment/a/values/dev/migrator.yaml`; the reference rotation Lambda under `makers/aws-secretsmanager-password-rotation-lambda/`; Actions runner `2.338.2` / image tag `4`; compose Postgres server flags; workhorse `container_name`.
