# Dependencies and packaging

This document inventories the third-party Python packages and JavaScript libraries that each service depends on, plus the in-repo packaging conventions (entrypoint shape, import path of `_shared`, file layout inside each service).

The high-level technology choices (Python 3.13, `aiohttp`, `asyncpg`, Plotly, vendored `plotly.min.js` — no third-party CDNs) are **mandatory** and live in [`requirements.md`](./requirements.md) *Mandatory concepts to follow*. This document specifies the concrete package set per service, version-pinning strategy, and packaging conventions consistent with those mandates.

## Python package set per service

> **TBD.** Pending answers in [`open_questions.md`](./open_questions.md) §1 — version-pinning strategy (`==X.Y.Z` vs `>=X.Y,<X+1`), the per-service initial package list (migrator: `alembic`, `asyncpg`, `psycopg2-binary`; gate: `aiohttp`, `asyncpg`, `pyyaml`, `prometheus_client`; workhorse: `aiohttp`, `asyncpg`, `numpy`, `plotly`, `pyyaml`, `prometheus_client`; housekeeper: `aiohttp`, `asyncpg`, `prometheus_client`; reception: `aiohttp`, `asyncpg`, `prometheus_client`), the `pyyaml` parser choice (`yaml.safe_load`), JSON library choice (stdlib `json` vs `orjson`), and whether to enable `uvloop`.

## JavaScript libraries (reception only)

* **Plotly.js v3.5.1** — the only pinned third-party JavaScript dependency. Vendored at `services/reception/static/plotly.min.js`. No CDN. See [`requirements.md`](./requirements.md) *Mandatory concepts to follow* for the full clause (download source, manual version-bump procedure).

> **TBD.** Pending answer in [`open_questions.md`](./open_questions.md) §8 (#38) — the reception frontend's JS architecture (vanilla ES2022 module, no bundler, no transpiler; Plotly loaded as a classic `<script>` before the module).

## Packaging and import conventions

> **TBD.** Pending answers in [`open_questions.md`](./open_questions.md) §2 — service-internal directory layout (`services/<svc>/app/...`), service entrypoint shape (`python -m app` via `services/<svc>/app/__main__.py`), `_shared` import path (`PYTHONPATH=/app` so `from _shared.schemas import ...` works), and whether the correlation-ID middleware lives in `_shared/log.py` or a dedicated `_shared/correlation.py`.
