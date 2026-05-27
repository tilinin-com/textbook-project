# Open questions

Items the spec (`requirements.md`, `jobs.md`, `observability.md`, `future.md`) does not yet pin down. Grouped by how blocking they are for starting implementation. Each item ends with a placeholder for the answer once decided; once an item is resolved, fold it back into the appropriate spec file and remove it from here.

## Blocking — must be answered before any meaningful code

### 1. `name` field validation

`data.name` is `text not null` and gate extracts it from the YAML, but `jobs.md`'s per-type *Validation* lists never mention `name`. Where does the rule live — inside every `*Schema` dataclass, or as a generic top-of-gate pre-check? What is the rule (non-empty? trimmed? max length? allowed characters?)? Same question for `type`: gate's example does `SCHEMAS[payload.get("type")]` and catches `KeyError`, which collapses "missing `type` key", "`type: null`", and "unknown type" into the same `400 "unknown or missing type"`. Confirm that collapse is intentional.

**Answer:**

Cross-type fields (`name`, `max_processing_time`) live on a shared `JobBase` `@dataclass` in `services/_shared/schemas/_base.py`, validated in its `__post_init__`. Every concrete `*Schema` inherits from `JobBase` and calls `super().__post_init__()` first. `type` is *not* a dataclass field — gate dispatches on it before `parse_into`, and workhorse already has it via `row["type"]`. Validation rules:

- `name`: must be a string; after `.strip()` must be non-empty; max length 200 characters; no other character restrictions.
- `max_processing_time` (optional, default `None`): must be `int` or `float` (booleans rejected via explicit `isinstance(x, bool)` pre-check), `math.isfinite`, and strictly positive. No upper bound.
- `type` validation collapses three failure modes — missing key, `type: null`, unknown value — into a single `400 {"error": "unknown or missing type"}`. Intentional; keeps gate's dispatch one `try/except KeyError`.

Cross-link: every concrete schema's *Validation* subsection in `jobs.md` lists "name (inherited from JobBase)" and "max_processing_time (inherited from JobBase)" alongside the type-specific rules, so the per-type doc remains complete on its own. As part of the spec edit, `complex_exponent` also gains a full *Validation* subsection symmetric to `fourier_transform`'s (currently its rules live only as inline comments on the YAML example).

### 2. Wire format for timestamps in `GET /api/data`

The frontend formats with `Date.toLocaleString()`, which expects an ISO-8601 string. The spec never says how `received_at` / `processing_start` / `processing_stop` come out of the JSON payload — asyncpg returns `datetime` objects, and `json.dumps` does not serialize those by default. Decide the on-the-wire shape (presumably `"2026-05-27T13:08:00.123Z"` UTC ISO-8601) and document it.

**Answer:**

- **DB:** unchanged — `timestamptz` columns populated with `now()` (Postgres stores UTC internally).
- **Wire (`GET /api/data`):** ISO-8601, UTC, millisecond precision, trailing `Z`. Example: `"2026-05-27T13:08:00.123Z"`. `received_at` is always present; `processing_start` / `processing_stop` are `null` when their column is `NULL`.
- **Conversion site:** reception serializes. Reception reads rows from `data` via asyncpg (getting `datetime` objects), and a small helper formats them to the ISO-8601 string before `json.dumps`. The query stays plain `SELECT ... FROM data`.
- **Browser:** uses `new Date(<iso_string>).toLocaleString()` so the rendered time follows the user's locale and local timezone. The UTC→local conversion lives entirely in the browser.

### 3. aiohttp body-size limit

Default `client_max_size=1 MiB` will silently 413 any `fourier_transform` submission whose `signal` is more than roughly 130 k floats as YAML. Both gate and reception need an explicit value (or "no limit"). Pick a number.

**Answer:**

- **Limit:** configurable via a new shared env var added to `requirements.md` *Configuration* → *Shared across services*:

  | Variable | Default | Consumed by | Meaning |
  |---|---|---|---|
  | `CLIENT_MAX_BODY_SIZE` | `16777216` (16 MiB, i.e. `16 * 1024 * 1024` bytes) | gate, reception | Upper bound on inbound HTTP request body size. Used by both services so reception does not 413 before gate sees the request — operators bumping the limit must change the value once at the compose level and both services pick it up. |

  Wired into `web.Application(client_max_size=int(os.environ.get("CLIENT_MAX_BODY_SIZE", 16 * 1024 * 1024)))` in both gate and reception. The resolved value is included in each service's startup log line (`INFO` "service startup"), alongside listen port, log format, and DB pool sizes.
