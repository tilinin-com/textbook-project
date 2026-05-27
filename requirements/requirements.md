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

Workhorse and housekeeper are HTTP services (in addition to running their background loops) because under the project's observability posture every custom service exposes a `GET /metrics` endpoint — see [`observability.md`](./observability.md). The host port `8003:5000` for workhorse is for the single-replica case only; scaling workhorse beyond one replica is supported via an opt-in compose overlay that drops host publishing entirely (the default `docker-compose.yml` cannot scale a service that publishes a host port). See *Scaling* below.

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
| `correlation_id` | `uuid not null` | Cross-service tracing handle. Minted at the originating service (reception, or gate when it is called externally) and carried into gate via the `X-Correlation-ID` HTTP header. Persisted here so workhorse and housekeeper can pick it up from the row and include it in their logs. Exposed to the browser via `GET /api/data` (added to the projection) so reception's error popup can display it for support reports; the browser still uses `id` as the human-facing row identifier in the table. See [`observability.md`](./observability.md) for the full propagation flow. |

## Indexes

Beyond the implicit primary-key index on `id`, the same Alembic revision that creates `data` also creates one secondary index:

| Index | Columns | Purpose |
|---|---|---|
| `idx_data_received_at_desc` | `(received_at DESC)` | Speeds reception's `ORDER BY received_at DESC` on `GET /api/data` (polled every `RECEPTION_REFRESH_INTERVAL_MS`) and housekeeper's "latest `MAX_DATA_COUNT` by `received_at`" sub-query. |

