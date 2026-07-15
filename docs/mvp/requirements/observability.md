# Observability

This document specifies how textbook-project's services surface what they are doing, in three orthogonal signals:

| Signal | Purpose | Transport | Configured by |
|---|---|---|---|
| **Correlation ID** | Tie all events for one submission together across services | `X-Correlation-ID` HTTP header + `data.correlation_id` DB column | (always on) |
| **Logs** | Textual events — forensics, debugging, "what happened, exactly?" | stdout/stderr → Docker's logging driver | `LOG_FORMAT`, `LOG_LEVEL` |
| **Metrics** | Numeric aggregates — rates, latencies, counts | `GET /metrics` endpoint on each service | (always on, posture *c*) |

The three are **independent** — logs are not metrics, metrics are not logs, correlation IDs annotate both. Adding any one of them does not displace the others.

The project takes **observability posture (c)**: every custom service exposes a Prometheus-compatible `/metrics` endpoint from day one, every interesting event is instrumented in code, but the supporting infrastructure (a Prometheus scraper, a Grafana visualizer) is deliberately deferred — see [`future.md`](./future.md). Until that infrastructure lands, the `/metrics` endpoints are useful for ad-hoc `curl` inspection during local development.

---

# Correlation ID

A correlation ID is a UUID minted at the earliest point a submission enters the system and **propagated unchanged** through every service that subsequently touches it. Every log line emitted while processing that submission carries the same UUID, so a single `jq` or `grep` query reconstructs the submission's entire cross-service history.

## Naming and header

* **Field name** in logs, metrics labels (where applicable), DB column, and code: `correlation_id`.
* **HTTP header**: `X-Correlation-ID` (capitalization follows HTTP-RFC convention for trailing acronyms; the protocol treats header names case-insensitively but the canonical form is fixed).

## Where it is minted

Two services are capable of minting a correlation ID:

* **reception** — for every inbound request from the browser. (This is the normal path today.)
* **gate** — for every inbound request that does **not** already carry an `X-Correlation-ID` header. (Today this only happens when a developer `curl`s gate directly. After the [`future.md`](./future.md) item *Direct external access to gate* lands, this will also be the path for external machine clients.)

The common pattern: **read the header if present, mint a UUIDv4 otherwise**. Same code in both services.

```python
import uuid
from contextvars import ContextVar
from aiohttp import web

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")

@web.middleware
async def correlation_id_middleware(request, handler):
    cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    token = correlation_id_var.set(cid)
    try:
        response = await handler(request)
        response.headers["X-Correlation-ID"] = cid
        return response
    finally:
        correlation_id_var.reset(token)
```

The middleware **echoes the header back on the response** so upstream callers (and the browser's DevTools network panel) can see which correlation ID was assigned.

## How it travels

```
                 X-Correlation-ID header              X-Correlation-ID header
Browser  ─────────────────────────────▶  Reception  ─────────────────────────▶  Gate
                                            │                                    │
                                            ▼                                    ▼
                                   correlation_id_var                   correlation_id_var
                                                                                 │
                                                                                 ▼
                                                                        INSERT INTO data
                                                                          (correlation_id, ...)
                                                                                 │
                                            ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─┘
                                            │
                                  asynchronous handoff via pgmq
                                            │
                                            ▼
                                       Workhorse
                                            │
                                            ▼  (reads row, sets ContextVar from
                                                row's correlation_id, then logs)
                                  correlation_id_var
```

The same UUID rides from the browser's first request all the way to workhorse's final `"done"` log line, with **no transformations** in between.

## Storage on the `data` row

Gate's transactional INSERT (see [`workflows.md`](./workflows.md) *Gate*) additionally writes the `correlation_id` column. This is the single bridge between the synchronous HTTP path (reception → gate) and the asynchronous post-queue path (workhorse, housekeeper). Without persistence on the row, workhorse — which receives only the integer `id` via pgmq — would have no way to recover the correlation ID minted by reception.

## ContextVar discipline

Every service must:

1. Run the correlation-ID middleware (gate, reception) **or** explicitly `correlation_id_var.set(...)` at the top of each processing iteration (workhorse, housekeeper), sourcing the value from the row's `correlation_id` column.
2. Use a logging filter that pulls `correlation_id` from the ContextVar at log-emission time:

   ```python
   import logging

   class CorrelationIdFilter(logging.Filter):
       def filter(self, record):
           record.correlation_id = correlation_id_var.get()
           return True
   ```

3. **Never** thread `correlation_id` manually through function signatures. The ContextVar exists precisely so unrelated business code doesn't need to know the correlation ID exists.

For services without an HTTP entry point (workhorse, housekeeper), the ContextVar is set once per message/sweep and reset in a `try/finally` block to avoid bleeding the value across iterations.

## What the browser sees

Reception's response always carries `X-Correlation-ID: <uuid>`, so users (or their browser's DevTools) can capture the ID for any submission and report it back when something goes wrong. This is the project's bare-minimum support story: "tell me your correlation ID and I'll find every log line that touched your request."

