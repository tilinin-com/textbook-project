# Configuration

All configuration is consumed from environment variables. Every service reads the env vars at startup, logs the resolved values (see [`observability.md`](./observability.md) *What every service logs at minimum*), and then uses them for the lifetime of the process — there is no runtime reconfiguration.

## Shared across services

| Variable | Default | Consumed by | Meaning |
|---|---|---|---|
| `PG_DSN` | `postgresql://app:app@postgres:5432/textbookproject` | migrator, gate, workhorse, housekeeper, reception | Postgres connection string |
| `GATE_URL` | `http://gate:5000` | reception | Base URL used by reception to proxy `PUT /api/submit` to gate |
| `HTTP_LISTEN_PORT` | `5000` | gate, workhorse, housekeeper, reception | TCP port each custom service binds for its aiohttp app. Uniform across all four services in code; the developer's `docker-compose.yml` maps host ports `8000..8003` onto this single container port (see [`requirements.md`](./requirements.md) *Networking and host exposure*). |
| `LOG_FORMAT` | `json` | gate, workhorse, housekeeper, reception | One of `json` or `plain`. Controls stdout log formatting. See [`observability.md`](./observability.md). |
| `LOG_LEVEL` | `INFO` | gate, workhorse, housekeeper, reception | Python logging level name. One of `TRACE`, `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. `TRACE` is a project-defined custom level (numeric `5`, below `DEBUG`) used for high-frequency probe/`/metrics` access logs — see [`observability.md`](./observability.md) *Custom `TRACE` level*. |
| `CLIENT_MAX_BODY_SIZE` | `16777216` (16 MiB) | gate, reception | Upper bound on inbound HTTP request body size. Wired into `web.Application(client_max_size=int(os.environ.get("CLIENT_MAX_BODY_SIZE", 16 * 1024 * 1024)))` in both services so reception does not 413 before gate sees the request — operators bumping the limit change the value once at the compose level and both services pick it up. Exceeding the limit produces a JSON 413 response `{"error": "request body exceeds <N> bytes"}` (overriding aiohttp's default plain-text 413), implemented via a small middleware on both services that catches `web.HTTPRequestEntityTooLarge` and rewrites the response body and `Content-Type`. |
| `PG_POOL_MIN_SIZE` | `1` | gate, workhorse, housekeeper, reception | Minimum number of connections kept open in each service's asyncpg pool. |
| `PG_POOL_MAX_SIZE` | `10` | gate, workhorse, housekeeper, reception | Upper bound on concurrent connections per service instance. Conservative on purpose — workhorse and housekeeper never need more than 1-2 simultaneous connections, and gate/reception's natural concurrency on a dev laptop stays well under 10. Bump in `docker-compose.yml` per service to load-test gate without touching code. The resolved `min / max` values are included in each service's startup log line (see [`observability.md`](./observability.md) *What every service logs at minimum*). |

## Migrator

| Variable | Default | Meaning |
|---|---|---|
| `MIGRATION_RETRY_INTERVAL` | `10` (seconds) | Sleep duration between retry attempts when `alembic upgrade head` fails to connect to postgres or fails mid-execution. Constant interval; **no** exponential back-off (deliberately uniform so the developer can model whatever infrastructure circumstance is interesting without the back-off curve hiding behavior). |
| `MIGRATION_RETRIES_COUNT` | `5` | Maximum number of attempts. Default total budget is `MIGRATION_RETRIES_COUNT × MIGRATION_RETRY_INTERVAL = 50 s` — well over the few hundred ms postgres + the `01_pgmq.sql` init script need on a cold boot, well under any reasonable `docker compose up` watchdog. After the Nth failure the process exits non-zero, letting compose's `restart: on-failure` (or operator intervention) take over. |

Retry triggers: any `asyncpg`/Alembic driver error during connection or during `alembic upgrade head` execution, including the specific `UndefinedObject` ("pgmq extension does not exist") that surfaces if postgres' healthcheck flips green before the init script finishes installing the extension. Each retry logs at `WARNING` with the attempt number and the underlying error class+message; the final failure logs at `CRITICAL` before the non-zero exit.

## Workhorse

| Variable | Default | Meaning |
|---|---|---|
| `WORKHORSE_POLL_INTERVAL` | `3` (seconds) | Sleep duration between `pgmq.read` calls **only when the previous call returned zero messages**. When messages are flowing, workhorse never sleeps between reads. |
| `WORKHORSE_DEFAULT_PROCESSING_TIMEOUT` | `60` (seconds) | Per-job processing-time budget used when the submitted YAML does not specify `max_processing_time`. |
| `WORKHORSE_VT_MARGIN` | `10` (seconds) | Headroom added to the pgmq visibility timeout on top of the effective processing budget (`vt = effective_timeout + WORKHORSE_VT_MARGIN`). It is the window between `asyncio.wait_for` raising `TimeoutError` and pgmq considering the message abandoned, during which the workhorse writes the timeout error to the DB and acknowledges the message. Make it bigger if your DB writes get slow under load; do not make it smaller. |

Workhorse always reads one message per call (batch size hardcoded to `1`). Concurrency is achieved by running multiple workhorse replicas; pgmq's `SKIP LOCKED` semantics guarantee that each message is delivered to at most one consumer at a time.

## Housekeeper

| Variable | Default | Meaning |
|---|---|---|
| `MAX_DATA_AGE` | `3600` (seconds) | Rows whose `processing_stop` is older than this become eligible for deletion. |
| `MAX_DATA_COUNT` | `10` | The N rows with the latest `received_at` are always retained, even if older than `MAX_DATA_AGE`. |
| `DATA_POLL_INTERVAL` | `300` (seconds) | Interval between housekeeping sweeps. |

## Reception

| Variable | Default | Meaning |
|---|---|---|
| `RECEPTION_REFRESH_INTERVAL_MS` | `3000` | Injected into the served HTML; the frontend polls `GET /api/data` at this interval. |