- **413 response shape:** override aiohttp's default plain-text 413 with a JSON body `{"error": "request body exceeds <N> bytes"}` (where `<N>` is the configured `CLIENT_MAX_BODY_SIZE` value, so the message reflects whatever the operator set) on both services, keeping every error response in the project JSON-shaped. Implemented via a small middleware that catches `web.HTTPRequestEntityTooLarge` and rewrites the response body and `Content-Type`.

### 4. Postgres data volume

Compose layout never mentions a named volume mount for `/var/lib/postgresql/data`. Do we keep state across `docker compose down`, or is wipe-on-down the intended dev experience?

**Answer:**

Named volume `pgdata` mounted at `/var/lib/postgresql/data` on the postgres service, declared at the top of `docker-compose.yml` (`volumes: { pgdata: {} }`). Data survives `docker compose down`; only `docker compose down -v` wipes it. `requirements.md` *Basic architecture* gains a note that the volume is for developer convenience — the project tolerates being nuked and `migrator` re-runs cleanly from an empty database.

### 5. Workhorse host-port + scaling reconciliation

Spec says "scaling beyond one replica means only replica #1 retains its host-published port" — but `docker compose up --scale workhorse=N` with `ports: "8003:5000"` declared on the service errors out by default. Decide the concrete mechanism (drop the `ports:` block when scaling, use the `8003-8009:5000` host-range form, document a separate "scaled" compose overlay, etc.) so the compose file does not lie.

**Answer:**

Two-file compose layout:

