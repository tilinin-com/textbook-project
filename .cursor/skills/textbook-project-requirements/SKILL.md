---
name: textbook-project-requirements
description: Locates the complete specification of textbook-project, which is split across multiple markdown files in the requirements/ folder at the repository root. Use whenever working on this project — answering questions about its services (postgres, migrator, gate, workhorse, housekeeper, reception), its database schema, the pgmq queue, the request lifecycle, job architecture and the validation contract (_shared/schemas/, parse_into, ValidationError), job types (complex_exponent, fourier_transform), the result document format, the popup rendering rules, observability (correlation IDs, LOG_FORMAT, /metrics endpoints), environment variables, docker-compose layout, scaling, or any other requirement of textbook-project.
---

# textbook-project requirements

All authoritative specifications for textbook-project live under the **`requirements/`** folder at the repository root. There is no `REQUIREMENTS.md` in the repo root and no other location holds spec content.

## File map

| File | Purpose |
|---|---|
| `requirements/requirements.md` | Main spec. Entry point. Defines the service list and deployment order, networking and host ports, project layout, and the result document format. Database schema is in `database_schema.md`; the request lifecycle is in `workflows.md`; HTTP endpoint inventories are in `http_api.md`; job-related content is in `jobs.md`; env-var configuration is in `configuration.md`; scaling/replication is in `scaling.md`. |
| `requirements/database_schema.md` | Postgres schema. The `data` table (columns: `id`, `received_at`, `processing_start`, `processing_stop`, `input`, `name`, `type`, `status`, `result`, `correlation_id`), the secondary index `idx_data_received_at_desc`, and the pgmq queue `new` — all created by `migrator` in one Alembic revision. |
| `requirements/workflows.md` | End-to-end request lifecycle: browser submission (with sequential per-file upload + 3-attempt retry cycle + manual-retry button), reception proxy, gate validation + transactional insert/enqueue, workhorse processing loop (status transitions, effective per-job timeout, graceful shutdown), housekeeper sweep, and the result-popup rendering rules. |
| `requirements/http_api.md` | HTTP endpoint inventory. Reception: `GET /`, `GET /static/*`, `GET /api/data` (projection + ISO-8601 timestamps), `GET /api/data/{id}/result`, `DELETE /api/data/{id}`, `PUT /api/submit`. Gate: `PUT /submit`. Includes a pointer to `observability.md` for the `/metrics`, `/livez`, `/readyz`, `/startupz` endpoints that every custom service exposes alongside its app routes. |
| `requirements/jobs.md` | Job architecture (workhorse class interface, `JOB_CLASSES` registry, `result()` return shape), the validation contract (`_shared/schemas/` dataclasses with `__post_init__` validators, the `JobBase` cross-type fields, `parse_into` helper, `ValidationError`, gate consumes it synchronously, workhorse re-validates as defense in depth, missing-type path), and the per-job-type specifications for `complex_exponent` and `fourier_transform` (input YAML, validation rules, computation steps, result figures). |
| `requirements/configuration.md` | Full environment-variable inventory. Shared vars (`PG_DSN`, `GATE_URL`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `LOG_LEVEL`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_MIN_SIZE`, `PG_POOL_MAX_SIZE`) and per-service vars (migrator retry — `MIGRATION_RETRY_INTERVAL`/`MIGRATION_RETRIES_COUNT`; workhorse — `WORKHORSE_POLL_INTERVAL`/`WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`/`WORKHORSE_VT_MARGIN`; housekeeper — `MAX_DATA_AGE`/`MAX_DATA_COUNT`/`DATA_POLL_INTERVAL`; reception — `RECEPTION_REFRESH_INTERVAL_MS`). |
| `requirements/scaling.md` | Per-service replication policy (workhorse: many, gate/reception: many, housekeeper: exactly one, migrator: one-shot) and the two-file compose layout (`docker-compose.yml` + `docker-compose.scale.yml`) that lets `workhorse` be scaled beyond a single host-published replica. |
| `requirements/future.md` | Items deliberately out of scope for the current iteration and tracked separately: direct external access to gate, complex-valued signals for `fourier_transform`, real liveness/readiness/startup checks, workhorse-shutdown re-queueing, Prometheus + Grafana containers in compose. |
| `requirements/observability.md` | Logging, metrics, correlation-ID, and health-probe specification. Covers the `X-Correlation-ID` HTTP header and `data.correlation_id` DB column, the `LOG_FORMAT` env var (`json` vs `plain`) with the exact line shape of each and the shared `LogRecord`-builtins skip list, the `/metrics` endpoint and the minimum per-service metric set (with cardinality discipline including the workhorse `type` caveat), and the `/livez` / `/readyz` / `/startupz` health probes on the same aiohttp app. |
| `requirements/exercises.md` | DevOps learning agenda (not part of the spec contract). A list of practice items the developer wants to work through while iterating on the project. Reference it for "what should I try next?", not for "what does the spec say?" |

## How to use this skill

1. **Always start at `requirements/requirements.md`.** It is the entry point and contains a *Cross-references* section pointing to the companion documents.
2. **Follow links one level deep.** If `requirements.md` says "see `workflows.md` for X", "see `http_api.md` for Y", or any other side-doc pointer, read that document. Do not assume the answer is in `requirements.md` alone.
3. **Treat all nine files as the spec.** A statement in `database_schema.md` (e.g. a column note), in `workflows.md` (e.g. a status-transition rule), in `http_api.md` (e.g. an endpoint's response shape), in `jobs.md` (e.g. the `parse_into` helper), in `configuration.md` (e.g. an env-var default), in `scaling.md` (e.g. the `docker-compose.scale.yml` overlay), or in `observability.md` (e.g. about `LOG_FORMAT=plain`) is not optional reading just because it lives in a side file — it is part of the contract.
4. **When proposing changes to the spec, decide which file owns the topic** before editing. Postgres tables, indexes, and the pgmq queue belong in `database_schema.md`. Request-lifecycle steps (who does what, in what order, with what status transitions) belong in `workflows.md`. HTTP endpoint behaviors and response shapes belong in `http_api.md`. Job-class interface, validation, and per-type input/output specs belong in `jobs.md`. Any new env var goes in `configuration.md`. Replication policy and compose-level scaling mechanics belong in `scaling.md`. Logging, metrics, and health-probe decisions belong in `observability.md`. Out-of-scope deferrals belong in `future.md`. Everything else belongs in `requirements.md`. Cross-link rather than duplicate.

## What is NOT in the spec

The spec does not commit to:

* a specific Python package version for `aiohttp`, `asyncpg`, `numpy`, `plotly`, `alembic`, or `prometheus_client` (only `python:3.13-slim-trixie` and `plotly.js v3.5.1` are pinned);
* any UI styling beyond the few specific sizes named in `requirements.md` *General workflow* (50×200 px submit button, 48×48 px row-action icons).

These remain implementation choices for the developer.
