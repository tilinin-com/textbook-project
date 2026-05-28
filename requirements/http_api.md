# HTTP API

textbook-project exposes two HTTP surfaces:

* **reception** — the only service the browser ever talks to. Serves the SPA, the static assets, and a small JSON API over the `data` table; proxies submission to gate.
* **gate** — internal API behind reception. Accepts a YAML/JSON payload, validates it against the `_shared/schemas/` contract, and writes the row + pgmq message in a single transaction.

Both services use `aiohttp` (see [`requirements.md`](./requirements.md) *Mandatory concepts to follow*). Every endpoint propagates `X-Correlation-ID` (see [`observability.md`](./observability.md)) and is subject to the `CLIENT_MAX_BODY_SIZE` limit (see [`configuration.md`](./configuration.md)).

## Reception HTTP API

All endpoints return JSON unless noted.

| Method | Path | Behaviour |
|---|---|---|
| `GET` | `/` | Serves the single-page HTML. |
| `GET` | `/static/*` | Serves vendored static assets, including `plotly.min.js`. |
| `GET` | `/api/data` | Returns all rows from `data` ordered by `received_at DESC`, projecting `id, received_at, processing_start, processing_stop, name, type, status, correlation_id` (i.e. **without** `input` and `result`). Timestamp columns are serialized as ISO-8601 UTC strings with millisecond precision and a trailing `Z` (e.g. `"2026-05-27T13:08:00.123Z"`); `processing_start` and `processing_stop` are `null` while the corresponding column is `NULL`. Reception performs the `datetime` → ISO-8601 conversion before `json.dumps` (the SQL query stays plain `SELECT ... FROM data`); the browser then renders each timestamp via `new Date(<iso_string>).toLocaleString()` so the displayed time follows the user's locale and timezone. Unbounded — table size is kept small by housekeeper. |
| `GET` | `/api/data/{id}/result` | Returns the `result` JSON for a single row. 200 if `status` is `done` or `error`; **409** with `{"error": "not finalized"}` if `status` is `new` or `processing`; **404** if the row no longer exists. |
| `DELETE` | `/api/data/{id}` | Deletes the row from `data` unconditionally (any `status`). **204** on successful delete; **404** if the row no longer exists. Any still-queued pgmq message for the id becomes a no-op on the workhorse (see [`workflows.md`](./workflows.md) *Browser: requests table* for the "delete" UI behavior, and *Workhorse* for the no-op handling). |
| `PUT` | `/api/submit` | Forwards the request body (raw YAML bytes, `Content-Type: application/x-yaml`), propagating `X-Correlation-ID` from reception's `correlation_id_var` to gate's `PUT /submit` so gate logs under the same UUID. Returns gate's response verbatim. |

## Gate HTTP API

| Method | Path | Behaviour |
|---|---|---|
| `PUT` | `/submit` | Body is the raw YAML bytes received from reception verbatim. Validates YAML and performs the insert + enqueue in one transaction. **201** with `{"id": <new_id>}` on success; **400** with `{"error": "<description>"}` on any validation failure (malformed YAML, unknown `type`, missing or ill-typed required field, non-positive `max_processing_time`). This endpoint can accept both YAML (application/x-yaml) and JSON (application/json) documents and interprets format according to Content-Type header. It stores objects in database in JSON format, serialized into string.|

Every custom service also exposes `GET /metrics`, `GET /livez`, `GET /readyz`, and `GET /startupz` on the same aiohttp app — those are documented in [`observability.md`](./observability.md) *Metrics* and *Health probes*.