- **`docker-compose.yml`** — default file. `workhorse` declares `ports: ["8003:5000"]` and is implicitly single-replica. `docker compose up` works out of the box, replica #1 is host-reachable on 8003 for ad-hoc `curl http://localhost:8003/metrics`. This is the case the spec's *Networking and host exposure* table describes.
- **`docker-compose.scale.yml`** — overlay. Overrides workhorse's `ports:` to an empty list (`ports: []`) so the service has no host-published port and can scale to N. Used as:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.scale.yml up --scale workhorse=N
  ```

  When this overlay is active, no workhorse replica is host-reachable; all replicas are reachable inside the docker network via service-name DNS (load-balanced by Docker's embedded resolver). A future Prometheus container would scrape them on the internal network without caring about host publishing.

`requirements.md` *Scaling* is updated to describe this opt-in overlay mechanism instead of the previous "only replica #1 retains its port" wording (which presupposed a single compose file shape that cannot actually exist).

---

## Strongly recommended — small but every reviewer will ask

### 6. Reception's `X-Correlation-ID` forwarding to gate

The diagram in `observability.md` clearly *implies* reception sets the header on the proxied `PUT /submit`, but the prose for the proxy step in `requirements.md` (Reception HTTP API table) only says "forwards the request body unchanged". One sentence to make it explicit ("preserving `Content-Type` and `X-Correlation-ID`") removes the ambiguity.

**Answer:**

Rewrite the `PUT /api/submit` row in `requirements.md` *Reception HTTP API* to read:

> Forwards the request body (raw YAML bytes, `Content-Type: application/x-yaml`) and propagating `X-Correlation-ID` from reception's `correlation_id_var` to gate's `PUT /submit` so gate logs under the same UUID. Returns gate's response verbatim.

### 7. Job class `result()` return shape

`jobs.md` says `result=object.result()`, and `requirements.md` says workhorse stores `{"figures": [...]}`. Confirm `result()` returns the full `{"figures": [...]}` dict (not just the list, not a JSON string).

**Answer:**

`result()` returns the full `{"figures": [...]}` dict (not just the list, not a JSON string). The workhorse processing loop is the sole place where `json.dumps` runs before the DB write. Each figure entry has the shape `{"name": <str>, **fig.to_dict()}`, i.e. `name` plus the Plotly figure JSON that `plotly.js` accepts directly.

### 8. "`<comprehensive description>`" on compute exceptions

`requirements.md` *General workflow* says workhorse writes `{"error":"<comprehensive description>"}` on any non-timeout exception. Decide the content: `str(e)` only, `f"{type(e).__name__}: {e}"`, or full traceback. Reception will display this verbatim in the popup as plain text.

**Answer:**

`result.error = f"{type(e).__name__}: {e}"`. Single-line, includes the exception class name, compact enough for the popup. Side-channel: the full traceback is still emitted in the workhorse log via `logger.exception(...)` at `ERROR` level — already required by `observability.md` *What every service logs at minimum* ("Every unhandled exception — `ERROR` with full traceback") — so the forensic trail is not degraded.

**Plus — surface `correlation_id` in the error popup as a separate header.** The DB already carries `correlation_id` per row, so the error message itself does not need to embed the UUID. Instead, reception exposes `correlation_id` through the *bulk* endpoint the table already polls, the browser caches it per-row, and the popup reads from cached row data without an extra fetch:

- **`/api/data` projection.** Extend the endpoint's projection from `id, received_at, processing_start, processing_stop, name, type, status` to `id, received_at, processing_start, processing_stop, name, type, status, correlation_id`. The bulk endpoint still excludes `input` and `result`; only `correlation_id` is added. (`/api/data/{id}/result` is **unchanged** — its response stays the parsed `result` document.)
- **`data.correlation_id` column note.** Strike the "Not exposed to the browser-facing UI" clause from the column's note in `requirements.md` *Database schema*. Replace with: "Exposed to the browser via `GET /api/data` (added to the projection) so reception's error popup can display it. The browser still uses `id` as the human-facing row identifier in the table."
- **Rendering change** (extends `requirements.md` *General workflow*, "view result" bullet, error-status sub-case):

  > If `status` was `error`: the popup shows two stacked elements with the same vertical layout used for multi-figure success popups:
  > 1. an HTML `<h3>` carrying `Correlation ID: <uuid>` (same style as the figure-name headers used above plots in the multi-figure case), sourced from the cached row data (no extra fetch), so the user can copy the UUID and quote it when filing a support report;
  > 2. below it, `result.error` rendered as plain text.

  Success popups are unchanged: no correlation-id header, single-figure and multi-figure rendering stays exactly as already specified. The correlation_id is only made visible to the user when something went wrong and a support report is plausible.

This keeps every workhorse-written and gate-written error message terse (no `(correlation_id=...)` suffix anywhere in `data.result`), while still giving the human user a one-glance support handle whenever the popup actually displays an error.

### 9. Healthchecks for the four custom services

Postgres has `pg_isready`; the four Python services don't have a defined healthcheck. Options: nothing (rely on `depends_on: service_started`), reuse `GET /metrics` as a 200-OK liveness probe, or add a dedicated `GET /health`. Affects compose and CI behavior.

**Answer:**

Each of the four custom services exposes three probe endpoints on the same aiohttp app as `/metrics` (i.e. on `HTTP_LISTEN_PORT`, default `5000`), following Kubernetes' kube-apiserver naming convention:

| Path | Probe role | Current implementation | Future implementation (tracked in `future.md`) |
|---|---|---|---|
| `GET /livez` | Liveness — "is the process up?" | Returns `200 OK` unconditionally. | Stays trivial; if it ever fails the orchestrator should restart the container. |
| `GET /readyz` | Readiness — "can this instance serve traffic?" | Returns `200 OK` unconditionally. | Checks the DB pool is acquired and a `SELECT 1` succeeds within a short timeout. Returns `503` when not ready, so a load balancer drains the instance. |
| `GET /startupz` | Startup — "has initialization finished?" | Returns `200 OK` unconditionally. | Returns `200` only after the service has finished its one-shot bootstrap (DB pool created, initial pgmq peek for workhorse/housekeeper, etc.). Kubernetes uses this to delay liveness/readiness until startup is done. |

Compose healthcheck (replaces the previously-unspecified custom-service `healthcheck:` block) hits `/livez`:

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "import urllib.request,sys; urllib.request.urlopen('http://localhost:5000/livez', timeout=2); sys.exit(0)"]
  interval: 5s
  timeout: 3s
  retries: 6
  start_period: 5s
```

`future.md` gains a new item: **"Real liveness / readiness / startup checks"** — replace the placeholder `200 OK` bodies of `/livez` / `/readyz` / `/startupz` with the real semantics described in the table above, once the project gains a Kubernetes deployment that actually consumes them.