---

# Logging

## Library and destination

* **Library**: stdlib `logging`. No external logging dependency.
* **Destination**: stdout for `INFO` and below, stderr for `WARNING` and above (or both to stdout if simpler — Docker captures both equally). No file handlers. No log rotation. Docker's logging driver owns retention.
* **Encoding**: UTF-8.

## Configuration env vars

| Variable | Default | Allowed values | Meaning |
|---|---|---|---|
| `LOG_FORMAT` | `json` | `json`, `plain` | Output line shape. See below. |
| `LOG_LEVEL` | `INFO` | `TRACE`, `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | Root logger level. Lines below this level are dropped at emission time. `TRACE` is a project-defined custom level (numeric `5`, below stdlib `DEBUG`=`10`) — see *Custom `TRACE` level* below. |

`LOG_FORMAT=json` is the **production-shaped** setting: one JSON object per line, every event-relevant field a first-class key, ready to be ingested by any structured-log shipper (Loki, Fluent Bit, Elasticsearch, etc.).

`LOG_FORMAT=plain` is the **developer-shaped** setting: one human-readable line, easy to scan in a terminal tail, no `jq` required. Less queryable but more comfortable.

The two settings produce **structurally equivalent** information — `plain` does not drop any field, it just lays them out differently (see below).

## `LOG_FORMAT=json` — line shape

Every line is a valid JSON object containing **at minimum** these fields:

| Field | Type | Source | Notes |
|---|---|---|---|
| `ts` | string (ISO-8601, UTC, millisecond precision) | logger formatter | `"2026-05-27T12:25:43.182Z"` |
| `level` | string | `record.levelname` | `"INFO"`, `"WARNING"`, etc. |
| `service` | string | hard-coded per service | `"gate"`, `"workhorse"`, `"housekeeper"`, `"reception"` |
| `logger` | string | `record.name` | Python logger name, e.g. `"gate.validators.fourier_transform"` |
| `msg` | string | `record.message` after `%`-formatting | the bare human message |
| `correlation_id` | string | `correlation_id_var.get()` | UUID or `"-"` if no correlation context |

…plus any **structured extras** the caller passed via `extra={...}` — these become first-class keys at the JSON root, e.g. `type`, `name`, `field`, `reason`, `http_status`, `data_id`. Example:

```python
logger.warning(
    "yaml validation failed",
    extra={"type": "fourier_transform", "field": "signal[0]",
           "reason": "signal_element_not_real", "http_status": 400},
)
```

Produces:

```json
{"ts":"2026-05-27T12:25:43.182Z","level":"WARNING","service":"gate","logger":"gate.validators.fourier_transform","msg":"yaml validation failed","correlation_id":"9a3e2c1f-4b8d-4d6e-a0b3-7c2e8a1f0d9b","type":"fourier_transform","field":"signal[0]","reason":"signal_element_not_real","http_status":400}
```

(displayed on one line; line-wrapped here for readability.)

Querying with `jq` becomes trivial:

```bash
docker compose logs --no-log-prefix | jq -c 'select(.correlation_id == "9a3e2c1f-...")'
docker compose logs --no-log-prefix gate | jq -c 'select(.level == "WARNING") | {ts, reason, type}'
```

## `LOG_FORMAT=plain` — line shape

Each line has the fixed layout:

```
<ts> <LEVEL> <correlation_id> <message text> [key=value key=value ...]
```

with these rules:

* `<ts>` — `%Y-%m-%d %H:%M:%S %Z` (e.g. `2026-05-27 12:54:19 EEST`). System timezone, not forced UTC, because plain mode targets human readability.
* `<LEVEL>` — `record.levelname`, padded to 8 characters left-aligned for column-alignment (`INFO    `, `WARNING `, etc.).
* `<correlation_id>` — the full UUID, or `"-"` if no correlation context is set.
* `<message text>` — the result of `record.getMessage()`, i.e. the `%`-formatted message.
* **Structured extras**, if any, are appended to the **very end of the line** as `key=value` pairs separated by single spaces. Never interleaved into the middle of the line. Values containing spaces or special characters are double-quoted (`field="something with spaces"`). The order of extras is the order the caller passed them in `extra={...}` (Python dict insertion order).

Example line for the same `logger.warning` call as above:

```
2026-05-27 12:25:43 EEST WARNING  9a3e2c1f-4b8d-4d6e-a0b3-7c2e8a1f0d9b yaml validation failed type=fourier_transform field=signal[0] reason=signal_element_not_real http_status=400
```

`grep` still works, just not `jq`:

```bash
docker compose logs --no-log-prefix | grep '9a3e2c1f-4b8d-4d6e-a0b3-7c2e8a1f0d9b'
docker compose logs --no-log-prefix gate | grep 'WARNING' | grep 'reason=signal_element_not_real'
```

## Log levels — when to use what

* **`TRACE`** — project-defined custom level (numeric `5`, below `DEBUG`), registered at startup via `logging.addLevelName(5, "TRACE")`. Reserved for ultra-high-frequency, low-signal events that would drown the logs even at `DEBUG`: successful health-probe responses (`/livez`, `/readyz`, `/startupz` returning `200`) and successful `/metrics` responses. Silenced by default (`LOG_LEVEL=INFO`); set `LOG_LEVEL=TRACE` to surface it. See *Custom `TRACE` level* below.
* **`DEBUG`** — extra-verbose diagnostic output that is silenced by default. Off-path-of-normal-operation detail. Enable for a single service via env override when actively debugging.
* **`INFO`** — significant lifecycle events: service startup, submission received, message processed, sweep completed. Default visibility.
* **`WARNING`** — recoverable abnormality the caller should know about: validation failures, transient connection retries, abandonment recovery. Counts up.
* **`ERROR`** — non-recoverable failures of a *single* unit of work (one row's processing, one HTTP request). The service continues running. Should be inspectable; ideally has a corresponding metric counter increment.
* **`CRITICAL`** — the service cannot continue. Used for unrecoverable startup failures (DB unreachable after retries, missing migration, malformed env vars). Followed immediately by process exit.

## What every service logs at minimum

Per service, the spec mandates at least:

* **Service startup** (`INFO`) — service name, version (if available), DB pool size, listen port, log format, log level.
* **Service shutdown** (`INFO`) — graceful or not, current in-flight work.
* **Every HTTP request** (gate, reception) — at the end of the request, `INFO` for 2xx/3xx, `WARNING` for 4xx, `ERROR` for 5xx, with method, path, status, duration in milliseconds. **Exception:** the health-probe paths (`/livez`, `/readyz`, `/startupz`) and `/metrics` are logged at `TRACE` instead of `INFO` when they return `200`, so the frequent orchestrator/scrape traffic does not drown the logs (see *Custom `TRACE` level* below). For MVP the probes always return `200`, so they always log at `TRACE`; if `/metrics` raises an error it is logged at `ERROR`. Promoting non-`200` probe responses to `WARNING`/`ERROR` is deferred (see [`future.md`](./future.md)).
* **Every job processed** (workhorse) — `INFO` with row `id`, `type`, outcome (`done`/`error`), duration; if outcome is `error`, also `WARNING` with `reason`.
* **Every sweep** (housekeeper) — `INFO` with rows deleted, duration.
* **Every unhandled exception** — `ERROR` with full traceback (use stdlib's `logger.exception(...)` so the traceback is captured automatically).

Additional logs at the developer's discretion.

## Formatter implementation: built-in `LogRecord` attribute filter

Both formatters (`json` and `plain`) share a single allowlist of stdlib `LogRecord` built-in attributes to exclude from the emitted output. The allowlist is hard-coded in `services/project_library/log.py` as a module-level frozenset:

```python
_LOGRECORD_BUILTINS = frozenset({
    "args", "asctime", "created", "exc_info", "exc_text", "filename",
    "funcName", "levelname", "levelno", "lineno", "message", "module",
    "msecs", "msg", "name", "pathname", "process", "processName",
    "relativeCreated", "stack_info", "thread", "threadName", "taskName",
})
```

Formatter logic: any attribute on `record.__dict__` that is **not** in `_LOGRECORD_BUILTINS`, **not** one of the six mandatory JSON keys (`ts`, `level`, `service`, `logger`, `msg`, `correlation_id`), and **not** an underscore-prefixed name is emitted — as a JSON-root key in `json` mode, or as a trailing `key=value` pair in `plain` mode. The `correlation_id` value itself is supplied by the `CorrelationIdFilter` described above (see *ContextVar discipline*).

If a future Python version adds a new `LogRecord` attribute (e.g. `taskName` arrived in 3.12 and is already in the set above), it must be added to `_LOGRECORD_BUILTINS` before upgrading.

The formatters live in `services/project_library/log.py` (formatters + `_LOGRECORD_BUILTINS` + `CorrelationIdFilter` + `setup()`); the correlation-ID middleware and `correlation_id_var` live in a separate `services/project_library/correlation.py` (see [`dependencies.md`](./dependencies.md) *`project_library` module split*).

## Tracebacks: the `exc_info` key

`exc_info` appears in `_LOGRECORD_BUILTINS` (so it is never emitted by the generic extras pass), but the formatter **special-cases** it: when a record carries exception info (e.g. via `logger.exception(...)`), the formatter renders the traceback into a string and surfaces it under a dedicated **`exc_info`** key in `json` mode (a first-class JSON key, **not** appended onto `msg`). In `plain` mode the traceback is appended on following lines as stdlib's default formatter does. This keeps `msg` clean and the traceback independently queryable in structured-log tooling.

## Custom `TRACE` level

The project registers a custom logging level **`TRACE`** with numeric value `5` (below stdlib `DEBUG`=`10`) via `logging.addLevelName(5, "TRACE")`, plus a convenience `logger.trace(...)` helper, set up once in `services/project_library/log.py`. It is a valid `LOG_LEVEL` value (see *Configuration env vars*). Its sole current use is to demote the highest-frequency, lowest-signal access logs — successful health-probe (`/livez`, `/readyz`, `/startupz`) and `/metrics` responses — so they are invisible under the default `LOG_LEVEL=INFO` but recoverable with `LOG_LEVEL=TRACE`.

---

# Metrics

## Posture and library

Posture (c) — every custom service exposes a Prometheus-format `/metrics` endpoint, in addition to its other routes. No Prometheus scraper is included in the current `docker-compose.yml`; adding it is tracked in [`future.md`](./future.md).

* **Library**: [`prometheus_client`](https://pypi.org/project/prometheus-client/), the official Python instrumentation library.
* **Endpoint**: `GET /metrics` on the same aiohttp app (and therefore the same port — `HTTP_LISTEN_PORT`, default `5000`) for **all four custom services**. Workhorse and housekeeper, which would otherwise be headless asyncio loops, run a minimal aiohttp app concurrently with their background loops solely to serve this endpoint.
* **Content type**: `text/plain; version=0.0.4; charset=utf-8` (`prometheus_client.CONTENT_TYPE_LATEST`).
* **Handler implementation** (identical across all four services):

  ```python
  from aiohttp import web
  from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, REGISTRY

  async def metrics_handler(request):
      return web.Response(
          body=generate_latest(REGISTRY),
          content_type=CONTENT_TYPE_LATEST,
      )

  app.router.add_get("/metrics", metrics_handler)
  ```

## Default collectors

`prometheus_client` auto-registers per-process collectors (`process_*`, `python_*`, `python_gc_*`). These appear at `/metrics` without any developer action and are useful for "is this service stuck?" diagnostics. They are part of the contract — do not disable them.

**One registry per process.** Each service uses the default global `prometheus_client.REGISTRY`. For workhorse and housekeeper — which run an HTTP API and a background loop in the **same** process — both halves register against that one shared registry, so a single `/metrics` response exposes complete, aggregated metrics for the web server and the background loop together.

## Per-service metric set

The following metrics are the **minimum** each service must register. Developers may add more; they may not remove these without updating this document.

### gate

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `gate_submissions_total` | Counter | `type`, `outcome` | Inbound submissions, by job type and final outcome. `outcome` ∈ `accepted` \| `rejected_validation` \| `rejected_unknown_type` \| `rejected_malformed`. |
| `gate_validation_failures_total` | Counter | `type`, `reason` | Subset of `rejected_validation` broken down by failing rule. `reason` is a short snake_case identifier matching the failing validation rule (e.g. `signal_too_short`, `signal_element_not_real`, `both_sample_rate_and_t_step_present`). |

### workhorse

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `workhorse_messages_processed_total` | Counter | `type`, `outcome` | Pgmq messages handled. `outcome` ∈ `success` \| `error`. `success` means the job finished and was finalized as `status='done'`; `error` covers everything else workhorse decided to finalize as `status='error'` (compute raised, `errormsg()` non-empty, asyncio timeout, re-validation failure, etc.). The fine-grained breakdown is left to logs (see *Minimum logging requirements*). |
| `workhorse_processing_timeouts_total` | Counter | `type` | Dedicated headline counter incremented every time `compute()` raises `asyncio.TimeoutError` (i.e. exceeds the effective `max_processing_time`). Timeouts also contribute to `workhorse_messages_processed_total{outcome="error"}`; this dedicated counter is kept so the "are we hitting our time budgets" question is a one-line query without needing a logs join. |
| `workhorse_in_flight` | Gauge | — | Whether this replica is currently computing a job. **Unlabelled** — job type is irrelevant; only busy-vs-idle matters. With batch size hard-coded to `1`, it stays at `0` or `1` per replica. Incremented on entering `compute()`, decremented in a `finally` block. |

### housekeeper

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `housekeeper_sweeps_total` | Counter | — | Number of sweep iterations completed (successful or otherwise). |
| `housekeeper_rows_deleted_total` | Counter | — | Cumulative rows deleted from the `data` table. |

### reception

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `reception_http_requests_total` | Counter | `path`, `method`, `status` | HTTP responses returned to the browser. `path` is the route template (`/api/data`, `/api/data/{id}`, `/api/data/{id}/result`, `/api/submit`, `/`, `/static/*`), **not** the resolved path — keeps cardinality bounded. |
| `reception_http_request_duration_seconds` | Histogram | `path`, `method` | Per-route latency. |
| `reception_submissions_total` | Counter | `outcome` | Subset of `/api/submit` requests. `outcome` ∈ `accepted` \| `rejected_by_gate` \| `network_error`. |
| `reception_gate_proxy_duration_seconds` | Histogram | — | Latency of the upstream `PUT /submit` call. Default buckets. |

## Cardinality discipline

Prometheus stores one time-series per distinct label-value combination. Labels must therefore be **low-cardinality enumerations**, never unbounded identifiers:

* ✅ `type` (currently two values: `complex_exponent`, `fourier_transform`).
* ✅ `outcome`, `reason`, `result`, `status` (handful of enum values each).
* ✅ `path` when it is a **route template** (not the resolved path).
* ❌ `correlation_id` (unbounded UUID). **Never** put `correlation_id` on a metric label.
* ❌ `data_id` (unbounded integer). Never put `data_id` on a metric label.
* ❌ User-supplied strings (e.g. the YAML's `name` field). Never put on a metric label.

The rule of thumb: if you cannot enumerate every possible value of a label in advance, it does not belong on a metric.

**Caveat — workhorse `type` label.** Under normal operation, `workhorse_messages_processed_total`'s `type` label is bounded to the keys of `JOB_CLASSES` (currently `complex_exponent`, `fourier_transform`). The unknown-type error path in workhorse (see [`jobs.md`](./jobs.md), *Job architecture*) emits this metric with the row's raw `type` string as the label value, so an adversarial direct SQL insert with a garbage `type` would add one extra value per typo. The project deliberately accepts this in exchange for the bogus value being human-visible in alert queries (`{type="some_typo"}` immediately points to the offending row class). If this ever becomes a real problem we can switch to a normalized `type="unknown"` sentinel.

## Default histogram buckets

For all `*_duration_seconds` histograms, use `prometheus_client`'s default buckets unless the service has a reason to override. They cover the millisecond-to-tens-of-seconds range, which is appropriate for everything in this project.

---

# Health probes

Each of the four custom services exposes three probe endpoints on the same aiohttp app as `/metrics` (i.e. on `HTTP_LISTEN_PORT`, default `5000`), following Kubernetes' kube-apiserver naming convention:

| Path | Probe role | Current implementation | Future implementation |
|---|---|---|---|
| `GET /livez` | Liveness — "is the process up?" | Returns `200 OK` unconditionally. | Stays trivial; if it ever fails the orchestrator should restart the container. |
| `GET /readyz` | Readiness — "can this instance serve traffic?" | Returns `200 OK` unconditionally. | Checks the DB pool is acquired and a `SELECT 1` succeeds within a short timeout. Returns `503` when not ready, so a load balancer drains the instance. |
| `GET /startupz` | Startup — "has initialization finished?" | Returns `200 OK` unconditionally. | Returns `200` only after the service has finished its one-shot bootstrap (DB pool created, initial pgmq peek for workhorse/housekeeper, etc.). Kubernetes uses this to delay liveness/readiness until startup is done. |

The "future implementation" column is tracked as a deferred item in [`future.md`](./future.md) (*Real liveness / readiness / startup checks*).

Compose `healthcheck:` block for each custom service hits `/livez`:

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "import urllib.request,sys; urllib.request.urlopen('http://localhost:5000/livez', timeout=2); sys.exit(0)"]
  interval: 5s
  timeout: 3s
  retries: 6
  start_period: 5s
```

---

# Configuration summary

The env vars introduced or referenced by this document, consolidated:

| Variable | Default | Consumed by | Defined where |
|---|---|---|---|
| `HTTP_LISTEN_PORT` | `5000` | gate, workhorse, housekeeper, reception | [`configuration.md`](./configuration.md) *Shared across services* |
| `LOG_FORMAT` | `json` | gate, workhorse, housekeeper, reception | [`configuration.md`](./configuration.md) *Shared across services* |
| `LOG_LEVEL` | `INFO` | gate, workhorse, housekeeper, reception | [`configuration.md`](./configuration.md) *Shared across services* |

No observability-specific variables live outside the shared table — the same `LOG_FORMAT` value applies to every service in a given run, by design.
