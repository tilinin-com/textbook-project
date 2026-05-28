# Workflows

This document specifies the end-to-end behavior of every actor that participates in processing a submission: the browser UI, reception's server-side proxy, gate, workhorse, housekeeper, and the result-popup renderer. Each H2 section is one actor (or one orthogonal piece of behavior); the per-actor specs are normative, the lifecycle overview is a high-level map.

## Lifecycle overview

```
Browser ──► Reception (PUT /api/submit) ──► Gate (PUT /submit) ──► Postgres (INSERT data + pgmq.send 'new', one transaction)
                                                                            │
                                                                            ▼
                                                                        Workhorse (pgmq.read, compute, UPDATE data, pgmq.delete)
                                                                            │
                                                          (asynchronous, decoupled from the HTTP path)
                                                                            │
                                                                            ▼
Browser ──► Reception (GET /api/data poll) ──► Postgres
Browser ──► Reception (GET /api/data/{id}/result on "view result") ──► Postgres
Browser ──► Reception (DELETE /api/data/{id} on "delete") ──► Postgres

Housekeeper sweeps `data` periodically, independent of every other actor.
```

The general workflow above is identical for every job type. What differs across types is the YAML schema and the computation performed by workhorse — see [`jobs.md`](./jobs.md).

## Browser: submission UI

User opens reception in a browser. The page contains a files submission form with a `50×200` px submit button to the right of the file-input area. This is where the user may choose one or more files for uploading into the application. The content of each file represents one "data-processing" request. We may queue multiple files (thus queueing multiple data-processing requests) at once.

User picks local YAML files and submits them. Files are uploaded **sequentially** (one at a time) in the order they appear in the form. For each file, the browser sends the raw bytes as the request body via `fetch('/api/submit', { method: 'PUT', body: file, headers: { 'Content-Type': 'application/x-yaml' } })`.

Per-file behavior:

* **Automatic retry cycle:** 3 total attempts (1 initial + 2 automatic retries), with a fixed `3000 ms` delay between attempts — **no** exponential back-off. Retryable conditions are network errors (`fetch` rejects — DNS failure, connection refused, offline) and `5xx` responses from reception. Any `4xx` response is **terminal** (no retry); the error body returned by gate (`{"error": "..."}`) is captured for display on hover.
* **Visual state per file** in the upload list:

  | State | Display |
  |---|---|
  | Pending (not yet attempted) | filename only |
  | Uploading (attempt in progress) | filename + small spinner / "uploading…" indicator |
  | Success | filename + green unicode check `\u2713` to the right |
  | Failure after all 3 automatic attempts | filename + red unicode cross `\u2717` + bold unicode clockwise-open-circle-arrow `\u21bb` as a clickable manual-retry control |

* **Manual retry button (`\u21bb`):** clicking it kicks off **exactly one** upload attempt — no automatic retries, no 3000 ms delay cycle (one click = one PUT). While the manual attempt is in flight, the button is disabled (greyed out) to prevent double-clicks and the row's state visually returns to "uploading". On success → green check, button removed; on failure (network error, 5xx, or terminal 4xx) → red cross, button re-enabled. The user can click manual retry an **unbounded** number of times — each click is one independent single-shot attempt; the frontend imposes no upper limit and no rate-limiting.
* **Non-blocking failure:** a failed file (after its 3 automatic attempts) does **not** block the uploader — it is marked with the cross + retry button, and the uploader immediately moves on to the next file.
* **Summary state:** the upload session reaches a "summary state" when every file in the form has either a green check or a red cross (with retry button). The page does **not** auto-clear the list until the user submits a fresh form. There is no limit on how many files can be uploaded at once.

## Browser: requests table

Below the input elements, the page renders a table listing previous data-processing requests with the columns:

* submission date (formatted in the browser via JavaScript's `Date.toLocaleString()`, i.e. the user's locale and timezone);
* name of the data transaction;
* type of the data transaction;
* processed duration (`processing_stop - processing_start`, rendered as `X.XX s`. Even if processing took two hours we should give `7200.XX s`); empty until both timestamps are set;
* processing status (`new`, `processing`, `done`, or `error`);
* user actions column (without heading text), which contains:
  * **"view result"** — clickable unicode symbol `\u2197` of size `48×48` px on every row. Appears when status is `done` or `error`.
  * **"delete"** — clickable unicode symbol `\u1f5d1` of size `48×48` px on every row. Clicking it opens a small yes/no confirmation dialog with "Yes" pre-focused so that pressing Enter confirms (and Escape, the backdrop, or "No" cancels); on confirmation the browser issues `DELETE /api/data/{id}` and refreshes the table. This is NOT shown when `status='processing'`; for `new`, `done`, `error` statuses the control element IS displayed. In other words — a row cannot be deleted while workhorse does data processing; all other states allow deletion.

