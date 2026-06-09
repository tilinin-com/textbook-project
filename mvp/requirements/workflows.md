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

### Form lifecycle

The submission UI lives **entirely inside the submission-form area** — there is no separate upload region and no toast stack. Its states:

* **Initial state** — no files chosen. The form shows a **"choose files"** affordance, with the `50×200` px **Submit** button on the right.
* **Choosing files** — clicking "choose files" opens the native file dialog (one or many files, no count limit). On confirm, the selected files appear as a list inside the form. Each row shows the file name with a **trashbin** (`\U0001f5d1`) control on the right to remove that candidate before submitting. The **"choose files"** affordance stays at the bottom of the list so the user can add more files.
* **After Submit** — all trashbin controls and the "choose files" affordance disappear, and the files upload **one at a time** in list order (see *Per-file behavior*). Each row's status icon renders **immediately to the right of the file name**.
* **After the batch finishes** (every file ended in success or failure) — the **Submit** button becomes an **Upload more files** button. The user may click the manual-retry control (`\u21bb`) on any failed row and/or click **Upload more files**.
* **Upload more files** — resets the form to the initial state (empty list, "choose files" affordance back, button reverts to **Submit**) and immediately opens the file dialog — equivalent to a fresh page load followed by choosing files. The page does **not** auto-clear the previous list until this reset happens.

### Per-file behavior

Files are uploaded **sequentially** (one at a time) in the order they appear in the form. For each file, the browser sends the raw bytes as the request body via `fetch('/api/submit', { method: 'PUT', body: file, headers: { 'Content-Type': 'application/x-yaml' } })`.

* **Automatic retry cycle:** 3 total attempts (1 initial + 2 automatic retries), with a fixed `3000 ms` delay between attempts — **no** exponential back-off. Retryable conditions are network errors (`fetch` rejects — DNS failure, connection refused, offline) and `5xx` responses from reception. Any `4xx` response is **terminal** (no retry); the error body returned by gate (`{"error": "..."}`) is captured for display on hover. The captured reason is surfaced via the standard `title="..."` attribute on the red failure cross — a plain browser tooltip, no custom JS tooltip (MVP). Exposing the failed submission's `correlation_id` to the user is deferred (see [`future.md`](./future.md)).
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

Reception's frontend periodically (`RECEPTION_REFRESH_INTERVAL_MS`) fetches `GET /api/data` and **fully re-renders** the `<tbody>` from scratch on each poll (the table is bounded to ~`MAX_DATA_COUNT` rows by housekeeper, so a full re-render is cheap). For MVP, polling continues unconditionally — it does **not** pause when the tab is hidden, nor while the result popup or the delete-confirmation dialog is open. Pausing polling while hidden/covered, and diffing rows instead of full re-render, are deferred (see [`future.md`](./future.md)).

## Browser: theming

Styling is hand-written `styles.css` (no CSS framework — see [`dependencies.md`](./dependencies.md)). The colour system is the **Tango** palette, exposed through CSS custom properties with both a light and a dark theme. The base font is `system-ui, sans-serif`.

**Theme selector (required):** a drop-down in the **top-right corner** of the page with three modes — `system` (auto, follow `prefers-color-scheme`), `light` (forced), `dark` (forced). The default when no cookie is present is `system`. The choice is persisted in a **session cookie** (`theme=system|light|dark`): it survives page reloads but is lost when cookies are cleared. JS resolves `system` via `matchMedia('(prefers-color-scheme: dark)')` and applies `data-theme="light"|"dark"` on `<html>`; the CSS tokens live under `[data-theme="light"]` / `[data-theme="dark"]`.

**Light theme tokens:** page `#eeeeec`, surface `#ffffff`, text `#2e3436`, muted `#888a85`, border `#babdb6`, table header `#d3d7cf`, row hover `#eeeeec`, accent (links/focus) `#3465a4`, success `#4e9a06`, error `#cc0000`, processing `#f57900`, dialog backdrop `rgba(46, 52, 54, 0.4)`.

**Dark theme tokens:** page `#2e3436`, surface `#555753`, text `#eeeeec`, muted `#babdb6`, border `#888a85`, table header `#63665f`, row hover `rgba(136, 138, 133, 0.3)`, accent `#729fcf`, success `#8ae234`, error `#ef2929`, processing `#fcaf3e`, dialog backdrop `rgba(0, 0, 0, 0.55)`.

Making Plotly figures themselves track the active theme (matching `paper_bgcolor` / `plot_bgcolor` and trace colours) is deferred (see [`future.md`](./future.md)).