### 10. asyncpg pool sizing

`observability.md` says startup logs include "DB pool size", which presupposes a pool. No env var is defined for it. Pick a default (e.g. `PG_POOL_MIN` / `PG_POOL_MAX` per service, or hard-coded constants) and document.

**Answer:**

Two new env vars in `requirements.md` *Configuration* → *Shared across services*, consumed by gate, workhorse, housekeeper, and reception:

| Variable | Default | Meaning |
|---|---|---|
| `PG_POOL_MIN_SIZE` | `1` | Minimum number of connections kept open in the asyncpg pool. |
| `PG_POOL_MAX_SIZE` | `10` | Upper bound on concurrent connections per service instance. |

Defaults are deliberately conservative — workhorse and housekeeper never need more than 1-2 simultaneous connections, gate/reception's natural concurrency on a dev laptop stays well under 10. A developer wanting to load-test gate can bump `PG_POOL_MAX_SIZE` in `docker-compose.yml` per service without touching code.

Every service logs the resolved `min / max` at startup (`INFO`-level "service startup" line, see `observability.md` *What every service logs at minimum*), so the actual values in effect are visible in the log stream.

---

## Soft — can decide while implementing, but cheaper now

### 11. Graceful shutdown for workhorse

SIGTERM behavior: drain the current in-flight job to completion, cancel and let pgmq redeliver after `vt`, or do nothing? `observability.md` mentions logging "current in-flight work" at shutdown but no policy.

**Answer:**

**Current iteration — finalize-as-error path.** On `SIGTERM`:

1. Workhorse installs a `SIGTERM` handler that sets an `asyncio.Event` (the "shutdown flag").
2. The handler also cancels the in-flight `asyncio.wait_for(job.compute(), timeout=...)` task if one is running.
3. The `compute()` task raises `asyncio.CancelledError`; workhorse's exception handler treats it specially: it writes the row with
   `UPDATE data SET status='error', result='{"error":"interrupted by worker shutdown"}', processing_stop=now() WHERE id=$1 AND status='processing'`
   (the same conditional-update shape used for the success and timeout paths, so the abandonment-recovery code in another replica still wins if it got there first), then `pgmq.delete`s the message and exits the loop.
4. Loop notices the shutdown flag, closes the asyncpg pool, returns from `main()`, process exits 0.