Reception's frontend periodically (`RECEPTION_REFRESH_INTERVAL_MS`) fetches `GET /api/data` and re-renders the table.

## Reception (server-side proxy)

Reception forwards the request body unchanged to gate via `PUT /submit`, preserving the `Content-Type` header. Reception is the only entry point exposed to the browser.

## Gate

On receiving the request, gate:

* validates the YAML (known `type`; all required fields present and well-typed; `max_processing_time`, if present, is a positive number with no upper bound — see [`jobs.md`](./jobs.md) *Validation contract*);
* in a **single database transaction**:
  * `INSERT INTO data (received_at, processing_start, processing_stop, input, name, type, status, result) VALUES (now(), NULL, NULL, <minified_json>, <name>, <type>, 'new', NULL) RETURNING id`,
  * `pgmq.send('new', to_jsonb(<returned_id>))`.
* The row and the queue message either both appear or neither does.

## Workhorse

### Main loop

Workhorse runs an infinite asyncio loop. Each iteration:

* calls `pgmq.read('new', WORKHORSE_DEFAULT_PROCESSING_TIMEOUT + WORKHORSE_VT_MARGIN, 1)`;
* if no message is returned, sleeps `WORKHORSE_POLL_INTERVAL` seconds and continues;
* if a message is returned:
  * loads the corresponding `data` row;
  * if the row no longer exists (housekeeper removed it, or it was never inserted): `pgmq.delete`s the message and continues;
  * if `status` is already `done` or `error`: a previous attempt completed before pgmq redelivered the message; `pgmq.delete`s and continues (the existing "done" or "error" state is **never overwritten**);
  * if `status` is `processing`: a previous attempt's visibility timeout expired without it acknowledging — this is an abandonment. Executes
    `UPDATE data SET status='error', result='{"error":"abandoned after timeout"}', processing_stop=now() WHERE id=$1 AND status='processing'`,
    then `pgmq.delete`s and continues;
  * if `status` is `new`: this is a fresh attempt. Executes
    `UPDATE data SET status='processing', processing_start=now() WHERE id=$1 AND status='new'`,
    parses `input` and determines the **effective per-job timeout** (see *Effective per-job timeout* below); if it differs from `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`, calls `pgmq.set_vt('new', <msg_id>, <effective_timeout> + WORKHORSE_VT_MARGIN)` to align the message's visibility timeout with the actual budget; then runs the computation appropriate to `type` wrapped in `asyncio.wait_for(..., timeout=<effective_timeout>)`:
    * on `asyncio.TimeoutError`: prepares `result = {"error":"computation exceeded max_processing_time of <N>s"}` with `status='error'`;
    * on `asyncio.CancelledError` (the SIGTERM handler cancelled the in-flight task — see *Graceful shutdown* below): prepares `result = {"error":"interrupted by worker shutdown"}` with `status='error'`;
    * on any other exception: prepares `result = {"error": f"{type(e).__name__}: {e}"}` with `status='error'`. The full traceback is still emitted in the workhorse log via `logger.exception(...)` at `ERROR` level (see [`observability.md`](./observability.md) *What every service logs at minimum*), so the forensic trail is not degraded;
    * on normal completion: prepares `result = <figures-document JSON>` with `status='done'` (see [`jobs.md`](./jobs.md) *Result document format*);
  * performs the final write as a **conditional** UPDATE:
    `UPDATE data SET status=$1, result=$2, processing_stop=now() WHERE id=$3 AND status='processing'`.
    If 0 rows are affected, another workhorse has already marked the row `error` via the abandonment path; the late workhorse **honors that existing state without modification** and proceeds to ack;
  * acknowledges the message via `pgmq.delete('new', <msg_id>)`. `pgmq.delete` of a missing message is a no-op and is not treated as an error;
  * immediately loops back to `pgmq.read` without sleeping (so a backlog drains as fast as possible).

