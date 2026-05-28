# Open questions before writing code

Questions I'd like you to answer before I start implementation. Each item lists what is currently underspecified (or what I want to double-check my interpretation of) and a concrete proposal so you can just say "yes / your call / no, do X instead".

Most of these are deliberately small. Skill `textbook-project-requirements` explicitly says the spec leaves package versions and UI styling beyond the named sizes as implementation choices — those are the bulk of what's listed below. I want to confirm I understand the few remaining genuine ambiguities so I don't bake the wrong interpretation into multiple services.

---

## 1. Python dependencies

The spec only pins `python:3.13-slim-trixie` and `plotly.js v3.5.1`. Everything else is the developer's call.

1. **`requirements.txt` pinning strategy.** Pin each package to a single `==X.Y.Z` version per service (reproducible builds), or use `>=X.Y,<X+1` ranges (lighter maintenance)?
2. **Initial package set per service** — please confirm:
   - **migrator**: `alembic`, `asyncpg`, `psycopg2-binary` (Alembic's sync driver — Alembic's async support is awkward), `pyyaml` not needed.
   - **gate**: `aiohttp`, `asyncpg`, `pyyaml`, `prometheus_client`.
   - **workhorse**: `aiohttp`, `asyncpg`, `numpy`, `plotly`, `pyyaml`, `prometheus_client`.
   - **housekeeper**: `aiohttp`, `asyncpg`, `prometheus_client`.
   - **reception**: `aiohttp`, `asyncpg`, `prometheus_client` (no `pyyaml`: it forwards raw bytes to gate without parsing).
