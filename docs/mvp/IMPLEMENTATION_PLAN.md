---
name: textbook project implementation
overview: "Incremental, test-as-you-go build of textbook-project: shared library and schemas first, then the data layer (postgres + migrator), then each service brought up in an independently testable order, finishing with the reception frontend and full docker-compose integration."
todos:
  - id: p0
    content: "Phase 0: scaffold services/ tree, root pyproject.toml (ruff), .dockerignore/.gitignore, pip-tools lockfile workflow"
    status: completed
  - id: p1
    content: "Phase 1: build project_library (env, log+TRACE, correlation, db, metrics/probes) and schemas/ (JobBase + both job schemas + parse_into/SCHEMAS)"
    status: completed
  - id: p2
    content: "Phase 2: postgres+pgmq Dockerfile and minimal compose; verify extension + healthcheck"
    status: completed
  - id: p3
    content: "Phase 3: migrator wrapper + alembic env + 00010_initial revision (data table, index, pgmq.create); verify idempotent run"
    status: completed
  - id: p4
    content: "Phase 4: gate (content-type dispatch, validation, transactional INSERT+pgmq.send, metrics); curl-test valid/invalid submissions"
    status: completed
  - id: p5
    content: "Phase 5: workhorse (jobs/ classes, background pgmq loop, status state machine, timeouts, graceful shutdown, metrics); test full processing"
    status: completed
  - id: p6
    content: "Phase 6: housekeeper sweep loop + metrics; test retention predicate"
    status: completed
  - id: p7
    content: "Phase 7: reception backend endpoints + gate proxy + metrics; curl-test JSON API"
    status: completed
  - id: p8
    content: "Phase 8: reception frontend (vendor plotly.min.js, app.js upload/table/popup/theme, styles.css, index.html); browser test"
    status: completed
  - id: p9
    content: "Phase 9: finalize docker-compose.yml + scale overlay; full E2E and workhorse scaling"
    status: completed
isProject: false
---

# textbook-project implementation plan

Concrete, dependency-ordered build sequence. Each phase ends in a runnable, testable checkpoint. The spec's *deployment* order (postgres -> migrator -> housekeeper -> workhorse -> gate -> reception) is preserved at runtime via compose, but the *build* order below is optimized so every phase can be tested in isolation against the already-built lower layers.

All file paths are relative to the repo root. Authoritative spec lives in `requirements/` (see [requirements/requirements.md](requirements/requirements.md)).

## Build/dependency order

```mermaid
flowchart TD
  P0[Phase 0: scaffold + tooling] --> P1[Phase 1: project_library + schemas]
  P0 --> P2[Phase 2: postgres + pgmq image]
  P1 --> P4[Phase 4: gate]
  P2 --> P3[Phase 3: migrator]
  P3 --> P4
  P1 --> P5[Phase 5: workhorse]
  P3 --> P5
  P4 --> P5
  P1 --> P6[Phase 6: housekeeper]
  P3 --> P6
  P1 --> P7[Phase 7: reception backend]
  P4 --> P7
  P7 --> P8[Phase 8: reception frontend]
  P5 --> P9[Phase 9: full compose + E2E + scale]
  P6 --> P9
  P8 --> P9
```

## Phase 0 - Repo scaffolding and tooling
- Create the `services/` tree per [requirements/requirements.md](requirements/requirements.md) *Project layout*: `services/{project_library,postgres,migrator,gate,workhorse,housekeeper,reception}/`.
- Root `pyproject.toml` with `ruff` config (lint `E`/`W` + `ruff format`); per [requirements/dependencies.md](requirements/dependencies.md) *Linting and formatting*.
- `.dockerignore` (exclude `.git`, `__pycache__`, etc.) and `.gitignore`.
- Establish the `requirements.in` -> `pip-compile` -> `requirements.txt` workflow (pin via `pip-tools`). Add a short `README` note on regenerating lockfiles.
- Test: `ruff check .` runs clean on the empty tree; directory layout matches the spec.

