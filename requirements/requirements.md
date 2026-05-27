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
* **No third-party CDNs.** `plotly.min.js` is vendored into the repository under `services/reception/static/` and retained as part of source code.

# Basic architecture

The project consists of the following microservices (listed in **mandatory deployment order**):

1. **postgres** — 3rd-party. Built `FROM postgres:17-trixie` (the official PostgreSQL 17 image on Debian 13 "trixie"); the only extra work in the Dockerfile is to `apt-get install` the pgmq build dependencies (`build-essential`, `git`, `postgresql-server-dev-17`), `git clone` the pgmq repo at the pinned tag `v1.11.0` from `https://github.com/pgmq/pgmq.git`, `make && make install` the extension into the image, and drop a one-line init script `/docker-entrypoint-initdb.d/01_pgmq.sql` containing `CREATE EXTENSION pgmq;`. Provides both the relational store and the in-database message queue. The official image's standard env vars `POSTGRES_USER=app`, `POSTGRES_PASSWORD=app`, `POSTGRES_DB=textbookproject` create the role and database on first boot; the init script runs `CREATE EXTENSION pgmq;` against the `textbookproject` database. Health-checked with `pg_isready -U app -d textbookproject`.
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

Workhorse and housekeeper are HTTP services (in addition to running their background loops) because under the project's observability posture every custom service exposes a `GET /metrics` endpoint — see [`observability.md`](./observability.md). When workhorse is scaled beyond a single replica, only replica #1 retains its host-published port; replicas #2..N are reachable only over the docker network. See *Scaling* below.

Despite gate being reachable on the host, the **browser only ever talks to reception**. Submissions enter via reception's `PUT /api/submit`, which proxies to gate internally. Direct browser-to-gate use is out of scope for the current scope of work and is tracked separately in [`future.md`](./future.md).

## Project layout

