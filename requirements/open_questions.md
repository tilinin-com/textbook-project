# Open questions before writing code

Questions I'd like you to answer before I start implementation. Each item lists what is currently underspecified and a concrete proposal so you can just say "yes / your call / no, do X instead".

Most of these are deliberately small. The skill `textbook-project-requirements` explicitly says the spec leaves package versions and UI styling beyond the named sizes as implementation choices — those are the bulk of what's listed below. The remaining items are the small set of genuine ambiguities the spec doesn't pin down.

---

## 1. Python dependencies

The spec only pins `python:3.13-slim-trixie` and `plotly.js v3.5.1`. Everything else is the developer's call.

1. **`requirements.txt` pinning strategy.** Pin each package to a single `==X.Y.Z` version per service (reproducible builds), or use `>=X.Y,<X+1` ranges (lighter maintenance)?

   **Answer:** Per-service `requirements.in` with `>=X.Y,<X+1` ranges for direct deps; `pip-compile` (from the actively-maintained `pip-tools` project) generates a fully-pinned `requirements.txt` (the lockfile) that the Dockerfile actually installs from.
2. **Initial package set per service** — please confirm:
   - **migrator**: `alembic`, `asyncpg`, `psycopg2-binary` (Alembic's sync driver — Alembic's async support is awkward), `pyyaml` not needed.
   - **gate**: `aiohttp`, `asyncpg`, `pyyaml`, `prometheus_client`.
   - **workhorse**: `aiohttp`, `asyncpg`, `numpy`, `plotly`, `pyyaml`, `prometheus_client`.
   - **housekeeper**: `aiohttp`, `asyncpg`, `prometheus_client`.
   - **reception**: `aiohttp`, `asyncpg`, `prometheus_client` (no `pyyaml`: it forwards raw bytes to gate without parsing).

   **Answer:** Confirmed. JSON handling uses the stdlib `json` module everywhere — no external dep needed for JSON.
3. **`pyyaml` choice.** OK to standardize on stdlib-friendly `yaml.safe_load` (no aliases, no Python tags, no arbitrary object construction)? Gate is the only YAML parser in the system.

   **Answer:** Yes. Use `yaml.safe_load` exclusively in gate; no aliases, no Python tags, no arbitrary object construction.
4. **JSON library.** Stdlib `json` everywhere, or pull in `orjson` for the hot paths (workhorse result write, reception `/api/data` projection)? My default is stdlib.

   **Answer:** Stdlib `json` everywhere.