## Phase 1 - Shared library `project_library` + schemas
Pure Python, no Docker needed to validate. Owns: env, logging, correlation, db pool, metrics/probes, and the validation contract.
- `services/project_library/env.py` - typed env-var helpers (`PG_DSN`, `HTTP_LISTEN_PORT`, `LOG_FORMAT`, `LOG_LEVEL`, `CLIENT_MAX_BODY_SIZE`, `PG_POOL_MIN_SIZE/MAX_SIZE`, and per-service vars). Defaults from [requirements/configuration.md](requirements/configuration.md).
- `services/project_library/log.py` - `_LOGRECORD_BUILTINS` frozenset, JSON + plain formatters, `CorrelationIdFilter`, custom `TRACE` level (`addLevelName(5,"TRACE")` + `logger.trace`), special-cased `exc_info` key, `setup()`. Per [requirements/observability.md](requirements/observability.md) *Logging* + *Custom TRACE level*.
- `services/project_library/correlation.py` - `correlation_id_var` + `correlation_id_middleware` (echo header back).
- `services/project_library/db.py` - `create_pool(dsn, min_size, max_size, ...)` asyncpg wrapper.
- `services/project_library/metrics.py` - `metrics_handler`, `/livez` `/readyz` `/startupz` handlers (all 200, logged at TRACE), `register_default_routes(app)`. Default global `REGISTRY`.
- `services/project_library/schemas/` - `_base.py` (`JobBase`: `name`, `max_processing_time` rules), `complex_exponent.py`, `fourier_transform.py`, `__init__.py` (`ValidationError`, `parse_into`, `SCHEMAS`). Spec-exact error wording per [requirements/jobs.md](requirements/jobs.md) *Validation contract* + per-type *Validation* lists.
- `services/project_library/requirements.in` - direct deps (`aiohttp`, `asyncpg`, `prometheus_client`; note `pyyaml`/`numpy`/`plotly` are added at the service level where needed).
- Test: import-check each module; exercise `parse_into` over valid/invalid dicts for both job types (boolean-rejection, finite checks, `t_max>t_min`, exactly-one-of `sample_rate`/`t_step`, etc.) in a scratch REPL/script.

## Phase 2 - Postgres + pgmq image
- `services/postgres/Dockerfile` - `FROM postgres:17-trixie`, `apt-get install build-essential git postgresql-server-dev-17`, `git clone` pgmq `v1.11.0`, `make && make install`, drop `/docker-entrypoint-initdb.d/01_pgmq.sql` = `CREATE EXTENSION pgmq;`. Per [requirements/requirements.md](requirements/requirements.md) *Service inventory*.
- Minimal `docker-compose.yml` with just `postgres` (env `POSTGRES_USER/PASSWORD/DB`, `pgdata` volume, `5432:5432`, `pg_isready` healthcheck `interval 5s/timeout 3s/retries 10/start_period 5s`).
- Test (uses `DOCKER_CONTEXT=localhost-tcp` per project skill): `docker compose up postgres`; `psql` -> `\dx` shows `pgmq`; container reports healthy.

## Phase 3 - Migrator
- `services/migrator/__main__.py` - Python retry wrapper: loop `alembic upgrade head` up to `MIGRATION_RETRIES_COUNT` with `MIGRATION_RETRY_INTERVAL` sleeps; WARNING per retry, CRITICAL on final failure, exit non-zero.
- `services/migrator/alembic.ini` + `env.py` (sync `psycopg2`), `versions/00010_initial.py` (`revision="00010"`, `down_revision=None`): create `data` table (columns + types per [requirements/database_schema.md](requirements/database_schema.md); `status text not null`, `correlation_id uuid not null` no default), `idx_data_received_at_desc`, and `op.execute("SELECT pgmq.create('new')")`. Idempotent.
- `services/migrator/Dockerfile` (+ `requirements.in`/`.txt`).
- Add `migrator` to compose: `restart: on-failure`, `depends_on: postgres (service_healthy)`.
- Test: `docker compose up migrator` -> exits 0; table + index + `new` queue exist; re-run is a clean no-op.

