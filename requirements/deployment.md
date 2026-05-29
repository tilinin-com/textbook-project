# Deployment

This document specifies how textbook-project is deployed via docker-compose: replication policy per service, the two-file compose layout that lets `workhorse` be scaled beyond a single host-published replica, compose-service settings (restart, depends_on, healthchecks), and per-image Dockerfile conventions.

## Per-service replication policy

Horizontal scaling is the only supported concurrency model:

* **workhorse**: increase replicas to consume the queue faster.
* **gate**: increase replicas behind any TCP load balancer.
* **reception**: increase replicas behind any TCP load balancer.
* **housekeeper**: run exactly one replica.
* **migrator**: runs once per `docker compose up`, not scaled.

## Compose layout

**Host-port publishing under scaling.** Because every custom service binds the same container port (`HTTP_LISTEN_PORT=5000`) and `docker-compose.yml` maps that to a single host port per service, `docker compose up --scale workhorse=N` errors out by default — Docker refuses to publish the same host port for multiple replicas. The project handles this with a two-file compose layout:

* **`docker-compose.yml`** — the default file. `workhorse` declares `ports: ["8003:5000"]` and is implicitly single-replica. `docker compose up` works out of the box; replica #1 is host-reachable on 8003 for ad-hoc `curl http://localhost:8003/metrics`. This is the case the [`requirements.md`](./requirements.md) *Networking and host exposure* table describes.
* **`docker-compose.scale.yml`** — opt-in overlay. Overrides workhorse's `ports:` to an empty list (`ports: []`) so the service has no host-published port and can scale to N:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.scale.yml up --scale workhorse=N
  ```

  Under this overlay, no workhorse replica is host-reachable from the developer's machine; all replicas remain reachable inside the compose network via service-name DNS (load-balanced by Docker's embedded resolver round-robin). A future Prometheus container would scrape them on the internal network without caring about host publishing.

Production deployments would either drop the host publishing entirely or sit a real load balancer in front; the overlay approach exists specifically so the *default* developer experience (`docker compose up`) is the simplest possible, while scaling remains a documented one-flag operation.

## Compose service settings

### `restart:` policy

| Service | Policy | Rationale |
|---|---|---|
| `postgres`, `reception`, `gate`, `workhorse`, `housekeeper` | `unless-stopped` | Long-running services restart on crash but stay down after a deliberate `docker compose stop`. |
| `migrator` | `on-failure` | The migrator's own retry loop (`MIGRATION_RETRIES_COUNT × MIGRATION_RETRY_INTERVAL`) is the *first* line of defense; compose restart is the *second*. A clean exit 0 must not be restarted. |

### `depends_on:` conditions

* `migrator` depends on `postgres` with `condition: service_healthy`.
* `gate`, `workhorse`, `housekeeper`, `reception` depend on `migrator` with `condition: service_completed_successfully`, **and** on `postgres` with `condition: service_healthy`.
* `reception` additionally depends on `gate` with `condition: service_healthy` (reception is the proxy in front of gate).

### Healthchecks

* **postgres** — `pg_isready -U app -d textbookproject` (see [`requirements.md`](./requirements.md) *Service inventory*), with `interval: 5s`, `timeout: 3s`, `retries: 10`, `start_period: 5s`.
* **Custom services** (gate, workhorse, housekeeper, reception) — hit `GET /livez`; the exact `healthcheck:` block is specified in [`observability.md`](./observability.md) *Health probes*.

### `docker-compose.scale.yml` overlay

The overlay's **only** change is to override `workhorse.ports` to `[]` (see *Compose layout* above). It does not bump `PG_POOL_MAX_SIZE`, drop `container_name`, or alter anything else.

### Workhorse graceful shutdown

The `workhorse` service explicitly declares `stop_signal: SIGTERM` and `stop_grace_period: 20s` (see [`workflows.md`](./workflows.md) *Workhorse → Graceful shutdown*). The other custom services leave the Docker defaults implicit.

## Dockerfile conventions

* **Build context** is the repository root for every image. Each custom-service Dockerfile copies its own source to `/app` (`COPY services/<svc> /app`) and the shared library to `/app/project_library` (`COPY services/project_library /app/project_library`), sets `WORKDIR /app`, and launches with `CMD ["python", "/app"]`. See [`requirements.md`](./requirements.md) *Project layout* and [`dependencies.md`](./dependencies.md) *Packaging and import conventions*.
* **Base image** for every custom service is `python:3.13-slim-trixie` (see [`requirements.md`](./requirements.md) *Mandatory concepts to follow*).
* **Dependency install** uses only the per-service lockfile (`pip install -r requirements.txt`); see [`dependencies.md`](./dependencies.md) *Version-pinning strategy*.
* **User.** Images run as **root** — no `USER appuser` is added in this iteration (deliberate simplification for a learning project).
