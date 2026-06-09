# Dependencies and packaging

This document inventories the third-party Python packages and JavaScript libraries that each service depends on, plus the in-repo packaging conventions (entrypoint shape, import path of `project_library`, file layout inside each service).

The high-level technology choices (Python 3.13, `aiohttp`, `asyncpg`, Plotly, vendored `plotly.min.js` — no third-party CDNs) are **mandatory** and live in [`requirements.md`](./requirements.md) *Mandatory concepts to follow*. This document specifies the concrete package set per service, version-pinning strategy, and packaging conventions consistent with those mandates.

## Python package set per service

Each service declares its **direct** dependencies in a `requirements.in` file with loose ranges (`>=X.Y,<X+1`), and `pip-compile` (from `pip-tools`) generates a fully-pinned `requirements.txt` lockfile that the Dockerfile installs from. See *Version-pinning strategy* below.

The shared library lives in `services/project_library/`; its direct dependencies are listed in `services/project_library/requirements.in`. Every service includes it via `-r ../project_library/requirements.in` plus its own direct deps (see *Dependency locking across `project_library`*), so the per-service lockfile resolves the full graph in one place.

| Service | Direct third-party packages |
|---|---|
| **migrator** | `alembic`, `asyncpg`, `psycopg2-binary` |
| **gate** | `aiohttp`, `asyncpg`, `pyyaml`, `prometheus_client` |
| **workhorse** | `aiohttp`, `asyncpg`, `numpy`, `plotly`, `pyyaml`, `prometheus_client` |
| **housekeeper** | `aiohttp`, `asyncpg`, `prometheus_client` |
| **reception** | `aiohttp`, `asyncpg`, `prometheus_client` |

Notes:

* **`psycopg2-binary` is migrator-only.** Alembic runs its migrations through the synchronous `psycopg2` driver (Alembic's async support is awkward); all four runtime services (gate, workhorse, housekeeper, reception) use `asyncpg` exclusively. See `migrator`'s Alembic `env.py` (*Packaging and import conventions* below).
* **`pyyaml` is gate-only at parse time** — gate is the sole YAML parser in the system. Reception forwards raw bytes to gate without parsing, so it needs no `pyyaml`. Workhorse lists `pyyaml` because it shares `project_library` import surface, but its inputs arrive as JSON text from the DB. Gate parses with **`yaml.safe_load` exclusively** — no aliases, no Python tags, no arbitrary object construction.
* **JSON handling uses the stdlib `json` module everywhere.** No `orjson`, no other JSON dependency, on any path (including workhorse's result write and reception's `/api/data` projection).
* **Event loop.** All four async services use Python's stdlib `asyncio` loop in this iteration. `uvloop` is deliberately not adopted yet — tracked in [`future.md`](./future.md) *Evaluate introduction of `uvloop`*.

## Version-pinning strategy

* **`requirements.in`** (per service, and one for `project_library`) lists **direct** dependencies only, each constrained loosely as `>=X.Y,<X+1` (next-major exclusion) for light maintenance.
* **`requirements.txt`** is the **lockfile**, produced by `pip-compile` (from the actively-maintained [`pip-tools`](https://github.com/jazzband/pip-tools) project). It pins every package (direct and transitive) to a single `==X.Y.Z` version for reproducible image builds.
* Each service's **Dockerfile installs only the lockfile** (`pip install -r requirements.txt`), never the `.in` file. Regenerating the lockfile (`pip-compile`) is a developer action, committed alongside the `.in` change.
* The only versions pinned by the *spec* are `python:3.13-slim-trixie` and Plotly.js v3.5.1 (see [`requirements.md`](./requirements.md) *Mandatory concepts to follow*); every Python package version is chosen by the lockfile at compile time.

## JavaScript libraries (reception only)

* **Plotly.js v3.5.1** — the only pinned third-party JavaScript dependency. Vendored at `services/reception/static/plotly.min.js`. No CDN. See [`requirements.md`](./requirements.md) *Mandatory concepts to follow* for the full clause (download source, manual version-bump procedure).

The reception frontend is a **vanilla ES2022 module** (`services/reception/static/app.js`, loaded via `<script type="module" src="/static/app.js">`) — no bundler, no transpiler, no npm build step. Plotly.js is loaded as a **classic** `<script src="/static/plotly.min.js">` *before* the module so the global `Plotly` is available when the module runs. Styling is **hand-written `styles.css`** with no CSS framework (no Bootstrap/Tailwind/etc.); the colour system and theming are specified in [`workflows.md`](./workflows.md) *Theming*.

## Packaging and import conventions

### Service layout and entrypoint

Service source lives **flat** under `services/<svc>/` — there is no `app/` subpackage. The container launches each service with `CMD ["python", "/app"]`: Python loads `/app/__main__.py` as `__main__` and prepends `/app` to `sys.path`, so no `PYTHONPATH` is set. The entrypoint source file is therefore `services/<svc>/__main__.py`.

Proposed intra-service modules (a guideline, not a hard contract):

```
services/<service>/
  __main__.py             # entrypoint (python /app)
  server.py               # aiohttp app factory / asyncio loop wiring
  handlers.py             # route handlers (gate, reception)
  db.py                   # asyncpg pool helpers (wraps project_library/db.py)
  jobs/                   # workhorse only: complex_exponent.py, fourier_transform.py,
                          #   __init__.py registers JOB_CLASSES
  Dockerfile
  requirements.in
  requirements.txt        # lockfile; pulls in project_library deps via -r
```

### `project_library` import path and dependency locking

The shared library is `services/project_library/`. Each Dockerfile does `COPY services/<svc> /app` then `COPY services/project_library /app/project_library` (with `WORKDIR /app`), so service code imports it as `from project_library.<module> import ...`. No `PYTHONPATH` modification is needed — `python /app` already puts `/app` on `sys.path` (see *Service layout and entrypoint*).

**Constraint:** no service may ship its own `project_library/` subdirectory in its source tree — the second `COPY` must win.

**Dependency locking.** `services/project_library/requirements.in` lists the library's direct deps but has **no lockfile** (it is never installed standalone). Each `services/<svc>/requirements.in` includes it via `-r ../project_library/requirements.in` plus the service's own direct deps; `pip-compile` produces a single coherent `services/<svc>/requirements.txt` for the full resolved graph. The Dockerfile installs only that lockfile — never a separate lock for `project_library` — which avoids cross-location version conflicts.

### `project_library` module split

`project_library` is organized as:

* `env.py` — typed env-var helpers (`PG_DSN`, `HTTP_LISTEN_PORT`, …);
* `db.py` — `create_pool(dsn, min_size, max_size, …)` asyncpg wrapper;
* `log.py` — the two formatters (`json` + `plain`), `_LOGRECORD_BUILTINS`, and `CorrelationIdFilter`, plus `setup()`. **Purely formatters + filter** — no middleware here;
* `correlation.py` — `correlation_id_var` and the `correlation_id_middleware` (kept out of `log.py` deliberately);
* `metrics.py` — the `/metrics` handler, the `/livez` / `/readyz` / `/startupz` health-probe handlers, and `register_default_routes(app)`;
* `schemas/` — the validation contract (see [`jobs.md`](./jobs.md) *Validation contract*).

### migrator

`services/migrator/__main__.py` is a small **Python** retry wrapper (not a shell script): it loops `alembic upgrade head` up to `MIGRATION_RETRIES_COUNT` times with `MIGRATION_RETRY_INTERVAL` seconds between attempts, logging each retry at `WARNING` and the final failure at `CRITICAL` before exiting non-zero (see [`configuration.md`](./configuration.md) *Migrator*). Alembic's `env.py` uses the **synchronous `psycopg2`** driver (standard Alembic); only runtime services use `asyncpg`. The single revision file is `versions/00010_initial.py` with `revision = "00010"`, `down_revision = None`; future revisions increment by 10 (`00020`, `00030`, …).

## Linting and formatting

The repo standardizes on **[`ruff`](https://github.com/astral-sh/ruff)** for PEP 8 compliance: `ruff check` for linting (pycodestyle `E`/`W` rules and related checks) and `ruff format` for formatting. Configuration lives in a single `pyproject.toml` at the repository root. No `black`/`mypy` is configured in this iteration.