Cancel + one conditional UPDATE + one `pgmq.delete` + pool close fits comfortably inside a low grace-period budget. The workhorse service in `docker-compose.yml` **explicitly** declares both `stop_signal` and `stop_grace_period` (a modest bump over docker's 10 s default, giving some headroom under load):

```yaml
services:
  workhorse:
    # ...
    stop_signal: SIGTERM
    stop_grace_period: 20s
```

The other custom services (gate, reception, housekeeper) don't have meaningful in-flight work to interrupt; they leave the defaults implicit.

**Future iteration — `status='requeued'` lifecycle.** Add to `future.md`:

> **Workhorse-shutdown re-queueing.** When workhorse interrupts an in-flight job because of `SIGTERM` (current behavior writes `result.error = "interrupted by worker shutdown"` and `status='error'`), the row would more honestly be marked `status='requeued'`: the job did not finish, but the data is still valid and a future worker should re-attempt the computation. Implementation sketch — introduce a new `status` value `requeued`; on SIGTERM-cancel, set `status='requeued'`, reset `processing_start`/`processing_stop` to `NULL`, and `pgmq.send('new', to_jsonb(<id>))` to re-enqueue the original `data.id`. Housekeeper ignores `requeued` rows (same rule as `new` and `processing` — `processing_stop IS NULL`). Reception's table renders `requeued` like `processing` (no "delete", no "view result"). The deletion-on-replicas-disagreement edge cases (two workers seeing the row at once) need spelling out before this lands.

### 12. Migrator's connection retry against postgres

`depends_on: condition: service_healthy` covers most races; do we still wrap the Alembic call in a short retry loop, or trust the healthcheck?

**Answer:**

Migrator wraps the `alembic upgrade head` call in an explicit retry loop with **constant** (non-exponential) intervals — deliberately uniform so the developer can model whatever infrastructure circumstance is interesting without the back-off curve hiding behavior.

Two new env vars in `requirements.md` *Configuration* → *Migrator*:

| Variable | Default | Meaning |
|---|---|---|
| `MIGRATION_RETRY_INTERVAL` | `10` (seconds) | Sleep duration between retry attempts. Constant; no exponential back-off. |
| `MIGRATION_RETRIES_COUNT` | `5` | Maximum number of attempts. After the Nth failure the process exits non-zero. |

So default total budget is `MIGRATION_RETRIES_COUNT × MIGRATION_RETRY_INTERVAL = 50 s` — well over the few hundred ms postgres + the `01_pgmq.sql` init script need on a cold boot, well under any reasonable `docker compose up` watchdog.

Retry triggers: any `asyncpg`/Alembic driver error during connection or during `alembic upgrade head` execution, including the specific `UndefinedObject` ("pgmq extension does not exist") that surfaces if the healthcheck flips green before the init script finishes installing the extension.

Each retry logs at `WARNING` with the attempt number and the underlying error class+message. The final failure logs at `CRITICAL` and the process exits non-zero, letting compose's `restart: on-failure` (or operator intervention) take over.

### 13. Workhorse behavior when `SCHEMAS[row["type"]]` is missing

`jobs.md` covers re-validation failure (finalize as error). It does not cover "the type itself was removed between gate insert and workhorse read." Probably same path (`status='error'`, `result={"error": "unknown type <X>"}`), but worth pinning.

**Answer:**

Same path as a re-validation failure. Workhorse wraps the `SCHEMAS[row["type"]]` lookup in `try / except KeyError`; on miss, it finalizes the row as
`UPDATE data SET status='error', result='{"error":"unknown type: <X>"}', processing_stop=now() WHERE id=$1 AND status='processing'`,
acks via `pgmq.delete`, increments `workhorse_messages_processed_total{type=<X>, outcome="error"}` with the row's raw `type` string as the label value, and continues.

**Cardinality caveat.** This means `workhorse_messages_processed_total`'s `type` label is no longer strictly bounded to the values listed in `JOB_CLASSES` — an adversarial direct SQL insert with a garbage `type` could push unbounded label values into the metric. `observability.md` *Cardinality discipline* should be updated to reflect this: `type` is "expected-bounded under normal operation; one extra value per ad-hoc-injected garbage type", with a note that the project deliberately accepts this in exchange for the bogus value being human-visible in alert queries (`{type="some_typo"}` immediately points to the offending row class). If this ever becomes a real problem we can switch to a normalized `type="unknown"` sentinel.

### 14. Indexes on `data`

Spec defines columns only. `ORDER BY received_at DESC` on the unbounded `GET /api/data` and the housekeeper's `received_at` window query both benefit from an index; a `correlation_id` index helps when looking up "what happened to this submission?" from logs.

**Answer:**

Minimal indexing. The same Alembic revision that creates `data` also creates one secondary index:

| Index | Columns | Purpose |
|---|---|---|
| `idx_data_received_at_desc` | `(received_at DESC)` | Speeds reception's `ORDER BY received_at DESC` on `GET /api/data` (polled every `RECEPTION_REFRESH_INTERVAL_MS`) and housekeeper's "latest `MAX_DATA_COUNT` by `received_at`" sub-query. |

No `correlation_id` index, no `processing_stop` index. The `data` table is bounded by housekeeper (default `MAX_DATA_COUNT=10` rows always retained, older rows pruned after `MAX_DATA_AGE`) so full-table scans for ad-hoc forensics (`WHERE correlation_id = '<uuid>'`) and the once-every-300s housekeeper sweep are cheap enough not to warrant additional indexes. If the table size budget is later relaxed (or housekeeper is removed) these may need revisiting.

### 15. JSON log formatter's "built-in `LogRecord` attribute" skip list

`observability.md` says `extra={...}` keys become first-class JSON keys, but does not enumerate which built-in `LogRecord` attributes to *exclude* (`args`, `msg`, `levelname`, `levelno`, `pathname`, `filename`, `module`, `exc_info`, `exc_text`, `stack_info`, `lineno`, `funcName`, `created`, `msecs`, `relativeCreated`, `thread`, `threadName`, `processName`, `process`, `name`, `message`). Implementation detail, but settling it once avoids two services formatting the same record differently.

**Answer:**

Explicit allowlist of `LogRecord` built-ins to skip, hard-coded in `services/_shared/log.py` as a module-level frozenset:

```python
_LOGRECORD_BUILTINS = frozenset({
    "args", "asctime", "created", "exc_info", "exc_text", "filename",
    "funcName", "levelname", "levelno", "lineno", "message", "module",
    "msecs", "msg", "name", "pathname", "process", "processName",
    "relativeCreated", "stack_info", "thread", "threadName", "taskName",
})
```

Formatter logic: any attribute on `record.__dict__` that is **not** in `_LOGRECORD_BUILTINS`, **not** one of the six mandatory JSON keys (`ts`, `level`, `service`, `logger`, `msg`, `correlation_id`), and **not** an underscore-prefixed name is emitted as a JSON-root extra. The `correlation_id` value is supplied by the `CorrelationIdFilter` already specified in `observability.md`. The plain formatter applies the same allowlist to decide which `key=value` pairs append at the end of the line.

If a future Python version adds a new `LogRecord` attribute (e.g. `taskName` arrived in 3.12 and is already in the set above), it must be added to `_LOGRECORD_BUILTINS` before upgrading.

### 16. Upload retry policy detail

"Retry two times" — does that mean 3 total attempts? Immediate / fixed delay / exponential? What counts as a retryable error (5xx only, network errors only, also 4xx)?

**Answer:**

**Automatic upload — per-file retry cycle:**

- **Attempts per cycle:** 3 total (1 initial + 2 automatic retries).
- **Delay between attempts:** fixed 3000 ms (no exponential back-off).
- **Retryable conditions:** network errors (`fetch` rejects — DNS failure, connection refused, offline) and 5xx responses from reception.
- **Terminal conditions (no retry):** any 4xx response. The error body returned by gate (`{"error": "..."}`) is captured for display on hover.

**Visual states per file in the upload list:**

| State | Display |
|---|---|
| Pending (not yet attempted) | filename only |
| Uploading (attempt in progress) | filename + small spinner / "uploading…" indicator |
| Success | filename + green unicode check `\u2713` to the right |
| Failure after all 3 automatic attempts | filename + red unicode cross `\u2717` + bold unicode "clockwise open circle arrow" `\u21bb` as a clickable manual-retry control to the right |

**Manual retry button (`\u21bb`):**

- Clicking it kicks off **exactly one** upload attempt — no automatic re-tries on this one, no 3000 ms delay cycle. One click = one PUT request.
- While the manual attempt is in flight, the button is disabled (greyed out) to prevent double-clicks; the row's state visually returns to "uploading".
- After the manual attempt completes:
  - Success → green check, manual-retry button removed.
  - Failure (network error, 5xx, or terminal 4xx) → red cross, manual-retry button re-enabled.
- The user can click manual retry an **unbounded** number of times — each click is one independent single-shot attempt. The frontend imposes no upper limit and no rate-limiting; the only natural limit is the user's patience.

**Multi-file uploader behavior:**

- Files are uploaded sequentially (one at a time) in the order they appear in the form.
- A failed file (after its 3 automatic attempts) does **not** block the uploader — it is marked with the cross + retry button, and the uploader immediately moves on to the next file.
- The "summary state" of the upload session is reached when every file in the form has either a green check or a red cross (with retry button). The user can click any retry button at any time after that; the page doesn't auto-clear the list until the user submits a fresh form.

### 17. Vendored `plotly.min.js` setup task

`services/reception/static/plotly.min.js` needs to be physically present (vendored from Plotly.js v3.5.1) before reception can serve anything useful. Not a spec clarification, but confirm whether you will drop the file in manually or whether the first code change should fetch and commit it.

**Answer:**

Vendored as a checked-in source-tree artifact at `services/reception/static/plotly.min.js`. No fetch step in any Dockerfile, no helper script in `scripts/`.

The agent performs the one-time fetch as part of the initial implementation: download `plotly-3.5.1.min.js` from the official Plotly CDN release URL (e.g. `https://cdn.plot.ly/plotly-3.5.1.min.js`), save to `services/reception/static/plotly.min.js`, and commit the file along with the rest of reception. Subsequent Plotly version bumps are a manual file replacement, with the version number reflected in `requirements.md`.