5. **uvloop / aiohttp acceleration.** Skip uvloop for now (project mandate says "lightweight" but doesn't pin a loop policy)?

   **Answer:** Use the stdlib asyncio loop in this iteration. Tracked as a future-work item in `future.md` (*Evaluate introduction of `uvloop`*) to reevaluate later.

## 2. Service-internal Python layout

The spec gives the on-disk tree but not the module organization inside each service. My proposal — please flag anything you'd change:

```
services/<service>/
  __main__.py             # entrypoint (python /app)
  server.py               # aiohttp app factory / asyncio loop wiring
  handlers.py             # route handlers (gate, reception)
  db.py                   # asyncpg pool helpers (uses project_library/db.py)
  jobs/                   # workhorse only: complex_exponent.py, fourier_transform.py, __init__.py registers JOB_CLASSES
  Dockerfile
  requirements.in
  requirements.txt        # lockfile; includes project_library deps via -r

services/project_library/
  __init__.py
  requirements.in         # direct deps only; no requirements.txt (never installed standalone)
  env.py                  # typed env-var helpers (PG_DSN, HTTP_LISTEN_PORT, ...)
  db.py                   # create_pool(dsn, min_size, max_size, ...) wrapper
  log.py                  # _LOGRECORD_BUILTINS, formatters (json+plain), CorrelationIdFilter, setup()
  correlation.py          # correlation_id_var + correlation_id_middleware
  metrics.py              # /metrics handler + health-probe handlers, register_default_routes(app)
  schemas/
    __init__.py           # SCHEMAS registry, parse_into, ValidationError
    _base.py              # JobBase
    complex_exponent.py
    fourier_transform.py
```

6. **Service entrypoint.** OK to use `python -m app` (i.e. `services/<svc>/app/__main__.py`) uniformly, or do you prefer a `services/<svc>/main.py` next to `app/`?

   **Answer:** Service source lives flat under `services/<svc>/` (no `app/` subpackage). Launch each service with `CMD ["python", "/app"]`. Python loads `/app/__main__.py` as `__main__` and prepends `/app` to `sys.path`. Entrypoint source file is `services/<svc>/__main__.py`.
7. **`project_library` import path and dependency locking.** Rename `services/_shared/` → `services/project_library/`. Build context is the repo root. Each service's Dockerfile does `COPY services/<svc> /app` then `COPY services/project_library /app/project_library`, with `WORKDIR /app`. Service code imports as `from project_library.<module> import ...`. No `PYTHONPATH` modification needed — `python /app` (see Q6) puts `/app` on `sys.path` automatically. Constraint: no service may have its own `project_library/` subdirectory in its source tree (the second COPY must win). **Dependency management:** `services/project_library/requirements.in` lists the library's direct deps but has no lockfile. Each `services/<svc>/requirements.in` includes it via `-r ../project_library/requirements.in` plus the service's own direct deps; `pip-compile` produces a single coherent `services/<svc>/requirements.txt` for the full resolved graph. The Dockerfile installs only that lockfile — never a separate lock for `project_library`, avoiding cross-location version conflicts.
8. **One `services/project_library/log.py` or split.** The spec describes `_LOGRECORD_BUILTINS`, both formatters, the filter, *and* implicitly the middleware all on the observability side. OK to put the middleware in `project_library/correlation.py` (separate file) and keep `project_library/log.py` purely about formatters + filter, or do you want everything in `project_library/log.py`?

   **Answer:** Split: correlation ID middleware lives in `project_library/correlation.py`; `project_library/log.py` is purely formatters + filter.

## 3. Docker / compose

9. **Non-root user in images.** Add a `USER appuser` (uid 1000) to every custom Dockerfile, or stay as root for simplicity in a learning project?

   **Answer:** Stay as root.
10. **`restart:` policy** per service. Proposal:
    - `postgres`, `reception`, `gate`, `workhorse`, `housekeeper`: `restart: unless-stopped`
    - `migrator`: `restart: on-failure` (so its retry loop is the *first* line of defense, compose restart is the *second*).
11. **`depends_on` conditions.** Proposal:
    - `migrator` depends on `postgres` with `condition: service_healthy`.
    - `gate`, `workhorse`, `housekeeper`, `reception` depend on `migrator` with `condition: service_completed_successfully`, and on `postgres` with `condition: service_healthy`.
12. **postgres healthcheck.** Per spec, `pg_isready -U app -d textbookproject` — any preferred `interval`/`timeout`/`retries`/`start_period`? Default: `interval: 5s, timeout: 3s, retries: 10, start_period: 5s`.
13. **`docker-compose.scale.yml` contents.** Per `deployment.md` *Compose layout* it overrides `workhorse.ports` to `[]`. Anything else (e.g. bumping `PG_POOL_MAX_SIZE`, dropping the workhorse `container_name`)? My default: only the `ports: []` override.

## 4. Database / migrator

14. **`data.status` constraint.** Plain `text not null` (per the schema table) or add `CHECK (status IN ('new', 'processing', 'done', 'error'))`? The spec lists the four values exhaustively; a CHECK is cheap insurance. My default: add the CHECK.
15. **`data.correlation_id` default.** `uuid not null` with no `default` (gate always supplies it), or `default gen_random_uuid()` as a belt-and-suspenders? My default: no default — gate always supplies.
16. **Alembic env.** Sync `psycopg2` driver in `env.py` (standard Alembic) — workhorse/gate/housekeeper/reception still use `asyncpg` at runtime. OK?
17. **Migrator retry loop.** Implement as a small Python wrapper (`services/migrator/app/__main__.py`) that loops `alembic upgrade head` up to `MIGRATION_RETRIES_COUNT` times with `MIGRATION_RETRY_INTERVAL` between attempts, logging each retry as `WARNING` and the final failure as `CRITICAL`. Or do you prefer a shell wrapper?
18. **Single revision file name.** OK to call it `versions/0001_initial.py` with `revision = "0001"`, `down_revision = None`?

## 5. JSON / YAML edge cases

19. **Minified JSON for `data.input`.** I'll use `json.dumps(payload, separators=(",", ":"), ensure_ascii=False)`. Confirm `ensure_ascii=False` is OK (it keeps Cyrillic / emoji `name` fields legible in the DB and result JSON).
20. **YAML → JSON conversion.** Gate parses with `yaml.safe_load`, then `json.dumps`s the resulting dict for storage. OK to reject documents whose YAML root is not a mapping (e.g. a bare list at root) with `400 {"error": "yaml root must be a mapping"}`?
21. **Gate `Content-Type` dispatch.** Per `http_api.md`: accepts `application/x-yaml` and `application/json`. What about missing/empty/other `Content-Type` headers — strict reject with 400, or fall back to "try YAML (which also parses JSON)"? My default: strict — `415` with `{"error": "unsupported content-type"}` for anything other than the two listed values. Note: this is a slight deviation from the spec which only documents 400; OK to add 415?

## 6. HTTP behaviour

22. **Reception → gate HTTP client.** Single `aiohttp.ClientSession` stored on `app["gate_client"]`, created at startup, closed at shutdown. OK?
23. **Reception streams the request body or buffers it.** Default: buffer (simpler, and `CLIENT_MAX_BODY_SIZE` is 16 MiB). Stream if you'd rather avoid the buffer.
24. **`PUT /api/submit` retry semantics on the reception side.** When gate is unreachable (network error from `ClientSession.put`), reception returns `502 {"error": "gate unreachable"}` immediately — no server-side retries (the browser already has its 3-attempt cycle). Confirm.
25. **Reception → gate timeout.** Set a `ClientTimeout(total=<X>)` on the gate call so reception doesn't hang forever if gate is wedged. Reasonable default: 30 s? Or longer because gate's validation is supposed to be fast and the only slow path is connection waiting?
26. **`GET /static/*` caching.** Add `Cache-Control: public, max-age=31536000, immutable` (one year) for vendored static assets? Or skip cache headers entirely (browser default caching)?

## 7. Workhorse

27. **Hybrid loop layout.** Single asyncio event loop, with `aiohttp.web.run_app` running the `/metrics`/`/livez`/`/readyz`/`/startupz` server, and the pgmq processing loop scheduled as a background `asyncio.Task` started in an `on_startup` hook and cancelled in `on_cleanup`. OK?
28. **`pgmq.read` signature.** Per spec: `pgmq.read('new', <vt_seconds>, 1)` returning at most one message. I'll call it via `await conn.fetchrow("SELECT * FROM pgmq.read($1, $2, $3)", "new", vt, 1)`. Confirm.
29. **`workhorse_in_flight` gauge.** Per spec it's a Gauge labelled by `type`. Increment on entering compute, decrement in a `finally` block. OK?
30. **Re-validation logger name.** `workhorse.revalidate.<type>` (mirrors gate's `gate.validators.<type>` pattern in `observability.md`'s example)? Or just `workhorse`?

## 8. Reception frontend

31. **JS architecture.** Vanilla ES2022 module (single `app.js`, `<script type="module" src="/static/app.js">`), no bundler, no transpiler. Plotly loaded as a classic `<script src="/static/plotly.min.js">` before the module. OK?
32. **CSS approach.** Hand-written `styles.css`, no framework (Bootstrap/Tailwind/etc.). OK?
33. **Visual theme.** No theme specified beyond the few pixel sizes. Default proposal: system font stack (`system-ui, sans-serif`), light background (`#fff`), neutral grey table borders, dark grey text. Flag if you want anything specific.
34. **Upload list location.** Render the per-file upload state list **inside the submission-form area**, immediately below the file input and submit button, so it scrolls with the form. (As opposed to a separate region, or a toast stack.) OK?
35. **Failure-message hover.** For a red-cross failure, show the gate error body via the standard `title="..."` attribute on the cross — simple browser tooltip, no JS. OK, or do you want a custom tooltip?
36. **Delete-confirmation dialog.** Custom HTML modal (`<dialog>` element with `showModal()`), Yes pre-focused, Esc / backdrop / No to cancel. The browser's native `confirm()` is NOT used (spec calls for a custom dialog with Yes pre-focused, and `confirm()` can't pre-focus the affirmative button). OK?
37. **Polling cadence vs tab visibility.** Should reception's `setInterval(fetchData, RECEPTION_REFRESH_INTERVAL_MS)` pause when `document.hidden === true` (Page Visibility API), or keep polling regardless? My default: pause when hidden, resume on visibilitychange — cheap optimization, no spec impact.
38. **Polling pause while popup is open.** Should table polling continue while the result popup is open, or pause until the popup closes? My default: continue (the table behind is still useful to glance at).
39. **Table-update strategy.** On each poll, fully re-render the `<tbody>` from scratch (simple), or diff and reorder rows (smoother but more code)? My default: full re-render — table is bounded to ~10 rows by housekeeper.
40. **Result popup container.** Implement via the native `<dialog>` element (with backdrop-pseudo-element styling), or a hand-rolled `<div class="overlay">` + `<div class="popup">`? `<dialog>` gives `Esc` and backdrop-click handling almost for free.
41. **Plotly figure container sizing.** With `responsive: true`, Plotly resizes to its container. For the multi-figure case (two figures horizontally in `fourier_transform`), use CSS grid with `grid-template-columns: 1fr 1fr` and `min-height: 0` per cell. OK?