## Phase 4 - Gate (first user-facing surface)
- `services/gate/{__main__.py,server.py,handlers.py,db.py}` + `Dockerfile` + reqs (`aiohttp`, `asyncpg`, `pyyaml`, `prometheus_client`).
- `server.py` - app factory wiring `correlation_id_middleware`, a `client_max_size`/413-JSON middleware, asyncpg pool on startup, `register_default_routes`.
- `handlers.py` `PUT /submit` - strict `Content-Type` dispatch (`x-yaml`->`yaml.safe_load`, `json`->`json.loads`, else `400 unsupported content-type`); reject non-mapping root (`400 yaml root must be a mapping`); validate via `SCHEMAS`/`parse_into`; single-transaction `INSERT ... RETURNING id` (incl. `correlation_id` from `correlation_id_var`, minified `json.dumps(..., separators=(",",":"), ensure_ascii=False)`) + `pgmq.send('new', to_jsonb(id))`. Per [requirements/workflows.md](requirements/workflows.md) *Gate* and [requirements/http_api.md](requirements/http_api.md).
- Metrics: `gate_submissions_total{type,outcome}`, `gate_validation_failures_total{type,reason}`.
- Compose: `restart: unless-stopped`, `depends_on` migrator (completed) + postgres (healthy), `/livez` healthcheck, host `8001:5000`.
- Test: `curl -X PUT localhost:8001/submit` with valid YAML/JSON (201 + id; row + queue msg present), invalid type/fields (400 with spec wording), bad content-type (400), bare-list root (400); `curl localhost:8001/metrics`.

## Phase 5 - Workhorse
- `services/workhorse/{__main__.py,server.py,db.py}` + `jobs/{__init__.py,complex_exponent.py,fourier_transform.py}` + `Dockerfile` + reqs (adds `numpy`, `plotly`, `pyyaml`).
- `jobs/` - one class per type with `compute()`/`errormsg()`/`result()`; pure math, no IO. `complex_exponent` -> single `Scatter3d` helix; `fourier_transform` -> 2 figures (Signal 2D; spectrum 3D stems + curve). `result()` returns `{"figures":[{"name":..., **fig.to_dict()}]}`. Per [requirements/jobs.md](requirements/jobs.md) *Job types*.
- `server.py` - single event loop; `aiohttp.web.run_app` serves `/metrics`+probes; pgmq loop as background `asyncio.Task` in `on_startup`, cancelled in `on_cleanup`.
- Main loop - `pgmq.read('new', default_timeout+VT_MARGIN, 1)`; status-state machine (`new`/`processing`/`done`/`error`/missing) with conditional UPDATEs; effective timeout + `pgmq.set_vt`; `asyncio.wait_for`; SIGTERM graceful shutdown ("interrupted by worker shutdown"); `pgmq.delete`. Per [requirements/workflows.md](requirements/workflows.md) *Workhorse*.
- Metrics: `workhorse_messages_processed_total{type,outcome}`, `workhorse_processing_timeouts_total{type}`, unlabelled `workhorse_in_flight` gauge. Re-validate logger `workhorse.validate.<type>`.
- Compose: `restart: unless-stopped`, `stop_signal: SIGTERM`, `stop_grace_period: 20s`, depends_on as gate, host `8003:5000`.
- Test: submit via gate, watch row go `new`->`processing`->`done` with figure JSON; force a timeout (tiny `max_processing_time` + large signal) -> error result + timeout counter; `docker compose stop workhorse` mid-job -> "interrupted by worker shutdown".