### Effective per-job timeout

Each submitted YAML may include an optional top-level field `max_processing_time` (positive number, seconds). If present, workhorse uses it. If absent, workhorse uses `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`. There is no separate visibility-timeout configuration: the pgmq `vt` for each in-flight message is always `<effective_timeout> + WORKHORSE_VT_MARGIN`. The margin exists so that after `asyncio.wait_for` raises `TimeoutError`, the workhorse still has `WORKHORSE_VT_MARGIN` seconds to write the timeout error to the DB and `pgmq.delete` the message before pgmq would otherwise redeliver it as abandoned.

### Graceful shutdown

On `SIGTERM`, workhorse installs a handler that sets an `asyncio.Event` (the "shutdown flag") and cancels any in-flight `asyncio.wait_for(job.compute(), ...)` task. The cancelled task raises `asyncio.CancelledError`, which workhorse's exception handler maps (see the `asyncio.CancelledError` bullet under *Main loop*) to a final conditional `UPDATE data SET status='error', result='{"error":"interrupted by worker shutdown"}', processing_stop=now() WHERE id=$1 AND status='processing'` — the same conditional-update shape used for the success and timeout paths, so abandonment-recovery in another replica still wins if it got there first. The message is then `pgmq.delete`d, the loop notices the shutdown flag, the asyncpg pool is closed, and the process exits 0. The `workhorse` service in `docker-compose.yml` **explicitly** declares both `stop_signal: SIGTERM` and `stop_grace_period: 20s` (a modest bump over Docker's 10 s default, giving headroom under load); the other custom services (gate, reception, housekeeper) have no meaningful in-flight work to interrupt and leave the defaults implicit. The graceful-shutdown path is a current-iteration compromise — a future iteration replaces `status='error'` with `status='requeued'` so the row is re-enqueued for another worker; see [`future.md`](./future.md).

## Housekeeper

Housekeeper runs an infinite asyncio loop. Every `DATA_POLL_INTERVAL` seconds it deletes from `data` every row that **both**:

* has `processing_stop` older than `MAX_DATA_AGE` seconds, **and**
* is not among the `MAX_DATA_COUNT` rows with the latest `received_at`.

Rows with `processing_stop IS NULL` (status `new` or `processing`) are never deleted by housekeeper — SQL's NULL semantics naturally exclude them from the predicate. They become eligible only after workhorse finalizes them (success, failure, or abandonment).

## Result popup rendering

Clicking "view result" in the requests table:

* opens a **modal popup** (centered `DIV` over a semi-transparent backdrop) and issues `GET /api/data/{id}/result`. Only one popup is open at a time; opening another closes the previous. The popup is closed by any of: pressing `Esc`, clicking the backdrop outside the popup, or clicking the explicit `×` close button in the popup corner;
* the popup container is sized in CSS using viewport units (e.g. `width: 90vw; height: 85vh`) so it adapts to screen size.

### Success popups (`status == 'done'`)

* if `result.figures.length === 1`: render the single figure occupying the full popup interior, calling `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })`. The figure's `name` field is **not displayed** in this case (it is still present in the stored JSON).
* if `result.figures.length > 1`: render the figures **horizontally** in array order (index 0 leftmost), each in an equal-width column inside the popup. Above each figure's plot `<div>`, reception inserts a separate HTML header element (e.g. `<h3>`) carrying the figure's `name`. This header is **not** the Plotly figure's own `layout.title` — workhorse may set that independently if it wants per-figure annotations. One `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })` call per figure.
* the `responsive: true` flag makes each chart resize live as the popup/window resizes.

### Error popups (`status == 'error'`)

The popup shows two stacked elements with the same vertical layout used for multi-figure success popups:

1. an HTML `<h3>` carrying `Correlation ID: <uuid>` (same style as the figure-name headers used above plots in the multi-figure case), sourced from the **cached row data** (no extra fetch — `correlation_id` is already present in the table's `/api/data` payload), so the user can copy the UUID and quote it when filing a support report;
2. below it, `result.error` rendered as plain text.

Success popups are unchanged: no correlation-id header, single-figure and multi-figure rendering stays exactly as specified above. The `correlation_id` is only made visible to the user when something went wrong and a support report is plausible.