## 9. Observability fine print

42. **`logger.exception` traceback in JSON mode.** Stdlib's default `Formatter.format` glues traceback text onto `record.message`. In JSON mode I'll surface it as a dedicated `exc_info: "<traceback string>"` key in the JSON object. OK?
43. **Health-probe handlers are not logged at INFO.** A Kubernetes-style probe hits `/livez` every few seconds and would drown the logs. I'll add an access-log filter that downgrades probe paths to `DEBUG`. OK?
44. **`/metrics` not logged at INFO either.** Same reason. OK?
45. **`prometheus_client.REGISTRY` per process.** Default global registry is fine (single-process services). OK?

## 10. Out-of-scope-confirmations

These are things I expect to *not* do in this iteration; please confirm.

46. **No tests in this pass.** I'm not adding `pytest`, fixtures, or CI. The spec doesn't require them. OK to skip, or do you want a minimal smoke test (e.g. one schema-validation test per job type)?
47. **No linting/formatting config.** I'm not adding `ruff`/`black`/`mypy`/`pyproject.toml`. The spec doesn't require them. OK to skip?
48. **No `.env` file.** Compose defaults are inlined directly in `docker-compose.yml`. The env-anchor refactor is listed in `exercises.md`, so I'll leave the file out for now and let you do that as the practice exercise. OK?

---

When you've answered, I'll stop bothering you and start writing code.
