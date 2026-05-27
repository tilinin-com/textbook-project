# Database schema

A single relational table plus one pgmq queue, both created by `migrator` in a single Alembic revision (idempotent).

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
| `result` | `text` | nullable; opaque JSON text (`{"figures": [...]}` when `status='done'`, `{"error": "..."}` when `status='error'`). See [`requirements.md`](./requirements.md) *Result document format*. |
| `correlation_id` | `uuid not null` | Cross-service tracing handle. Minted at the originating service (reception, or gate when it is called externally) and carried into gate via the `X-Correlation-ID` HTTP header. Persisted here so workhorse and housekeeper can pick it up from the row and include it in their logs. Exposed to the browser via `GET /api/data` (added to the projection) so reception's error popup can display it for support reports; the browser still uses `id` as the human-facing row identifier in the table. See [`observability.md`](./observability.md) for the full propagation flow. |

## Indexes

Beyond the implicit primary-key index on `id`, the same Alembic revision that creates `data` also creates one secondary index:

| Index | Columns | Purpose |
|---|---|---|
| `idx_data_received_at_desc` | `(received_at DESC)` | Speeds reception's `ORDER BY received_at DESC` on `GET /api/data` (polled every `RECEPTION_REFRESH_INTERVAL_MS`) and housekeeper's "latest `MAX_DATA_COUNT` by `received_at`" sub-query. |

No `correlation_id` index, no `processing_stop` index. The `data` table is bounded by housekeeper (default `MAX_DATA_COUNT=10` rows always retained, older rows pruned after `MAX_DATA_AGE`), so full-table scans for ad-hoc forensics (`WHERE correlation_id = '<uuid>'`) and the once-every-`DATA_POLL_INTERVAL`-seconds housekeeper sweep are cheap enough not to warrant additional indexes. If the table-size budget is ever relaxed (or housekeeper is removed) these may need revisiting.

## pgmq queue

A single queue named `new`, created via `pgmq.create('new')`. Each message payload is the `id` of the corresponding `data` row, encoded as a JSON number. Gate writes to this queue in the same transaction that inserts the `data` row (see [`workflows.md`](./workflows.md) *General workflow*); workhorse consumes from it (one message per `pgmq.read`, hard-coded batch size `1`).