## Phase 6 - Housekeeper
- `services/housekeeper/{__main__.py,server.py,db.py}` + `Dockerfile` + reqs (`aiohttp`, `asyncpg`, `prometheus_client`).
- Sweep loop every `DATA_POLL_INTERVAL`: delete rows where `processing_stop` older than `MAX_DATA_AGE` AND not in latest `MAX_DATA_COUNT` by `received_at`; never touches `processing_stop IS NULL`. Per [requirements/workflows.md](requirements/workflows.md) *Housekeeper*.
- Metrics: `housekeeper_sweeps_total`, `housekeeper_rows_deleted_total`. Exactly one replica.
- Compose: `restart: unless-stopped`, depends_on migrator+postgres, host `8002:5000`.
- Test: seed old/finalized rows + recent rows; tune envs low; verify retention predicate keeps the latest N and `new`/`processing` rows.

## Phase 7 - Reception backend (proxy + JSON API)
- `services/reception/{__main__.py,server.py,handlers.py}` + `Dockerfile` + reqs.
- Endpoints per [requirements/http_api.md](requirements/http_api.md): `GET /`, `GET /static/*` (`Cache-Control: public, max-age=3600`), `GET /api/data` (projection, ISO-8601 ms+`Z` timestamps, order by `received_at DESC`), `GET /api/data/{id}/result` (200/409/404), `DELETE /api/data/{id}` (204/404), `PUT /api/submit` (buffer body, single shared `ClientSession` on `app["gate_client"]`, `ClientTimeout(total=20)`, propagate `X-Correlation-ID`, verbatim passthrough, `502 gate unreachable` on network error).
- Metrics: `reception_http_requests_total{path,method,status}`, `reception_http_request_duration_seconds`, `reception_submissions_total{outcome}`, `reception_gate_proxy_duration_seconds`.
- Compose: depends_on adds `gate (service_healthy)`, host `8000:5000`, inject `RECEPTION_REFRESH_INTERVAL_MS` into served HTML.
- Test: `curl` each endpoint (submit -> proxied 201; data list shape + timestamps; result 409 while processing then 200; delete 204/404; gate-down -> 502).

## Phase 8 - Reception frontend
- Vendor `services/reception/static/plotly.min.js` (one-time download of Plotly.js v3.5.1 from the CDN, then committed; needs network access).
- `static/app.js` (ES2022 module): file-form lifecycle (choose -> list w/ trashbins -> Submit -> sequential upload w/ per-file states + 3-attempt auto-retry + manual retry -> "Upload more files"); table polling (full `<tbody>` re-render); view-result hand-rolled modal (>=80vw/80vh, single/multi-figure via `Plotly.newPlot`, error popup w/ correlation-id header); delete `<dialog>` confirm (Yes pre-focused); theme selector (Tango light/dark + system, cookie-persisted). Per [requirements/workflows.md](requirements/workflows.md) *Browser* sections + *Theming* + *Result popup rendering*.
- `static/styles.css` - hand-written, Tango tokens under `[data-theme=...]`.
- `templates`/`index.html` served by `GET /`.
- Test: open `http://localhost:8000`, upload sample YAMLs, watch table update, open result popups (helix + spectrum), exercise retry/delete/theme toggle.

## Phase 9 - Full compose integration, E2E, and scaling
- Finalize `docker-compose.yml`: all 6 services, the `pgdata` volume, the user-defined network, full `depends_on`/`restart`/`healthcheck` matrix per [requirements/deployment.md](requirements/deployment.md), host ports `8000..8003`+`5432`, inlined env defaults (no `.env`).
- `docker-compose.scale.yml`: sole override `workhorse.ports: []`.
- Test: clean `docker compose down -v && docker compose up` brings the stack up in order; full browser E2E for both job types; `docker compose -f docker-compose.yml -f docker-compose.scale.yml up --scale workhorse=3` drains a backlog across replicas; spot-check `/metrics` on each service.

## Out of scope (already tracked)
No tests/CI, no `.env`, no Prometheus/Grafana, no uvloop, real probe bodies, etc. - see [requirements/future.md](requirements/future.md) and [requirements/exercises.md](requirements/exercises.md).