```
textbook-project/
  requirements/            # all project specifications
    requirements.md        # this file - the main spec
    jobs.md                # job architecture, validation contract, per-job-type specs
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

A single relational table plus one pgmq queue, both created by `migrator`.

## `data` table

| Column | Type | Notes |
|---|---|---|
| `id` | `bigserial primary key` | |
| `received_at` | `timestamptz not null default now()` | |
| `processing_start` | `timestamptz` | nullable |
| `processing_stop` | `timestamptz` | nullable |
| `input` | `text not null` | original YAML converted to minified JSON. Stored as opaque text — no queries ever look inside. |
| `name` | `text not null` | `name` field extracted from the YAML |
| `type` | `text not null` | `type` field extracted from the YAML |
| `status` | `text not null` | one of `new`, `processing`, `done`, `error` |
| `result` | `text` | nullable; opaque JSON text (`{"figures": [...]}` when `status='done'`, `{"error": "..."}` when `status='error'`). See *Result document format* below. |
| `correlation_id` | `uuid not null` | Cross-service tracing handle. Minted at the originating service (reception, or gate when it is called externally) and carried into gate via the `X-Correlation-ID` HTTP header. Persisted here so workhorse and housekeeper can pick it up from the row and include it in their logs. Not exposed to the browser-facing UI (which uses `id` as the human-facing row identifier). See [`observability.md`](./observability.md) for the full propagation flow. |

## pgmq queue

A single queue named `new`, created via `pgmq.create('new')`. Each message payload is the `id` of the corresponding `data` row, encoded as a JSON number.

# Workflows

## General workflow

* User opens reception in a browser. The page contains:
  - files submission form with a `50×200` px submit button to the right of the file-input area. This is where user may choose one or more files for uploaing into application. Content of each file represents one "data-processing" request. We may queue multiple files (thus queueing multiple data-processing requests) at once.
  - below the input elements, a table listing previous data-processing requests with the columns:
    - submission date (formatted in the browser via JavaScript's `Date.toLocaleString()`, i.e. the user's locale and timezone),
    - name of the data transaction,
    - type of the data transaction,
    - processed duration (`processing_stop - processing_start`, rendered as `X.XX s`. Even if processing took two hours - we should give 7200.XX s; empty until both timestamps are set,
    - processing status (`new`, `processing`, `done`, or `error`),
    - user actions column (withou heading text), which contains:
        - "view result" - clickable unicode symbol \u2197 of size 48x48 px on every row. Appears when status is `done` or `error`.
        - "delete" - clickable unicode symbol \u1f5d1 of size 48x48px on every row. Clicking it opens a small yes/no confirmation dialog with "Yes" pre-focused so that pressing Enter confirms (and Escape, the backdrop, or "No" cancels); on confirmation the browser issues `DELETE /api/data/{id}` and refreshes the table. This is NOT shown when `status='processing'`, for new,done,error statuses - this control element IS displayed. In other words - row cannot be deleted while workhorse does data processing, all other states - allow deletion.
* User picks local YAML files and submits them. If more than one file submitted - then upload them one-by-one in same order as they appear in upload form right before pressing "submit". The browser sends each file's raw bytes (one-by-one) as the request body via `fetch('/api/submit', { method: 'PUT', body: file, headers: { 'Content-Type': 'application/x-yaml' } })` for each file (so there may be multiple /api/submit requests per form submission). Small green unicode checkmark appears rightside from filename when upload for this particular file is completed. If error happens during upload - retry two times, if still no success - mark failed file with red unicode cross and go to next file if any. At the end of upload - we should be able to see entire file list where each file is labeled with checkmark or cross, so we know upload results. There is no limit on how many files can be uploaded at once.
* Reception forwards the request body unchanged to gate via `PUT /submit`, preserving the `Content-Type` header. Reception is the only entry point exposed to the browser.
* Gate, on receiving the request:
  - validates the YAML (known `type`; all required fields present and well-typed; `max_processing_time`, if present, is a positive number with no upper bound);
  - in a **single database transaction**:
    - `INSERT INTO data (received_at, processing_start, processing_stop, input, name, type, status, result) VALUES (now(), NULL, NULL, <minified_json>, <name>, <type>, 'new', NULL) RETURNING id`,
    - `pgmq.send('new', to_jsonb(<returned_id>))`.
  - The row and the queue message either both appear or neither does.
* Workhorse runs an infinite asyncio loop. Each iteration:
  - calls `pgmq.read('new', WORKHORSE_DEFAULT_PROCESSING_TIMEOUT + WORKHORSE_VT_MARGIN, 1)`;
  - if no message is returned, sleeps `WORKHORSE_POLL_INTERVAL` seconds and continues;
  - if a message is returned:
    - loads the corresponding `data` row;
    - if the row no longer exists (housekeeper removed it, or it was never inserted): `pgmq.delete`s the message and continues;
    - if `status` is already `done` or `error`: a previous attempt completed before pgmq redelivered the message; `pgmq.delete`s and continues (the existing "done" or "error" state is **never overwritten**);
    - if `status` is `processing`: a previous attempt's visibility timeout expired without it acknowledging — this is an abandonment. Executes
      `UPDATE data SET status='error', result='{"error":"abandoned after timeout"}', processing_stop=now() WHERE id=$1 AND status='processing'`,
      then `pgmq.delete`s and continues;
    - if `status` is `new`: this is a fresh attempt. Executes
      `UPDATE data SET status='processing', processing_start=now() WHERE id=$1 AND status='new'`,
      parses `input` and determines the **effective per-job timeout** (see below); if it differs from `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`, calls `pgmq.set_vt('new', <msg_id>, <effective_timeout> + WORKHORSE_VT_MARGIN)` to align the message's visibility timeout with the actual budget; then runs the computation appropriate to `type` wrapped in `asyncio.wait_for(..., timeout=<effective_timeout>)`:
      - on `asyncio.TimeoutError`: prepares `result = {"error":"computation exceeded max_processing_time of <N>s"}` with `status='error'`;
      - on `asyncio.CancelledError` (the SIGTERM handler cancelled the in-flight task — see *Graceful shutdown* below): prepares `result = {"error":"interrupted by worker shutdown"}` with `status='error'`;
      - on any other exception: prepares `result = {"error":"<comprehensive description>"}` with `status='error'`;
      - on normal completion: prepares `result = <figures-document JSON>` with `status='done'` (see *Result document format*);
    - performs the final write as a **conditional** UPDATE:
      `UPDATE data SET status=$1, result=$2, processing_stop=now() WHERE id=$3 AND status='processing'`.
      If 0 rows are affected, another workhorse has already marked the row `error` via the abandonment path; the late workhorse **honors that existing state without modification** and proceeds to ack;
    - acknowledges the message via `pgmq.delete('new', <msg_id>)`. `pgmq.delete` of a missing message is a no-op and is not treated as an error;
    - immediately loops back to `pgmq.read` without sleeping (so a backlog drains as fast as possible).

  **Effective per-job timeout.** Each submitted YAML may include an optional top-level field `max_processing_time` (positive number, seconds). If present, workhorse uses it. If absent, workhorse uses `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`. There is no separate visibility-timeout configuration: the pgmq `vt` for each in-flight message is always `<effective_timeout> + WORKHORSE_VT_MARGIN`. The margin exists so that after `asyncio.wait_for` raises `TimeoutError`, the workhorse still has `WORKHORSE_VT_MARGIN` seconds to write the timeout error to the DB and `pgmq.delete` the message before pgmq would otherwise redeliver it as abandoned.
* Housekeeper runs an infinite asyncio loop. Every `DATA_POLL_INTERVAL` seconds it deletes from `data` every row that **both**:
  - has `processing_stop` older than `MAX_DATA_AGE` seconds
  - is not among the `MAX_DATA_COUNT` rows with the latest `received_at`

  Rows with `processing_stop IS NULL` (status `new` or `processing`) are never deleted by housekeeper — SQL's NULL semantics naturally exclude them from the predicate. They become eligible only after workhorse finalizes them (success, failure, or abandonment).
* Reception's frontend periodically (`RECEPTION_REFRESH_INTERVAL_MS`) fetches `GET /api/data` and re-renders the table. Clicking "view result":
  - opens a **modal popup** (centered `DIV` over a semi-transparent backdrop) and issues `GET /api/data/{id}/result`. Only one popup is open at a time; opening another closes the previous. The popup is closed by any of: pressing `Esc`, clicking the backdrop outside the popup, or clicking the explicit `×` close button in the popup corner;
  - the popup container is sized in CSS using viewport units (e.g. `width: 90vw; height: 85vh`) so it adapts to screen size;
  - if `status` was `done`:
    - if `result.figures.length === 1`: render the single figure occupying the full popup interior, calling `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })`. The figure's `name` field is **not displayed** in this case (it is still present in the stored JSON).
    - if `result.figures.length > 1`: render the figures **horizontally** in array order (index 0 leftmost), each in an equal-width column inside the popup. Above each figure's plot `<div>`, reception inserts a separate HTML header element (e.g. `<h3>`) carrying the figure's `name`. This header is **not** the Plotly figure's own `layout.title` — workhorse may set that independently if it wants per-figure annotations. One `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })` call per figure.
    - the `responsive: true` flag makes each chart resize live as the popup/window resizes;
  - if `status` was `error`: displays `result.error` as plain text in the popup.

The general workflow above is identical for every job type. What differs across types is yaml schema and the computation performed by workhorse.

## Reception HTTP API

All endpoints return JSON unless noted.

| Method | Path | Behaviour |
|---|---|---|
| `GET` | `/` | Serves the single-page HTML. |
| `GET` | `/static/*` | Serves vendored static assets, including `plotly.min.js`. |
| `GET` | `/api/data` | Returns all rows from `data` ordered by `received_at DESC`, projecting `id, received_at, processing_start, processing_stop, name, type, status` (i.e. **without** `input` and `result`). Unbounded — table size is kept small by housekeeper. |
| `GET` | `/api/data/{id}/result` | Returns the `result` JSON for a single row. 200 if `status` is `done` or `error`; **409** with `{"error": "not finalized"}` if `status` is `new` or `processing`; **404** if the row no longer exists. |
| `DELETE` | `/api/data/{id}` | Deletes the row from `data` unconditionally (any `status`). **204** on successful delete; **404** if the row no longer exists. Any still-queued pgmq message for the id becomes a no-op on the workhorse (see *General workflow*, "delete" bullet). |
| `PUT` | `/api/submit` | Forwards the request body (raw YAML bytes, `Content-Type: application/x-yaml`) to gate's `PUT /submit` and returns gate's response verbatim. |

## Gate HTTP API

| Method | Path | Behaviour |
|---|---|---|
| `PUT` | `/submit` | Body is the raw YAML bytes received from reception verbatim. Validates YAML and performs the insert + enqueue in one transaction. **201** with `{"id": <new_id>}` on success; **400** with `{"error": "<description>"}` on any validation failure (malformed YAML, unknown `type`, missing or ill-typed required field, non-positive `max_processing_time`). This endpoint can accept both YAML (application/x-yaml) and JSON (application/json) documents and interprets format according to Content-Type header. It stores objects in database in JSON format, serialized into string.|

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

Server side: workhorse builds each figure with `plotly.graph_objects` and stores `{"figures": [{"name": ..., **fig.to_dict()}, ...]}` in the `result` column. Reception serves the vendored `plotly.min.js` and renders one `<div>` per figure inside the popup, each via its own `Plotly.newPlot` call. The exact layout rules (single-figure vs multi-figure, where the `name` header appears) are defined in *General workflow*, "view result".

Failure case: when `status == 'error'`, `result` is instead `{"error": "<description>"}` (no `figures` field) and reception displays the message as plain text in the popup. The error result is **not** a Plotly figure document.

# Jobs

The universal workhorse job-class interface, the shared validation contract between gate and workhorse, and the per-job-type specifications (input schema, computation, result figures) live in their own document: see [`jobs.md`](./jobs.md).

In short:

* **Job classes** live in `services/workhorse/app/jobs/`, one file per job type, registered in a `JOB_CLASSES: dict[str, type]` registry. Each class implements `compute()`, `errormsg()`, and `result()`.
* **Schemas** live in `services/_shared/schemas/`, one file per job type, as stdlib `@dataclass` with `__post_init__` validators. Both gate and workhorse parse incoming dicts through `parse_into(SCHEMAS[type], dict)`, which is the single source of truth for "what fields are required and well-typed."
* **Two existing job types** are specified in `jobs.md`: `complex_exponent` and `fourier_transform`.

# Configuration

All configuration is consumed from environment variables.

## Shared across services

| Variable | Default | Consumed by | Meaning |
|---|---|---|---|
| `PG_DSN` | `postgresql://app:app@postgres:5432/textbookproject` | migrator, gate, workhorse, housekeeper, reception | Postgres connection string |
| `GATE_URL` | `http://gate:5000` | reception | Base URL used by reception to proxy `PUT /api/submit` to gate |
| `HTTP_LISTEN_PORT` | `5000` | gate, workhorse, housekeeper, reception | TCP port each custom service binds for its aiohttp app. Uniform across all four services in code; the developer's `docker-compose.yml` maps host ports `8000..8003` onto this single container port (see *Networking and host exposure*). |
| `LOG_FORMAT` | `json` | gate, workhorse, housekeeper, reception | One of `json` or `plain`. Controls stdout log formatting. See [`observability.md`](./observability.md). |
| `LOG_LEVEL` | `INFO` | gate, workhorse, housekeeper, reception | Standard Python logging level name (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |

## Workhorse

| Variable | Default | Meaning |
|---|---|---|
| `WORKHORSE_POLL_INTERVAL` | `3` (seconds) | Sleep duration between `pgmq.read` calls **only when the previous call returned zero messages**. When messages are flowing, workhorse never sleeps between reads. |
| `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT` | `60` (seconds) | Per-job processing-time budget used when the submitted YAML does not specify `max_processing_time`. |
| `WORKHORSE_VT_MARGIN` | `10` (seconds) | Headroom added to the pgmq visibility timeout on top of the effective processing budget (`vt = effective_timeout + WORKHORSE_VT_MARGIN`). It is the window between `asyncio.wait_for` raising `TimeoutError` and pgmq considering the message abandoned, during which the workhorse writes the timeout error to the DB and acknowledges the message. Make it bigger if your DB writes get slow under load; do not make it smaller. |

Workhorse always reads one message per call (batch size hardcoded to `1`). Concurrency is achieved by running multiple workhorse replicas; pgmq's `SKIP LOCKED` semantics guarantee that each message is delivered to at most one consumer at a time.

## Housekeeper

| Variable | Default | Meaning |
|---|---|---|
| `MAX_DATA_AGE` | `3600` (seconds) | Rows whose `processing_stop` is older than this become eligible for deletion. |
| `MAX_DATA_COUNT` | `10` | The N rows with the latest `received_at` are always retained, even if older than `MAX_DATA_AGE`. |
| `DATA_POLL_INTERVAL` | `300` (seconds) | Interval between housekeeping sweeps. |

## Reception

| Variable | Default | Meaning |
|---|---|---|
| `RECEPTION_REFRESH_INTERVAL_MS` | `3000` | Injected into the served HTML; the frontend polls `GET /api/data` at this interval. |

# Scaling

Horizontal scaling is the only supported concurrency model:

* workhorse: increase replicas to consume the queue faster.
* gate: increase replicas behind any TCP load balancer.
* reception: increase replicas behind any TCP load balancer.
* housekeeper: run exactly one replica.
* migrator: runs once per `docker compose up`, not scaled.

**Host-port publishing under scaling.** Because every custom service binds the same container port (`HTTP_LISTEN_PORT=5000`) and `docker-compose.yml` maps that to a single host port per service, scaling any host-published service beyond a single replica means only replica #1 retains its host-published port. Replicas #2..N are still reachable from inside the compose network (under the same service-name DNS, load-balanced by Docker's embedded DNS round-robin) and from any internal scraper (e.g. a future Prometheus container), but no longer from the developer's host. This is acceptable for the project's intended dev-debuggability use case; production deployments would either drop the host publishing or sit a real load balancer in front.

# Cross-references

This file is the entry point. Companion specs live alongside in `requirements/`:

* [`jobs.md`](./jobs.md) — job architecture (workhorse class interface, `JOB_CLASSES` registry), the validation contract (`_shared/schemas/`, `parse_into`, `ValidationError`), and per-job-type specifications for `complex_exponent` and `fourier_transform`.
* [`future.md`](./future.md) — items deliberately out of scope for the current iteration (direct external access to gate, complex-signal support for `fourier_transform`, Prometheus + Grafana containers in compose, etc.).
* [`observability.md`](./observability.md) — correlation-ID propagation, structured logging (with both `json` and `plain` formats), and the per-service metrics surface served from each service's `/metrics` endpoint.
* [`exercises.md`](./exercises.md) — DevOps-flavoured learning agenda (not part of the spec contract). Items here may or may not graduate into spec changes.