No `correlation_id` index, no `processing_stop` index. The `data` table is bounded by housekeeper (default `MAX_DATA_COUNT=10` rows always retained, older rows pruned after `MAX_DATA_AGE`), so full-table scans for ad-hoc forensics (`WHERE correlation_id = '<uuid>'`) and the once-every-`DATA_POLL_INTERVAL`-seconds housekeeper sweep are cheap enough not to warrant additional indexes. If the table-size budget is ever relaxed (or housekeeper is removed) these may need revisiting.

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
* User picks local YAML files and submits them. Files are uploaded **sequentially** (one at a time) in the order they appear in the form. For each file, the browser sends the raw bytes as the request body via `fetch('/api/submit', { method: 'PUT', body: file, headers: { 'Content-Type': 'application/x-yaml' } })`. Per-file behavior:
  - **Automatic retry cycle:** 3 total attempts (1 initial + 2 automatic retries), with a fixed `3000 ms` delay between attempts — **no** exponential back-off. Retryable conditions are network errors (`fetch` rejects — DNS failure, connection refused, offline) and `5xx` responses from reception. Any `4xx` response is **terminal** (no retry); the error body returned by gate (`{"error": "..."}`) is captured for display on hover.
  - **Visual state per file** in the upload list:

    | State | Display |
    |---|---|
    | Pending (not yet attempted) | filename only |
    | Uploading (attempt in progress) | filename + small spinner / "uploading…" indicator |
    | Success | filename + green unicode check `\u2713` to the right |
    | Failure after all 3 automatic attempts | filename + red unicode cross `\u2717` + bold unicode clockwise-open-circle-arrow `\u21bb` as a clickable manual-retry control |

  - **Manual retry button (`\u21bb`):** clicking it kicks off **exactly one** upload attempt — no automatic retries, no 3000 ms delay cycle (one click = one PUT). While the manual attempt is in flight, the button is disabled (greyed out) to prevent double-clicks and the row's state visually returns to "uploading". On success → green check, button removed; on failure (network error, 5xx, or terminal 4xx) → red cross, button re-enabled. The user can click manual retry an **unbounded** number of times — each click is one independent single-shot attempt; the frontend imposes no upper limit and no rate-limiting.
  - **Non-blocking failure:** a failed file (after its 3 automatic attempts) does **not** block the uploader — it is marked with the cross + retry button, and the uploader immediately moves on to the next file.
  - **Summary state:** the upload session reaches a "summary state" when every file in the form has either a green check or a red cross (with retry button). The page does **not** auto-clear the list until the user submits a fresh form. There is no limit on how many files can be uploaded at once.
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
      - on any other exception: prepares `result = {"error": f"{type(e).__name__}: {e}"}` with `status='error'`. The full traceback is still emitted in the workhorse log via `logger.exception(...)` at `ERROR` level (see [`observability.md`](./observability.md) *What every service logs at minimum*), so the forensic trail is not degraded;
      - on normal completion: prepares `result = <figures-document JSON>` with `status='done'` (see *Result document format*);
    - performs the final write as a **conditional** UPDATE:
      `UPDATE data SET status=$1, result=$2, processing_stop=now() WHERE id=$3 AND status='processing'`.
      If 0 rows are affected, another workhorse has already marked the row `error` via the abandonment path; the late workhorse **honors that existing state without modification** and proceeds to ack;
    - acknowledges the message via `pgmq.delete('new', <msg_id>)`. `pgmq.delete` of a missing message is a no-op and is not treated as an error;
    - immediately loops back to `pgmq.read` without sleeping (so a backlog drains as fast as possible).

  **Effective per-job timeout.** Each submitted YAML may include an optional top-level field `max_processing_time` (positive number, seconds). If present, workhorse uses it. If absent, workhorse uses `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`. There is no separate visibility-timeout configuration: the pgmq `vt` for each in-flight message is always `<effective_timeout> + WORKHORSE_VT_MARGIN`. The margin exists so that after `asyncio.wait_for` raises `TimeoutError`, the workhorse still has `WORKHORSE_VT_MARGIN` seconds to write the timeout error to the DB and `pgmq.delete` the message before pgmq would otherwise redeliver it as abandoned.

  **Graceful shutdown.** On `SIGTERM`, workhorse installs a handler that sets an `asyncio.Event` (the "shutdown flag") and cancels any in-flight `asyncio.wait_for(job.compute(), ...)` task. The cancelled task raises `asyncio.CancelledError`, which workhorse's exception handler maps (see the `asyncio.CancelledError` bullet above) to a final conditional `UPDATE data SET status='error', result='{"error":"interrupted by worker shutdown"}', processing_stop=now() WHERE id=$1 AND status='processing'` — the same conditional-update shape used for the success and timeout paths, so abandonment-recovery in another replica still wins if it got there first. The message is then `pgmq.delete`d, the loop notices the shutdown flag, the asyncpg pool is closed, and the process exits 0. The `workhorse` service in `docker-compose.yml` **explicitly** declares both `stop_signal: SIGTERM` and `stop_grace_period: 20s` (a modest bump over Docker's 10 s default, giving headroom under load); the other custom services (gate, reception, housekeeper) have no meaningful in-flight work to interrupt and leave the defaults implicit. The graceful-shutdown path is a current-iteration compromise — a future iteration replaces `status='error'` with `status='requeued'` so the row is re-enqueued for another worker; see [`future.md`](./future.md).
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
  - if `status` was `error`: the popup shows two stacked elements with the same vertical layout used for multi-figure success popups:
    1. an HTML `<h3>` carrying `Correlation ID: <uuid>` (same style as the figure-name headers used above plots in the multi-figure case), sourced from the **cached row data** (no extra fetch — `correlation_id` is already present in the table's `/api/data` payload), so the user can copy the UUID and quote it when filing a support report;
    2. below it, `result.error` rendered as plain text.

    Success popups are unchanged: no correlation-id header, single-figure and multi-figure rendering stays exactly as specified above. The correlation_id is only made visible to the user when something went wrong and a support report is plausible.

The general workflow above is identical for every job type. What differs across types is yaml schema and the computation performed by workhorse.

## Reception HTTP API

All endpoints return JSON unless noted.

| Method | Path | Behaviour |
|---|---|---|
| `GET` | `/` | Serves the single-page HTML. |
| `GET` | `/static/*` | Serves vendored static assets, including `plotly.min.js`. |
| `GET` | `/api/data` | Returns all rows from `data` ordered by `received_at DESC`, projecting `id, received_at, processing_start, processing_stop, name, type, status, correlation_id` (i.e. **without** `input` and `result`). Timestamp columns are serialized as ISO-8601 UTC strings with millisecond precision and a trailing `Z` (e.g. `"2026-05-27T13:08:00.123Z"`); `processing_start` and `processing_stop` are `null` while the corresponding column is `NULL`. Reception performs the `datetime` → ISO-8601 conversion before `json.dumps` (the SQL query stays plain `SELECT ... FROM data`); the browser then renders each timestamp via `new Date(<iso_string>).toLocaleString()` so the displayed time follows the user's locale and timezone. Unbounded — table size is kept small by housekeeper. |
| `GET` | `/api/data/{id}/result` | Returns the `result` JSON for a single row. 200 if `status` is `done` or `error`; **409** with `{"error": "not finalized"}` if `status` is `new` or `processing`; **404** if the row no longer exists. |
| `DELETE` | `/api/data/{id}` | Deletes the row from `data` unconditionally (any `status`). **204** on successful delete; **404** if the row no longer exists. Any still-queued pgmq message for the id becomes a no-op on the workhorse (see *General workflow*, "delete" bullet). |
| `PUT` | `/api/submit` | Forwards the request body (raw YAML bytes, `Content-Type: application/x-yaml`), propagating `X-Correlation-ID` from reception's `correlation_id_var` to gate's `PUT /submit` so gate logs under the same UUID. Returns gate's response verbatim. |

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
| `CLIENT_MAX_BODY_SIZE` | `16777216` (16 MiB) | gate, reception | Upper bound on inbound HTTP request body size. Wired into `web.Application(client_max_size=int(os.environ.get("CLIENT_MAX_BODY_SIZE", 16 * 1024 * 1024)))` in both services so reception does not 413 before gate sees the request — operators bumping the limit change the value once at the compose level and both services pick it up. Exceeding the limit produces a JSON 413 response `{"error": "request body exceeds <N> bytes"}` (overriding aiohttp's default plain-text 413), implemented via a small middleware on both services that catches `web.HTTPRequestEntityTooLarge` and rewrites the response body and `Content-Type`. |
| `PG_POOL_MIN_SIZE` | `1` | gate, workhorse, housekeeper, reception | Minimum number of connections kept open in each service's asyncpg pool. |
| `PG_POOL_MAX_SIZE` | `10` | gate, workhorse, housekeeper, reception | Upper bound on concurrent connections per service instance. Conservative on purpose — workhorse and housekeeper never need more than 1-2 simultaneous connections, and gate/reception's natural concurrency on a dev laptop stays well under 10. Bump in `docker-compose.yml` per service to load-test gate without touching code. The resolved `min / max` values are included in each service's startup log line (see [`observability.md`](./observability.md) *What every service logs at minimum*). |

## Migrator

| Variable | Default | Meaning |
|---|---|---|
| `MIGRATION_RETRY_INTERVAL` | `10` (seconds) | Sleep duration between retry attempts when `alembic upgrade head` fails to connect to postgres or fails mid-execution. Constant interval; **no** exponential back-off (deliberately uniform so the developer can model whatever infrastructure circumstance is interesting without the back-off curve hiding behavior). |
| `MIGRATION_RETRIES_COUNT` | `5` | Maximum number of attempts. Default total budget is `MIGRATION_RETRIES_COUNT × MIGRATION_RETRY_INTERVAL = 50 s` — well over the few hundred ms postgres + the `01_pgmq.sql` init script need on a cold boot, well under any reasonable `docker compose up` watchdog. After the Nth failure the process exits non-zero, letting compose's `restart: on-failure` (or operator intervention) take over. |

Retry triggers: any `asyncpg`/Alembic driver error during connection or during `alembic upgrade head` execution, including the specific `UndefinedObject` ("pgmq extension does not exist") that surfaces if postgres' healthcheck flips green before the init script finishes installing the extension. Each retry logs at `WARNING` with the attempt number and the underlying error class+message; the final failure logs at `CRITICAL` before the non-zero exit.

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

**Host-port publishing under scaling.** Because every custom service binds the same container port (`HTTP_LISTEN_PORT=5000`) and `docker-compose.yml` maps that to a single host port per service, `docker compose up --scale workhorse=N` errors out by default — Docker refuses to publish the same host port for multiple replicas. The project handles this with a two-file compose layout:

* **`docker-compose.yml`** — the default file. `workhorse` declares `ports: ["8003:5000"]` and is implicitly single-replica. `docker compose up` works out of the box; replica #1 is host-reachable on 8003 for ad-hoc `curl http://localhost:8003/metrics`. This is the case the *Networking and host exposure* table above describes.
* **`docker-compose.scale.yml`** — opt-in overlay. Overrides workhorse's `ports:` to an empty list (`ports: []`) so the service has no host-published port and can scale to N:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.scale.yml up --scale workhorse=N
  ```

  Under this overlay, no workhorse replica is host-reachable from the developer's machine; all replicas remain reachable inside the compose network via service-name DNS (load-balanced by Docker's embedded resolver round-robin). A future Prometheus container would scrape them on the internal network without caring about host publishing.

Production deployments would either drop the host publishing entirely or sit a real load balancer in front; the overlay approach exists specifically so the *default* developer experience (`docker compose up`) is the simplest possible, while scaling remains a documented one-flag operation.

# Cross-references

This file is the entry point. Companion specs live alongside in `requirements/`:

* [`jobs.md`](./jobs.md) — job architecture (workhorse class interface, `JOB_CLASSES` registry), the validation contract (`_shared/schemas/`, `parse_into`, `ValidationError`), and per-job-type specifications for `complex_exponent` and `fourier_transform`.
* [`future.md`](./future.md) — items deliberately out of scope for the current iteration (direct external access to gate, complex-signal support for `fourier_transform`, Prometheus + Grafana containers in compose, etc.).
* [`observability.md`](./observability.md) — correlation-ID propagation, structured logging (with both `json` and `plain` formats), and the per-service metrics surface served from each service's `/metrics` endpoint.
* [`exercises.md`](./exercises.md) — DevOps-flavoured learning agenda (not part of the spec contract). Items here may or may not graduate into spec changes.
