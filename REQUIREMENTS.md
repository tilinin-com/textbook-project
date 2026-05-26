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

For development debuggability, **every service that listens on a TCP port publishes that port to the host**:

| Service | Host port → container port |
|---|---|
| postgres | `5432:5432` |
| gate | `8080:8080` |
| reception | `8000:8000` |

Despite gate being reachable on the host, the **browser only ever talks to reception**. Submissions enter via reception's `PUT /api/submit`, which proxies to gate internally. Direct browser-to-gate use is out of scope for the current scope of work and is tracked separately in `future.md`.

## Project layout

```
textbook-project/
  REQUIREMENTS.md
  future.md
  docker-compose.yml
  services/
    _shared/            # Python package shared by gate/workhorse/housekeeper/reception
                        # (DB helpers, YAML schema definitions, env-var helpers)
    postgres/           # Dockerfile building postgres:17 + pgmq from source
    migrator/           # Alembic env, versions/, Dockerfile
    gate/               # aiohttp service, app/, Dockerfile, requirements.txt
    workhorse/          # asyncio loop, app/, Dockerfile, requirements.txt
    housekeeper/        # asyncio loop, app/, Dockerfile, requirements.txt
    reception/
      app/              # aiohttp service
      static/
        plotly.min.js   # vendored from plotly.js v3.5.1, no CDN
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

# Job architecture
Each job type is implemented (in workhorse) as separate class named accordingly. There are universal class methods that act as interfaces. Basic way of doing "job" is:
* deserialize input json (that comes from database)
* get 'type' field and determine which class to use for new computation object
* determine timeouts and set pgmq visibility and asyncio timeouts accordingly
* then in asyncio loop:
  * create new computation "object" passing deserialized dict into constructor of chosen class. Constructor must simply ignore unknown fields, however - it should fail if required fields are missing. So this is "tolerant reader" strategy.
  * do object.compute().
  * object NEVER communicates to database or any external network resources, this is pure local data transformation (primarily - pure math.)
  * if object.errormsg() returns non-empty string - then this is error and set status = error
  * if no error - then status = done and results are returned from object.result()
* go to next new workhorse loop
* So it is mandatory for each such "job-type-class" to implement compute(), errormsg() and result() methods.
* Each such class must be in separate file inside workhorse codebase and imported once on application startup.

# Job types

## `complex_exponent`

YAML(or equal json) submission format:

```yaml
type: complex_exponent
name: some name
magnitude: 1.5             # real
shift: "1+2j"              # complex; either a quoted string parseable by Python's
                           # complex() (e.g. "1+2j", "1.5", "-3-4j"), OR a bare YAML
                           # number (treated as the real part, imaginary part = 0)
frequency: 2.0             # real
phase: 0.5                 # real, radians
t_min: 0.0                 # mandatory; real
t_max: 5.0                 # mandatory; real, strictly greater than t_min
t_step: 0.01               # mandatory; positive, strictly less than (t_max - t_min)
max_processing_time: 10    # OPTIONAL; positive seconds. Falls back to
                           # WORKHORSE_DEFAULT_PROCESSING_TIMEOUT if omitted.
```

The author of the YAML(or json) is responsible for choosing `t_min`, `t_max`, and `t_step` appropriately for the rendered plot, and for setting `max_processing_time` when the expected wall-time exceeds the default.

Computation:

\[ f(t) = \text{magnitude} \cdot e^{\,i\,(2\pi \cdot \text{frequency} \cdot t + \text{phase})} + \text{shift} \]

sampled at `t = t_min, t_min + t_step, t_min + 2*t_step, …, t_max`. Implemented with `numpy.arange(t_min, t_max + 0.5*t_step, t_step)` so the final sample at `t_max` is always included up to floating-point tolerance.

Result: `result.figures` is a single-element list with `name: "Complex exponent"`. The figure is a single Plotly `Scatter3d` trace with `mode = 'lines'`, axes mapped as:

* `x = t`,
* `y = Re(f(t))`,
* `z = Im(f(t))`.

Default Plotly 3D camera. With this mapping the trace appears on screen as a helix (which it literally is). Because `figures.length === 1`, the popup hides the `name`.

## `fourier_transform`

Computes the discrete Fourier transform of a real-valued, uniformly-sampled signal and renders the input signal alongside its complex spectrum in 3D.

YAML(or equal json) submission format:

```yaml
type: fourier_transform
name: some name
signal: [x1, x2, ..., xn]   # mandatory; list of finite real numbers; n >= 2
sample_rate: 44100          # mandatory IFF t_step is absent; positive number, Hz
t_step: 2.27e-5             # mandatory IFF sample_rate is absent; positive number, seconds.
                            # Specify EXACTLY ONE of sample_rate or t_step.
t_start: 0.0                # OPTIONAL; finite real, default 0.0. Time coordinate of signal[0].
window: none                # OPTIONAL; one of {none, hann, hamming, blackman, bartlett}.
                            # Default: none. NumPy-native only; no scipy dependency.
detrend: false              # OPTIONAL; boolean. If true, np.mean(signal) is subtracted
                            # before windowing and FFT. Default: false.
max_processing_time: 10     # OPTIONAL; positive seconds. Falls back to
                            # WORKHORSE_DEFAULT_PROCESSING_TIMEOUT if omitted.
