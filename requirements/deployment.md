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

> **TBD.** Pending answers in [`open_questions.md`](./open_questions.md) §3 — `restart:` policy per service, `depends_on:` conditions, postgres healthcheck `interval` / `timeout` / `retries` / `start_period`, `docker-compose.scale.yml` additional overrides (if any).

## Dockerfile conventions

> **TBD.** Pending answers in [`open_questions.md`](./open_questions.md) §3 (non-root user) and the build-context rule already established in [`requirements.md`](./requirements.md) *Project layout* (repository root as Docker build context so each Dockerfile can `COPY services/_shared/ /app/_shared/` alongside its own source).