3. **`pyyaml` choice.** OK to standardize on stdlib-friendly `yaml.safe_load` (no aliases, no Python tags, no arbitrary object construction)? Gate is the only YAML parser in the system.
4. **JSON library.** Stdlib `json` everywhere, or pull in `orjson` for the hot paths (workhorse result write, reception `/api/data` projection)? My default is stdlib.
5. **uvloop / aiohttp acceleration.** Skip uvloop for now (project mandate says "lightweight" but doesn't pin a loop policy)?

## 2. Service-internal Python layout

The spec gives the on-disk tree but not the module organization inside each service. My proposal — please flag anything you'd change:

```
services/<service>/
  app/
    __init__.py
    __main__.py           # entrypoint (python -m app)
    server.py             # aiohttp app factory / asyncio loop wiring
    handlers.py           # route handlers (gate, reception)
    db.py                 # asyncpg pool helpers (uses _shared/db.py)
    jobs/                 # workhorse only: complex_exponent.py, fourier_transform.py, __init__.py registers JOB_CLASSES
  Dockerfile
  requirements.txt

services/_shared/
  __init__.py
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
7. **`_shared` import path.** Dockerfile copies repo to `/app/`, sets `WORKDIR /app/services/<svc>`, and adds `/app` to `PYTHONPATH` so `from _shared.schemas import ...` works. OK?
8. **One `services/_shared/log.py` or split.** The spec describes `_LOGRECORD_BUILTINS`, both formatters, the filter, *and* implicitly the middleware all on the observability side. OK to put the middleware in `_shared/correlation.py` (separate file) and keep `_shared/log.py` purely about formatters + filter, or do you want everything in `_shared/log.py`?

## 3. Docker / compose

9. **Non-root user in images.** Add a `USER appuser` (uid 1000) to every custom Dockerfile, or stay as root for simplicity in a learning project?
10. **`restart:` policy** per service. Proposal:
    - `postgres`, `reception`, `gate`, `workhorse`, `housekeeper`: `restart: unless-stopped`
    - `migrator`: `restart: on-failure` (so its retry loop is the *first* line of defense, compose restart is the *second*).
11. **`depends_on` conditions.** Proposal:
    - `migrator` depends on `postgres` with `condition: service_healthy`.
    - `gate`, `workhorse`, `housekeeper`, `reception` depend on `migrator` with `condition: service_completed_successfully`, and on `postgres` with `condition: service_healthy`.
12. **postgres healthcheck.** Per spec, `pg_isready -U app -d textbookproject` — any preferred `interval`/`timeout`/`retries`/`start_period`? Default: `interval: 5s, timeout: 3s, retries: 10, start_period: 5s`.
13. **`docker-compose.scale.yml` contents.** Per `scaling.md` it overrides `workhorse.ports` to `[]`. Anything else (e.g. bumping `PG_POOL_MAX_SIZE`, dropping the workhorse `container_name`)? My default: only the `ports: []` override.

## 4. Database / migrator

14. **`data.status` constraint.** Plain `text not null` (per the schema table) or add `CHECK (status IN ('new', 'processing', 'done', 'error'))`? The spec lists the four values exhaustively; a CHECK is cheap insurance. My default: add the CHECK.
15. **`data.correlation_id` default.** `uuid not null` with no `default` (gate always supplies it), or `default gen_random_uuid()` as a belt-and-suspenders? My default: no default — gate always supplies.
16. **Alembic env.** Sync `psycopg2` driver in `env.py` (standard Alembic) — workhorse/gate/housekeeper/reception still use `asyncpg` at runtime. OK?
17. **Migrator retry loop.** Implement as a small Python wrapper (`services/migrator/app/__main__.py`) that loops `alembic upgrade head` up to `MIGRATION_RETRIES_COUNT` times with `MIGRATION_RETRY_INTERVAL` between attempts, logging each retry as `WARNING` and the final failure as `CRITICAL`. Or do you prefer a shell wrapper?
18. **`pgmq.create('new')`** is idempotent already, but the migration also creates the `data` table — Alembic alone is enough to guarantee idempotency. Confirm I should *not* add `CREATE TABLE IF NOT EXISTS`-style guards (Alembic versioning handles re-run safety).
19. **Single revision file name.** OK to call it `versions/0001_initial.py` with `revision = "0001"`, `down_revision = None`?

## 5. JSON / YAML edge cases

20. **Minified JSON for `data.input`.** I'll use `json.dumps(payload, separators=(",", ":"), ensure_ascii=False)`. Confirm `ensure_ascii=False` is OK (it keeps Cyrillic / emoji `name` fields legible in the DB and result JSON).
21. **YAML → JSON conversion.** Gate parses with `yaml.safe_load`, then `json.dumps`s the resulting dict for storage. OK to reject documents whose YAML root is not a mapping (e.g. a bare list at root) with `400 {"error": "yaml root must be a mapping"}`?
22. **Gate `Content-Type` dispatch.** Per `http_api.md`: accepts `application/x-yaml` and `application/json`. What about missing/empty/other `Content-Type` headers — strict reject with 400, or fall back to "try YAML (which also parses JSON)"? My default: strict — `415` with `{"error": "unsupported content-type"}` for anything other than the two listed values. Note: this is a slight deviation from the spec which only documents 400; OK to add 415?
23. **`max_processing_time` upper-bound sanity.** Spec says "positive number, no upper bound". A user could submit `max_processing_time: 1e18` and tie up a worker for ~30 billion years. OK to leave it literally unbounded?

## 6. HTTP behaviour

24. **Reception → gate HTTP client.** Single `aiohttp.ClientSession` stored on `app["gate_client"]`, created at startup, closed at shutdown. OK?
25. **Reception streams the request body or buffers it.** Default: buffer (simpler, and `CLIENT_MAX_BODY_SIZE` is 16 MiB). Stream if you'd rather avoid the buffer.
26. **`PUT /api/submit` retry semantics on the reception side.** When gate is unreachable (network error from `ClientSession.put`), reception returns `502 {"error": "gate unreachable"}` immediately — no server-side retries (the browser already has its 3-attempt cycle). Confirm.
27. **Reception → gate timeout.** Set a `ClientTimeout(total=<X>)` on the gate call so reception doesn't hang forever if gate is wedged. Reasonable default: 30 s? Or longer because gate's validation is supposed to be fast and the only slow path is connection waiting?
28. **`X-Correlation-ID` minting on reception's read-only endpoints** (`GET /`, `GET /static/*`, `GET /api/data`, `GET /api/data/{id}/result`, `DELETE /api/data/{id}`). The middleware mints a UUID for *every* request — including these. OK, or do you only want it minted on `/api/submit`?
29. **Echo `X-Correlation-ID` on responses for *all* routes, including `GET /static/*`.** Same answer as above? My default: yes, uniform — the middleware doesn't care what the route does.
30. **CORS headers.** Per `future.md`, direct external access to gate is out of scope. Reception is same-origin with the browser. OK to ship zero CORS headers in this iteration?
31. **`GET /static/*` caching.** Add `Cache-Control: public, max-age=31536000, immutable` (one year) for vendored static assets? Or skip cache headers entirely (browser default caching)?
32. **413 path.** Spec mandates `{"error": "request body exceeds <N> bytes"}` JSON 413 on both gate and reception. Confirm reception emits this for both `/api/submit` (where it matters) and `/api/data` etc. (where bodies are tiny anyway).

## 7. Workhorse

33. **Hybrid loop layout.** Single asyncio event loop, with `aiohttp.web.run_app` running the `/metrics`/`/livez`/`/readyz`/`/startupz` server, and the pgmq processing loop scheduled as a background `asyncio.Task` started in an `on_startup` hook and cancelled in `on_cleanup`. OK?
34. **`pgmq.read` signature.** Per spec: `pgmq.read('new', <vt_seconds>, 1)` returning at most one message. I'll call it via `await conn.fetchrow("SELECT * FROM pgmq.read($1, $2, $3)", "new", vt, 1)`. Confirm.
35. **`pgmq.set_vt` only when effective timeout differs.** Per spec. Confirm the comparison is exact (`!=`), not "differs by more than epsilon".
36. **`workhorse_in_flight` gauge.** Per spec it's a Gauge labelled by `type`. Increment on entering compute, decrement in a `finally` block. OK?
37. **Re-validation logger name.** `workhorse.revalidate.<type>` (mirrors gate's `gate.validators.<type>` pattern in `observability.md`'s example)? Or just `workhorse`?

## 8. Reception frontend

38. **JS architecture.** Vanilla ES2022 module (single `app.js`, `<script type="module" src="/static/app.js">`), no bundler, no transpiler. Plotly loaded as a classic `<script src="/static/plotly.min.js">` before the module. OK?
39. **CSS approach.** Hand-written `styles.css`, no framework (Bootstrap/Tailwind/etc.). OK?
40. **Visual theme.** No theme specified beyond the few pixel sizes. Default proposal: system font stack (`system-ui, sans-serif`), light background (`#fff`), neutral grey table borders, dark grey text. Flag if you want anything specific.
41. **Upload list location.** Render the per-file upload state list **inside the submission-form area**, immediately below the file input and submit button, so it scrolls with the form. (As opposed to a separate region, or a toast stack.) OK?
42. **Failure-message hover.** For a red-cross failure, show the gate error body via the standard `title="..."` attribute on the cross — simple browser tooltip, no JS. OK, or do you want a custom tooltip?
43. **Manual-retry button disabled state.** Use the standard `disabled` attribute + greyed-out CSS while the in-flight attempt runs (per spec). The button's `\u21bb` glyph stays visible (just greyed). Confirm.
44. **Delete-confirmation dialog.** Custom HTML modal (`<dialog>` element with `showModal()`), Yes pre-focused, Esc / backdrop / No to cancel. The browser's native `confirm()` is NOT used (spec calls for a custom dialog with Yes pre-focused, and `confirm()` can't pre-focus the affirmative button). OK?
45. **Polling cadence vs tab visibility.** Should reception's `setInterval(fetchData, RECEPTION_REFRESH_INTERVAL_MS)` pause when `document.hidden === true` (Page Visibility API), or keep polling regardless? My default: pause when hidden, resume on visibilitychange — cheap optimization, no spec impact.
46. **Polling pause while popup is open.** Should table polling continue while the result popup is open, or pause until the popup closes? My default: continue (the table behind is still useful to glance at).
47. **Table-update strategy.** On each poll, fully re-render the `<tbody>` from scratch (simple), or diff and reorder rows (smoother but more code)? My default: full re-render — table is bounded to ~10 rows by housekeeper.
48. **Result popup container.** Implement via the native `<dialog>` element (with backdrop-pseudo-element styling), or a hand-rolled `<div class="overlay">` + `<div class="popup">`? `<dialog>` gives `Esc` and backdrop-click handling almost for free.
49. **Plotly figure container sizing.** With `responsive: true`, Plotly resizes to its container. For the multi-figure case (two figures horizontally in `fourier_transform`), use CSS grid with `grid-template-columns: 1fr 1fr` and `min-height: 0` per cell. OK?
50. **3D camera & aspect ratio for the two `Scatter3d` plots.** Spec says "default Plotly 3D camera". For aspect, default Plotly is `aspectmode: "auto"`. Confirm I should not override these.

## 9. Observability fine print

51. **Service startup log entry.** Per spec, includes "service name, version (if available), DB pool size, listen port, log format, log level". `version` — I'll omit it for now (no version file), surfacing only the other fields as `extra={...}` keys. OK?
52. **`logger.exception` traceback in JSON mode.** Stdlib's default `Formatter.format` glues traceback text onto `record.message`. In JSON mode I'll surface it as a dedicated `exc_info: "<traceback string>"` key in the JSON object. OK?
53. **Health-probe handlers are not logged at INFO.** A Kubernetes-style probe hits `/livez` every few seconds and would drown the logs. I'll add an access-log filter that downgrades probe paths to `DEBUG`. OK?
54. **`/metrics` not logged at INFO either.** Same reason. OK?
55. **`prometheus_client.REGISTRY` per process.** Default global registry is fine (single-process services). OK?

## 10. Out-of-scope-confirmations

These are things I expect to *not* do in this iteration; please confirm.

56. **No tests in this pass.** I'm not adding `pytest`, fixtures, or CI. The spec doesn't require them. OK to skip, or do you want a minimal smoke test (e.g. one schema-validation test per job type)?
57. **No linting/formatting config.** I'm not adding `ruff`/`black`/`mypy`/`pyproject.toml`. The spec doesn't require them. OK to skip?
58. **No `.env` file.** Compose defaults are inlined directly in `docker-compose.yml`. The env-anchor refactor is listed in `exercises.md`, so I'll leave the file out for now and let you do that as the practice exercise. OK?
59. **No Prometheus / Grafana containers.** Per `future.md`. Confirm.
60. **No `requeued` status.** Per `future.md`. SIGTERM-cancelled rows finalize with `status='error'` and the spec's exact error message.

---

When you've answered, I'll stop bothering you and start writing code.
