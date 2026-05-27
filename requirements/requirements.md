# Textbook project

This project is intended to be as self-descriptive, indicative, and obvious as possible. The name "textbook-project" emphasizes that it has a classic and straight-forward microservices structure and the most iconic implementation of every possible scenario. The intent is to use it as a learning playground for infrastructure technologies (docker-compose, Kubernetes, Prometheus, Grafana, and eventually AWS).

# Functionality
Project implements different textbook operations whereof results can be plotted, like evaluating complex exponent or doing Fourier transform.

# Mandatory concepts to follow

* **Lightweight.** Each microservice must be as light on resource consumption as possible.
* **Deployment order.** Deployment from scratch must preserve the order in which microservices are listed below.
* **Language.** Python 3.13 (with `asyncio`) for every custom service, preserving PEP 8 conventions. Base image: `python:3.13-slim-trixie`.
* **HTTP framework.** `aiohttp` for both `gate` and `reception`. No ASGI layer, no extra frameworks.
* **DB driver.** `asyncpg`. No ORM.
* **Visualization stack.** Plotly. `workhorse` builds figures with the `plotly` Python package and stores them as figure JSON; `reception` renders them in-browser with `plotly.js`. No server-side image rendering.
* **No third-party CDNs.** `plotly.min.js` (Plotly.js v3.5.1, the only pinned third-party JavaScript version) is vendored into the repository at `services/reception/static/plotly.min.js` and retained as part of source code. The file is the standard CDN build (downloaded once from `https://cdn.plot.ly/plotly-3.5.1.min.js` and committed alongside the rest of reception); subsequent version bumps are a manual file replacement, with the new version number reflected in this clause.

# Basic architecture

The project consists of the following microservices (listed in **mandatory deployment order**):

1. **postgres** — 3rd-party. Built `FROM postgres:17-trixie` (the official PostgreSQL 17 image on Debian 13 "trixie"); the only extra work in the Dockerfile is to `apt-get install` the pgmq build dependencies (`build-essential`, `git`, `postgresql-server-dev-17`), `git clone` the pgmq repo at the pinned tag `v1.11.0` from `https://github.com/pgmq/pgmq.git`, `make && make install` the extension into the image, and drop a one-line init script `/docker-entrypoint-initdb.d/01_pgmq.sql` containing `CREATE EXTENSION pgmq;`. Provides both the relational store and the in-database message queue. The official image's standard env vars `POSTGRES_USER=app`, `POSTGRES_PASSWORD=app`, `POSTGRES_DB=textbookproject` create the role and database on first boot; the init script runs `CREATE EXTENSION pgmq;` against the `textbookproject` database. Health-checked with `pg_isready -U app -d textbookproject`. The container mounts a named volume `pgdata` at `/var/lib/postgresql/data` (declared at the top of `docker-compose.yml` as `volumes: { pgdata: {} }`) so the database state survives `docker compose down`; only `docker compose down -v` wipes it. This is purely for developer convenience — the project tolerates being nuked, and `migrator` re-runs cleanly from an empty database.
2. **migrator** — short-lived service based on **Alembic**. Runs to completion on startup. A single Alembic revision creates the `data` table and the pgmq `new` queue (the latter via `op.execute("SELECT pgmq.create('new')")`); both are idempotent. Exits 0 on success. All downstream services wait for it via `depends_on: condition: service_completed_successfully`.
3. **housekeeper** — performs data-maintenance jobs on a fixed interval.
4. **workhorse** — consumes work from the pgmq `new` queue and performs data transformations.
5. **gate** — HTTP API service. Accepts, validates, and queues input data.
6. **reception** — human interface. Serves a single HTML page (submission form, dashboard, result viewer) plus a small JSON API.

## Networking and host exposure

All services run on a single docker-compose user-defined network and reach each other by service name as hostname (e.g. `postgres`, `gate`). Within the compose network, every port a service listens on is reachable by every other service without an `expose:` or `ports:` declaration.

For development debuggability, **every service that listens on a TCP port publishes that port to the host**. All four custom Python services use a uniform container port (`5000`, overridable via the shared `HTTP_LISTEN_PORT` env var); the host ports differ so they don't collide on the developer's machine:

| Service | Host port → container port |
|---|---|
| postgres | `5432:5432` |
| reception | `8000:5000` |
| gate | `8001:5000` |
| housekeeper | `8002:5000` |
| workhorse (first replica) | `8003:5000` |

Workhorse and housekeeper are HTTP services (in addition to running their background loops) because under the project's observability posture every custom service exposes a `GET /metrics` endpoint — see [`observability.md`](./observability.md). The host port `8003:5000` for workhorse is for the single-replica case only; scaling workhorse beyond one replica is supported via an opt-in compose overlay that drops host publishing entirely (the default `docker-compose.yml` cannot scale a service that publishes a host port). See [`scaling.md`](./scaling.md).

Despite gate being reachable on the host, the **browser only ever talks to reception**. Submissions enter via reception's `PUT /api/submit`, which proxies to gate internally. Direct browser-to-gate use is out of scope for the current scope of work and is tracked separately in [`future.md`](./future.md).

## Project layout

```
textbook-project/
  requirements/            # all project specifications
    requirements.md        # this file - the main spec
    database_schema.md     # `data` table, indexes, pgmq `new` queue
    workflows.md           # end-to-end request lifecycle (general workflow)
    http_api.md            # reception and gate HTTP endpoint inventories
    jobs.md                # job architecture, validation contract, per-job-type specs
    configuration.md       # full environment-variable inventory (shared + per-service)
    scaling.md             # per-service replication policy + compose overlay for scaling
    future.md              # out-of-scope items deferred to later iterations
    observability.md       # logging, metrics, correlation-ID specification
  docker-compose.yml
  services/
    _shared/               # Python package shared by gate/workhorse/housekeeper/reception
                           # (DB helpers, env-var helpers, logging setup, metrics
                           #  registry, correlation-ID middleware)
      schemas/             # per-job-type dataclass schemas + parse_into helper +
                           # ValidationError. Single source of truth for what each
                           # job-type's YAML/JSON input must look like. Consumed by
                           # both gate (synchronous validation) and workhorse
                           # (re-validation). See jobs.md.
    postgres/              # Dockerfile building postgres:17 + pgmq from source
    migrator/              # Alembic env, versions/, Dockerfile
    gate/                  # aiohttp service, app/, Dockerfile, requirements.txt
    workhorse/             # asyncio loop + aiohttp /metrics, app/, Dockerfile, requirements.txt
    housekeeper/           # asyncio loop + aiohttp /metrics, app/, Dockerfile, requirements.txt
    reception/
      app/                 # aiohttp service
      static/
        plotly.min.js      # vendored from plotly.js v3.5.1, no CDN
        app.js
        styles.css
      Dockerfile
      requirements.txt
```

Each service's image is built with the **repository root as Docker build context**, so its Dockerfile can `COPY services/_shared/ /app/_shared/` alongside its own source. No separate Python packaging is involved — `_shared` is imported as a top-level package within each image.

# Database schema

The single relational table `data` (columns + the one secondary index `idx_data_received_at_desc`) and the single pgmq queue `new`, both created by `migrator` in one Alembic revision, live in their own document: see [`database_schema.md`](./database_schema.md).

# Workflows

The end-to-end request lifecycle — browser → reception → gate → DB+pgmq → workhorse → DB → reception polling → result popup, plus the housekeeper sweep and the workhorse graceful-shutdown path — lives in its own document: see [`workflows.md`](./workflows.md).

# HTTP API

The reception and gate HTTP endpoint inventories live in their own document: see [`http_api.md`](./http_api.md).

# Result document format

Every successful computation in workhorse produces a JSON document of the form:

```json
{
  "figures": [
    { "name": "<plot label>", "data": [...], "layout": {...} }
  ]
}
```

Each element of the `figures` array is a Plotly figure JSON document (`{"data": [...], "layout": {...}}` — the shape `plotly.js` accepts directly) plus a `name` string labelling the plot's purpose (`"Signal"`, `"Fourier transform"`, `"Complex exponent"`, etc.). Workhorse decides the names. The `figures` array always contains at least one entry, and the `name` field is mandatory on every entry (it is hidden in the popup when `figures.length === 1` but still stored).

