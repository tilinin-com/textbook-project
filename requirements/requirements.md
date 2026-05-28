# Textbook project

This project is intended to be as self-descriptive, indicative, and obvious as possible. The name "textbook-project" emphasizes that it has a classic and straight-forward microservices structure and the most iconic implementation of every possible scenario. The intent is to use it as a learning playground for infrastructure technologies (docker-compose, Kubernetes, Prometheus, Grafana, and eventually AWS).

## Functionality

The project implements different textbook operations whose results can be plotted, like evaluating a complex exponent or doing a Fourier transform.

## Specification file map

This document is the **entry point**. Every other file in `requirements/` owns a specific topic. Read the file that owns your topic — none of these companion files are optional, all of them are part of the contract.

| File | Owns |
|---|---|
| [`requirements.md`](./requirements.md) | This file. Project intent, mandatory concepts, service inventory + deployment order, networking, project layout. |
| [`database_schema.md`](./database_schema.md) | Postgres schema: the `data` table (columns and notes), the `idx_data_received_at_desc` index, the pgmq `new` queue. |
| [`workflows.md`](./workflows.md) | End-to-end request lifecycle, partitioned by actor: browser submission UI, browser requests table, reception's server-side proxy, gate, workhorse (main loop + effective timeout + graceful shutdown), housekeeper, result popup rendering. |
| [`http_api.md`](./http_api.md) | Reception's browser-facing endpoints (`/`, `/static/*`, `/api/data`, `/api/data/{id}/result`, `/api/data/{id}`, `/api/submit`) and gate's internal `PUT /submit`. |
| [`jobs.md`](./jobs.md) | Job architecture (workhorse class interface, `JOB_CLASSES` registry), the result document format, the validation contract (`_shared/schemas/`, `parse_into`, `ValidationError`), and per-job-type specifications for `complex_exponent` and `fourier_transform`. |
| [`configuration.md`](./configuration.md) | Environment-variable inventory: shared vars (`PG_DSN`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `LOG_LEVEL`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_MIN_SIZE`, `PG_POOL_MAX_SIZE`) and per-service vars (migrator retry, workhorse polling/timeout/vt-margin, housekeeper retention, reception polling). |
| [`dependencies.md`](./dependencies.md) | Python package set per service, JavaScript library set, packaging and import conventions. |
| [`deployment.md`](./deployment.md) | Per-service replication policy, the two-file compose layout (`docker-compose.yml` + `docker-compose.scale.yml`) that enables scaling `workhorse` beyond a single host-published replica, compose-service settings (restart, depends_on, healthchecks), and Dockerfile conventions. |
| [`observability.md`](./observability.md) | Correlation-ID propagation, structured logging (`json` and `plain` formats), the per-service metrics surface served from each service's `/metrics` endpoint, and the `/livez` / `/readyz` / `/startupz` health probes. |
| [`future.md`](./future.md) | Items deliberately out of scope for the current iteration (direct external access to gate, complex-signal support for `fourier_transform`, real liveness/readiness/startup probes, workhorse-shutdown re-queueing, Prometheus + Grafana containers in compose). |
| [`exercises.md`](./exercises.md) | DevOps learning agenda. **Not part of the spec contract** — a list of practice items the developer wants to work through. |
| [`open_questions.md`](./open_questions.md) | Pre-implementation questions awaiting answers from the project owner. Will be resolved by writing answers into the appropriate files above. |

## Mandatory concepts to follow

* **Lightweight.** Each microservice must be as light on resource consumption as possible.
* **Deployment order.** Deployment from scratch must preserve the order in which microservices are listed in *Service inventory* below.
* **Language.** Python 3.13 (with `asyncio`) for every custom service, preserving PEP 8 conventions. Base image: `python:3.13-slim-trixie`.
* **HTTP framework.** `aiohttp` for both `gate` and `reception`. No ASGI layer, no extra frameworks.
* **DB driver.** `asyncpg`. No ORM.
* **Visualization stack.** Plotly. `workhorse` builds figures with the `plotly` Python package and stores them as figure JSON; `reception` renders them in-browser with `plotly.js`. No server-side image rendering.
* **No third-party CDNs.** `plotly.min.js` (Plotly.js v3.5.1, the only pinned third-party JavaScript version) is vendored into the repository at `services/reception/static/plotly.min.js` and retained as part of source code. The file is the standard CDN build (downloaded once from `https://cdn.plot.ly/plotly-3.5.1.min.js` and committed alongside the rest of reception); subsequent version bumps are a manual file replacement, with the new version number reflected in this clause.

## Service inventory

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

Workhorse and housekeeper are HTTP services (in addition to running their background loops) because under the project's observability posture every custom service exposes a `GET /metrics` endpoint — see [`observability.md`](./observability.md). The host port `8003:5000` for workhorse is for the single-replica case only; scaling workhorse beyond one replica is supported via an opt-in compose overlay that drops host publishing entirely (the default `docker-compose.yml` cannot scale a service that publishes a host port). See [`deployment.md`](./deployment.md) *Per-service replication policy* and *Compose layout*.

Despite gate being reachable on the host, the **browser only ever talks to reception**. Submissions enter via reception's `PUT /api/submit`, which proxies to gate internally. Direct browser-to-gate use is out of scope for the current scope of work and is tracked separately in [`future.md`](./future.md).

## Project layout

```
textbook-project/
  requirements/            # all project specifications (see "Specification file map" above)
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