```

**Validation** (performed by gate; on the first failed rule it returns `400 {"error": "<message>"}`):

* `signal` must be a list of **finite real numbers** (NaN, Inf, complex-string values, booleans, strings, and nulls are rejected), with `len(signal) >= 2`;
* **exactly one** of `sample_rate` or `t_step` must be present, and is a positive finite number — specifying both, or neither, is rejected;
* `t_start` (if present) must be a finite real number;
* `window` (if present) must be one of: `none`, `hann`, `hamming`, `blackman`, `bartlett`;
* `detrend` (if present) must be a boolean (`true` / `false`);
* `max_processing_time` (if present) must be a positive finite number.

There is no upper bound on `len(signal)`; the author of the YAML is responsible for sizing the signal and for raising `max_processing_time` when N is large.

**Computation.** Let `N = len(signal)` and `dt = 1/sample_rate` if `sample_rate` was supplied, else `dt = t_step`. Workhorse performs, in this exact order:

1. `s = np.array(signal, dtype=float)`
2. if `detrend`: `s = s - s.mean()`
3. if `window != "none"`: `s = s * w(N)` where `w` is one of `np.hanning`, `np.hamming`, `np.blackman`, `np.bartlett`
4. `X = np.fft.fft(s) / N`                                                  # full two-sided spectrum; divide by N (strict, no window-amplitude correction)
5. `f = np.fft.fftfreq(N, d=dt)`
6. if `t_start != 0`: `X = X * np.exp(-1j * 2*np.pi * f * t_start)`         # time-shift theorem
7. `X = np.fft.fftshift(X);  f = np.fft.fftshift(f)`                         # DC in the middle, negative frequencies on the left

Detrending precedes windowing so that the subtracted quantity is the signal's true mean rather than the (shape-dependent) mean of the windowed signal. The `/N` normalization is applied strictly even when a window is in use, so the window's amplitude attenuation is **visible** in the spectrum (a Hann window roughly halves the spike heights compared to `window: none`); this is the textbook-pedagogical choice — the user can see what windowing does to amplitudes. Likewise, `t_start ≠ 0` visibly rotates each bin's complex value in the Re-Im plane (the time-shift theorem); the helix's stem lengths are unchanged but their orientations shift with frequency.

**Result.** `result.figures` is a **two-element list** rendered horizontally in the popup:

1. **Signal** (`name: "Signal"`) — 2D Cartesian plot of the input signal.
   * single Plotly `Scatter` trace with `mode = "lines"`;
   * `x = t_start + n·dt` for `n = 0..N-1` (the time axis honours `t_start`);
   * `y = signal` — the **raw** values from the YAML. Windowing and detrending do NOT affect this panel; it is a faithful echo of `input`;
   * x-axis title `"t, s"`, y-axis title `"Level"`;
   * no in-figure title (the HTML `<h3>` "Signal" above the plot is sufficient).

2. **Fourier transform** (`name: "Fourier transform"`) — 3D Cartesian plot of the complex spectrum. Axes mapped as:
   * `x = f` (frequency, Hz, fftshift'd so DC is centred),
   * `y = Re(X(f))`,
   * `z = Im(X(f))`.

   Two `Scatter3d` traces in the same figure, both in Plotly's default first colour (`#1f77b4`), both with `showlegend = False`:

   * **stems** (`mode = "lines"`, `line.width = 2`): N disconnected line segments from `(f_k, 0, 0)` (the foot, on the frequency axis) to `(f_k, Re(X[k]), Im(X[k]))` (the tip, the spectrum value at that frequency). Each stem lies in the y-z plane at its frequency — strictly orthogonal to the f-axis. Implemented by interleaving `None` separators in the coordinate arrays so they render as N disconnected segments:
     ```
     x = [f0, f0, None, f1, f1, None, ..., f_{N-1}, f_{N-1}]
     y = [0,  Re0, None, 0, Re1, None, ..., 0, Re_{N-1}]
     z = [0,  Im0, None, 0, Im1, None, ..., 0, Im_{N-1}]
     ```
   * **curve + tips** (`mode = "lines+markers"`, `line.width = 3`, `marker.size = 5`): connects all the stem tips in order of ascending frequency, with markers at each tip; `x = f`, `y = X.real`, `z = X.imag`. Hover stays on (the user sees `(f, Re, Im)` per bin).

   x-axis title `"f, Hz"`, y-axis title `"Re(X(f))"`, z-axis title `"Im(X(f))"`. Default Plotly 3D camera. No in-figure title. With this mapping the spectrum reads as a stem-plot wrapped in a continuous track — a rollercoaster / DNA-strand visualization of the complex spectrum that makes conjugate symmetry visible by inspection (for real input the curve is symmetric in `Re` and anti-symmetric in `Im` across `f = 0`).


# Configuration

All configuration is consumed from environment variables.

## Shared across services

| Variable | Default | Consumed by | Meaning |
|---|---|---|---|
| `PG_DSN` | `postgresql://app:app@postgres:5432/textbookproject` | migrator, gate, workhorse, housekeeper, reception | Postgres connection string |
| `GATE_URL` | `http://gate:8080` | reception | Base URL used by reception to proxy `PUT /api/submit` to gate |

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