Server side: workhorse builds each figure with `plotly.graph_objects` and stores `{"figures": [{"name": ..., **fig.to_dict()}, ...]}` in the `result` column. Reception serves the vendored `plotly.min.js` and renders one `<div>` per figure inside the popup, each via its own `Plotly.newPlot` call. The exact layout rules (single-figure vs multi-figure, where the `name` header appears) are defined in [`workflows.md`](./workflows.md) *General workflow*, "view result".

Failure case: when `status == 'error'`, `result` is instead `{"error": "<description>"}` (no `figures` field) and reception displays the message as plain text in the popup. The error result is **not** a Plotly figure document.

# Jobs

The universal workhorse job-class interface, the shared validation contract between gate and workhorse, and the per-job-type specifications (input schema, computation, result figures) live in their own document: see [`jobs.md`](./jobs.md).

In short:

* **Job classes** live in `services/workhorse/app/jobs/`, one file per job type, registered in a `JOB_CLASSES: dict[str, type]` registry. Each class implements `compute()`, `errormsg()`, and `result()`.
* **Schemas** live in `services/_shared/schemas/`, one file per job type, as stdlib `@dataclass` with `__post_init__` validators. Both gate and workhorse parse incoming dicts through `parse_into(SCHEMAS[type], dict)`, which is the single source of truth for "what fields are required and well-typed."
* **Two existing job types** are specified in `jobs.md`: `complex_exponent` and `fourier_transform`.

# Configuration

All configuration is consumed from environment variables. The full env-var inventory — shared variables (`PG_DSN`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_*`, ...) and per-service variables (migrator retry, workhorse polling/timeout/vt-margin, housekeeper retention, reception polling) — lives in its own document: see [`configuration.md`](./configuration.md).

# Scaling

Per-service replication policies and the two-file compose layout that lets `workhorse` be scaled beyond a single replica live in their own document: see [`scaling.md`](./scaling.md).

# Cross-references

This file is the entry point. Companion specs live alongside in `requirements/`:

* [`database_schema.md`](./database_schema.md) — Postgres schema: the `data` table (columns and notes), the `idx_data_received_at_desc` index, and the pgmq `new` queue.
* [`workflows.md`](./workflows.md) — end-to-end request lifecycle: browser submission, reception proxy, gate validation/insert, workhorse processing loop (including effective timeout and graceful shutdown), housekeeper sweep, and result popup rendering.
* [`http_api.md`](./http_api.md) — reception's browser-facing endpoints (`/`, `/static/*`, `/api/data`, `/api/data/{id}/result`, `/api/data/{id}`, `/api/submit`) and gate's internal `PUT /submit`.
* [`jobs.md`](./jobs.md) — job architecture (workhorse class interface, `JOB_CLASSES` registry), the validation contract (`_shared/schemas/`, `parse_into`, `ValidationError`), and per-job-type specifications for `complex_exponent` and `fourier_transform`.
* [`configuration.md`](./configuration.md) — environment-variable inventory: shared vars (`PG_DSN`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `LOG_LEVEL`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_MIN_SIZE`, `PG_POOL_MAX_SIZE`) and per-service vars (migrator retry, workhorse polling/timeout/vt-margin, housekeeper retention, reception polling).
* [`scaling.md`](./scaling.md) — per-service replication policy and the two-file compose layout (`docker-compose.yml` + `docker-compose.scale.yml`) that enables scaling `workhorse` beyond a single host-published replica.
* [`future.md`](./future.md) — items deliberately out of scope for the current iteration (direct external access to gate, complex-signal support for `fourier_transform`, Prometheus + Grafana containers in compose, etc.).
* [`observability.md`](./observability.md) — correlation-ID propagation, structured logging (with both `json` and `plain` formats), and the per-service metrics surface served from each service's `/metrics` endpoint.
* [`exercises.md`](./exercises.md) — DevOps-flavoured learning agenda (not part of the spec contract). Items here may or may not graduate into spec changes.