## Reception (server-side proxy)

Reception forwards the request body unchanged to gate via `PUT /submit`, preserving the `Content-Type` header. Reception is the only entry point exposed to the browser.

* **Client.** A single shared `aiohttp.ClientSession`, stored on `app["gate_client"]`, is created at startup and closed at shutdown — not re-created per request.
* **Body handling.** Reception **buffers** the request body before forwarding (simpler; `CLIENT_MAX_BODY_SIZE` is 16 MiB), rather than streaming it.
* **Timeout.** The gate call uses `ClientTimeout(total=20)` so reception never hangs indefinitely on a wedged gate.
* **Gate unreachable.** On a network error from `ClientSession.put` (gate down, connection refused, timeout), reception returns `502 {"error": "gate unreachable"}` **immediately** — no server-side retries (the browser already runs its own 3-attempt cycle).
* On any non-error response from gate, reception returns gate's response **verbatim** (status + body).

## Gate

On receiving the request, gate:

* **dispatches on `Content-Type`** (strict — no fallback parsing): `application/x-yaml` → parse as YAML; `application/json` → parse as JSON. For a missing, empty, or any other `Content-Type`, gate responds `400 {"error": "unsupported content-type"}`;
* parses YAML with `yaml.safe_load` (no aliases, Python tags, or arbitrary object construction). If the parsed document's root is **not a mapping** (e.g. a bare list or scalar at the root), gate responds `400 {"error": "yaml root must be a mapping"}`;
* validates the parsed document (known `type`; all required fields present and well-typed; `max_processing_time`, if present, is a positive number with no upper bound — see [`jobs.md`](./jobs.md) *Validation contract*);
* serializes the validated payload to **minified JSON** for storage via `json.dumps(payload, separators=(",", ":"), ensure_ascii=False)` (`ensure_ascii=False` keeps Cyrillic / emoji `name` fields legible in the DB and in result JSON);
* in a **single database transaction**:
  * `INSERT INTO data (received_at, processing_start, processing_stop, input, name, type, status, result, correlation_id) VALUES (now(), NULL, NULL, <minified_json>, <name>, <type>, 'new', NULL, <correlation_id>) RETURNING id` — gate always supplies `correlation_id` (sourced from `correlation_id_var`), since the column is `not null` with no DB default (see [`database_schema.md`](./database_schema.md));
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

* opens a **hand-rolled modal** — an overlay `<div>` (semi-transparent backdrop) plus a centered popup-panel `<div>`, **not** the native `<dialog>` element — and issues `GET /api/data/{id}/result`. Only one popup is open at a time; opening another closes the previous. The popup is closed by any of: pressing `Esc`, clicking the backdrop outside the panel, or clicking the explicit `×` close button in the panel's top-right corner — the same interaction model as a typical image-gallery modal;
* the popup panel is sized responsively in CSS so that at all times it covers **at least 80%** of both the viewport width and height (`min-width: 80vw; min-height: 80vh` or equivalent), adapting as the viewport resizes.

### Success popups (`status == 'done'`)

* if `result.figures.length === 1`: render the single figure occupying the full popup interior, calling `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })`. The figure's `name` field is **not displayed** in this case (it is still present in the stored JSON).
* if `result.figures.length > 1`: render the figures **horizontally** in array order (index 0 leftmost), each in an equal-width column inside the popup. Use a CSS grid with `grid-template-columns: 1fr 1fr` (one column per figure) and `min-height: 0` per cell so the plots fill the available height. Above each figure's plot `<div>`, reception inserts a separate HTML header element (e.g. `<h3>`) carrying the figure's `name`. This header is **not** the Plotly figure's own `layout.title` — workhorse may set that independently if it wants per-figure annotations. One `Plotly.newPlot(div, figure.data, figure.layout, { responsive: true })` call per figure.
* the `responsive: true` flag makes each chart resize live as the popup/window resizes.

### Error popups (`status == 'error'`)

The popup shows two stacked elements with the same vertical layout used for multi-figure success popups:

1. an HTML `<h3>` carrying `Correlation ID: <uuid>` (same style as the figure-name headers used above plots in the multi-figure case), sourced from the **cached row data** (no extra fetch — `correlation_id` is already present in the table's `/api/data` payload), so the user can copy the UUID and quote it when filing a support report;
2. below it, `result.error` rendered as plain text.

Success popups are unchanged: no correlation-id header, single-figure and multi-figure rendering stays exactly as specified above. The `correlation_id` is only made visible to the user when something went wrong and a support report is plausible.
