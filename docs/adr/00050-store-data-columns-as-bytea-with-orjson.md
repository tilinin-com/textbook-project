---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Store data columns as bytea with orjson

## Context and Problem Statement

MVP's [`docs/mvp/requirements/dependencies.md`](../mvp/requirements/dependencies.md) mandates "JSON handling uses the stdlib `json` module everywhere… No `orjson`" and `data.input`/`data.result` were `text`. Both columns migrated to `bytea` (`00020_data_input_bytea.py`, `00030_data_result_bytea.py`), and `orjson` was added to `gate` and `workhorse` and used in the hot path: `gate/handlers.py` (`import orjson as json`), `workhorse/server.py`, with `reception/handlers.py` decoding `row["result"].decode("utf-8")` for the HTTP response.

## Decision Drivers

* Hot-path JSON (de)serialization cost per submission
* Avoiding a redundant UTF-8 encode/decode round-trip between orjson's native `bytes` output and a `text` column
* No code currently queries into JSON fields at the SQL level (no `jsonb` operators used in `gate/db.py`, `workhorse/db.py`, `housekeeper/db.py`)

## Considered Options

* Keep `text` columns + stdlib `json` (MVP baseline — rejected, incurs `bytes`→`str`→`bytes` conversions stdlib `json` requires anyway)
* `bytea` columns + `orjson`, which dumps/loads `bytes` natively (chosen)
* Migrate to `jsonb` columns to get Postgres-native JSON operators (rejected — no code path benefits from in-database JSON querying today)

## Decision Outcome

Chosen option: "`bytea` columns + `orjson`", because it is the smallest change that removes the redundant text encoding step end-to-end (gate write → workhorse read/write → reception read), and does not require SQL-level JSON querying capability nobody uses.

### Consequences

* Good, because gate/workhorse avoid one extra `str` allocation per submission on the hot path
* Bad, because this is a direct, undocumented contradiction of `dependencies.md`'s "no orjson" mandate — the MVP doc itself is stale on this point
* Neutral, because `reception` and `housekeeper` don't parse JSON at all — reception decodes to UTF-8 text and passes it through to the HTTP response body; housekeeper only deletes rows

## Implementation Plan

* **Affected paths**: `services/migrator/versions/00020_data_input_bytea.py`, `services/migrator/versions/00030_data_result_bytea.py`, `services/gate/handlers.py`, `services/gate/requirements.in`, `services/workhorse/server.py`, `services/workhorse/requirements.in`, `services/reception/handlers.py`
* **Dependencies**: `orjson>=3.11,<4` in `gate` and `workhorse` only (not `reception`/`housekeeper`/`migrator`)
* **Patterns to follow**: `orjson` is imported `as json` in `gate/handlers.py` to minimize call-site diff against stdlib `json` semantics
* **Patterns to avoid**: Do not add `orjson` to `reception` or `housekeeper` — neither serializes/deserializes the JSON payload, only passes bytes/text through

### Verification

- [ ] `\d data` in psql shows `input` and `result` as `bytea`
- [ ] `grep -rn "^import orjson\|^import orjson as" services/*/` matches only `gate` and `workhorse`
- [ ] A submitted job's result round-trips correctly through reception's `/api/data/<id>/result` endpoint

## Pros and Cons of the Options

### Keep text + stdlib json

* Good, because matches MVP spec and avoids a new dependency
* Bad, because orjson/stdlib boundary forces redundant UTF-8 round-trips when columns are `text`

### bytea + orjson (chosen)

* Good, because end-to-end bytes path with no redundant encoding; minimal schema change
* Bad, because contradicts MVP `dependencies.md`; agents must check ADR not MVP for JSON library choice

### jsonb columns

* Good, because enables SQL-level JSON operators if needed later
* Bad, because no current code benefits; adds asyncpg codec complexity without payoff today

## More Information

* MVP baseline: [`docs/mvp/requirements/database_schema.md`](../mvp/requirements/database_schema.md) (`text` columns)
* Code references: `# ADR-0050` in migrator revisions, `gate/handlers.py`, `workhorse/server.py`, `reception/handlers.py`
