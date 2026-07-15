---
name: textbook-project-requirements
description: Locates the complete MVP specification of textbook-project under docs/mvp/requirements/, plus post-MVP decisions in docs/adr/. Use whenever working on this project — answering questions about its services (postgres, migrator, gate, workhorse, housekeeper, reception), its database schema, the pgmq queue, the request lifecycle (per-actor: browser, reception, gate, workhorse, housekeeper, result popup), job architecture and the validation contract (project_library/schemas/, parse_into, ValidationError), job types (complex_exponent, fourier_transform), the result document format, the popup rendering rules, observability (correlation IDs, LOG_FORMAT, /metrics endpoints), environment variables, docker-compose layout and per-service replication, deployment conventions (restart, depends_on, healthchecks, Dockerfile), Python and JS dependencies, or any other requirement of textbook-project.
---

# textbook-project requirements

The frozen MVP specification lives under **`docs/mvp/requirements/`**. Post-MVP architectural decisions that override the baseline are in **`docs/adr/`** — check ADRs (and `.cursor/rules/`) before assuming an MVP doc still matches the running code.

Start at [`docs/mvp/requirements/requirements.md`](../../../docs/mvp/requirements/requirements.md).

## File map

| File | Purpose |
|---|---|
| `docs/mvp/requirements/requirements.md` | Front-matter / entry point. Project intent, *Mandatory concepts to follow* (binding tech contract — Python 3.13, `aiohttp`, `asyncpg`, Plotly, vendored `plotly.min.js`, no CDNs), *Service inventory* (the 6 services in mandatory deployment order), *Networking and host exposure* (host port → container port table), *Project layout* (file tree), and a top-level *Specification file map* listing every spec file and its topic. All companion specs are reachable from here. |
| `docs/mvp/requirements/database_schema.md` | Postgres schema. The `data` table (columns: `id`, `received_at`, `processing_start`, `processing_stop`, `input`, `name`, `type`, `status`, `result`, `correlation_id`), the secondary index `idx_data_received_at_desc`, and the pgmq queue `new` — all created by `migrator` in one Alembic revision. |
| `docs/mvp/requirements/workflows.md` | End-to-end request lifecycle, partitioned by actor into normative H2 sections. The opening *Lifecycle overview* sketches the full flow; then one H2 each for *Browser: submission UI* (form, sequential upload, 3-attempt retry cycle, manual-retry button, per-file visual states, summary state), *Browser: requests table* (columns, polling, view-result icon, delete-with-confirmation dialog), *Reception (server-side proxy)*, *Gate* (validate + single-transaction INSERT + pgmq.send), *Workhorse* (with H3 sub-sections *Main loop* / *Effective per-job timeout* / *Graceful shutdown*), *Housekeeper* (sweep predicate), and *Result popup rendering* (single-figure success, multi-figure success, error popup with correlation-ID header). |
| `docs/mvp/requirements/http_api.md` | HTTP endpoint inventory. Reception: `GET /`, `GET /static/*`, `GET /api/data` (projection + ISO-8601 timestamps), `GET /api/data/{id}/result`, `DELETE /api/data/{id}`, `PUT /api/submit`. Gate: `PUT /submit`. Includes a pointer to `observability.md` for the `/metrics`, `/livez`, `/readyz`, `/startupz` endpoints that every custom service exposes alongside its app routes. |
| `docs/mvp/requirements/jobs.md` | Job architecture (workhorse class interface, `JOB_CLASSES` registry), the **result document format** (the `{"figures": [...]}` JSON shape, the `result()` return shape, server-side production + browser-side rendering, the `{"error": "..."}` failure case), the validation contract (`project_library/schemas/` dataclasses with `__post_init__` validators, the `JobBase` cross-type fields, `parse_into` helper, `ValidationError`, gate consumes it synchronously, workhorse re-validates as defense in depth, missing-type path), and the per-job-type specifications for `complex_exponent` and `fourier_transform` (input YAML, validation rules, computation steps, result figures). |
| `docs/mvp/requirements/configuration.md` | Full environment-variable inventory. Shared vars (`PG_DSN`, `GATE_URL`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `LOG_LEVEL`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_MIN_SIZE`, `PG_POOL_MAX_SIZE`) and per-service vars (migrator retry — `MIGRATION_RETRY_INTERVAL`/`MIGRATION_RETRIES_COUNT`; workhorse — `WORKHORSE_POLL_INTERVAL`/`WORKHORSE_DEFAULT_PROCESSING_TIMEOUT`/`WORKHORSE_VT_MARGIN`; housekeeper — `MAX_DATA_AGE`/`MAX_DATA_COUNT`/`DATA_POLL_INTERVAL`; reception — `RECEPTION_REFRESH_INTERVAL_MS`). |
| `docs/mvp/requirements/dependencies.md` | Third-party Python package set per service, JavaScript libraries (only `plotly.js v3.5.1`, vendored), version-pinning strategy (`pip-tools` lockfiles), and packaging / import conventions (service entrypoint shape, `project_library` import path, intra-service module layout, ruff config). |
| `docs/mvp/requirements/deployment.md` | Per-service replication policy (workhorse: many, gate/reception: many, housekeeper: exactly one, migrator: one-shot), the two-file compose layout (`docker-compose.yml` + `docker-compose.scale.yml`) that lets `workhorse` be scaled beyond a single host-published replica, plus *Compose service settings* (restart, depends_on, healthchecks) and *Dockerfile conventions* (build context, base image, root user). |
| `docs/mvp/requirements/observability.md` | Logging, metrics, correlation-ID, and health-probe specification. Covers the `X-Correlation-ID` HTTP header and `data.correlation_id` DB column, the `LOG_FORMAT` env var (`json` vs `plain`) with the exact line shape of each and the shared `LogRecord`-builtins skip list, the `/metrics` endpoint and the minimum per-service metric set (with cardinality discipline including the workhorse `type` caveat), and the `/livez` / `/readyz` / `/startupz` health probes on the same aiohttp app. |
| `docs/mvp/requirements/future.md` | Items deliberately out of scope for the current iteration and tracked separately: direct external access to gate, complex-valued signals for `fourier_transform`, real liveness/readiness/startup checks, workhorse-shutdown re-queueing, Prometheus + Grafana containers in compose. |
| `docs/mvp/requirements/exercises.md` | DevOps learning agenda (**not part of the spec contract**). A list of practice items the developer wants to work through while iterating on the project. Reference it for "what should I try next?", not for "what does the spec say?" |

## How to use this skill

1. **Always start at `docs/mvp/requirements/requirements.md`.** It is the MVP entry point. The *Specification file map* table at the top points to every companion document.
2. **Check `docs/adr/` for post-MVP reality.** The MVP spec is frozen; ADRs document how active code diverges (bytea columns, orjson, pgmq SQL vendoring, etc.).
3. **Follow the file map straight to the topic-owning file.** Each topic has exactly one owner; do not assume `requirements.md` itself contains the answer.
4. **Treat all ten MVP spec files as the historical contract.** When active code disagrees, ADRs explain why. `exercises.md` is the only file in `docs/mvp/requirements/` that is **not** part of the contract.
5. **New mandates go in ADRs, not MVP edits.** Do not edit `docs/mvp/requirements/` to reflect post-MVP changes.

## What is NOT in the spec

The spec does not commit to:

* a specific Python package version for `aiohttp`, `asyncpg`, `numpy`, `plotly`, `alembic`, or `prometheus_client` (only `python:3.13-slim-trixie` and `plotly.js v3.5.1` are pinned). Concrete versions, once decided, will land in `dependencies.md`;
* any UI styling beyond the few specific sizes named in `workflows.md` *Browser: submission UI* / *Browser: requests table* (50×200 px submit button, 48×48 px row-action icons).

These remain implementation choices for the developer.
