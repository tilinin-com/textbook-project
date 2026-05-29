# Future work

Items deliberately out of scope for the current iteration but worth keeping on the radar.

## Direct external access to gate

Currently gate is fronted by reception: the browser only ever talks to reception, which proxies `PUT /api/submit` to gate's `PUT /submit` internally. A future iteration may expose gate as a directly-callable API to a broader set of clients — browsers (the existing reception-bypass scenario), other machine clients (third-party scripts, CI pipelines, sibling services), or both.

Most of the cross-service plumbing is already in place: gate's correlation-ID middleware accepts an inbound `X-Correlation-ID` header if present and mints its own UUID if absent (see `observability.md`), so external callers can either propagate their own correlation ID or rely on gate to assign one. What still needs to be designed:

* **CORS** — gate currently has no `Access-Control-Allow-*` policy. Direct browser-to-gate calls require an explicit allowlist.
* **Authentication / authorization** — gate is currently unauthenticated. Fine for a closed playground; not acceptable for public exposure.
* **Rate limiting / abuse protection** — currently absent at every layer. Necessary once an untrusted client can reach gate directly.
* **Reception's role** — does reception remain in front of gate (as a static-page host and UI BFF), or does it become optional, or is it retired?

This item generalizes what was previously titled *Direct browser-to-gate path*. See `requirements.md` *Networking and host exposure* for the current arrangement.

## Complex-valued signals for `fourier_transform`

The `fourier_transform` job currently accepts only real-valued samples in `signal` (list of plain YAML numbers). A future iteration should add support for complex input (list of `"a+bj"` strings, parsed the same way as `complex_exponent`'s `shift` field).

Most of the machinery is already in place: workhorse uses `np.fft.fft` (full two-sided spectrum), `np.fft.fftshift`, and `/N` normalization — all of which generalize unchanged to complex input. The diff is concentrated in input handling:

* allow complex elements in the YAML schema and validator (mirror `complex_exponent`'s `shift` field syntax: bare YAML number = real part with imaginary 0, quoted `"a+bj"` string = full complex);
* parse `signal` into a complex-typed NumPy array when any element is complex;
* relax the existing rule "elements must be finite real numbers" to "elements must be finite (real or complex)";
* the 3D plot continues to work as-is — the conjugate-symmetry property no longer holds for complex input, so the helix loses its mirror structure across `f = 0`, but the underlying `(f, Re(X(f)), Im(X(f)))` parameterization is unchanged.

## Real liveness / readiness / startup checks

The current iteration's `/livez`, `/readyz`, and `/startupz` endpoints (see [`observability.md`](./observability.md) *Health probes*) all return `200 OK` unconditionally. They satisfy compose's `healthcheck:` contract and document the Kubernetes-style naming convention, but they don't actually probe anything useful.

A future iteration should replace the placeholder bodies with the real semantics described in the *Health probes* table:

* `/livez` stays trivial — if it ever fails, the orchestrator should restart the container.
* `/readyz` checks the DB pool is acquired and a `SELECT 1` succeeds within a short timeout; returns `503` when not ready so a load balancer drains the instance.
* `/startupz` returns `200` only after the service has finished its one-shot bootstrap (DB pool created, initial pgmq peek for workhorse/housekeeper, etc.); Kubernetes uses this to delay liveness/readiness until startup is done.

This is tracked here because the placeholders are sufficient for the current docker-compose deployment but become limiting the moment a real orchestrator (Kubernetes) consumes them.

## Workhorse-shutdown re-queueing

When workhorse interrupts an in-flight job because of `SIGTERM` (the current behavior — see [`workflows.md`](./workflows.md) *Workhorse*, "Graceful shutdown" — writes `result.error = "interrupted by worker shutdown"` and `status='error'`), the row would more honestly be marked `status='requeued'`: the job did not finish, but the data is still valid and a future worker should re-attempt the computation.

Implementation sketch:

* introduce a new `status` value `requeued`;
* on SIGTERM-cancel, set `status='requeued'`, reset `processing_start` and `processing_stop` to `NULL`, and `pgmq.send('new', to_jsonb(<id>))` to re-enqueue the original `data.id`;
* housekeeper ignores `requeued` rows (same rule as `new` and `processing` — `processing_stop IS NULL`);
* reception's table renders `requeued` like `processing` (no "delete" control, no "view result" control).

The deletion-on-replicas-disagreement edge cases (two workers seeing the row at once during a rolling shutdown, or a user clicking "delete" on a row that has just been re-enqueued) need spelling out before this lands.

## Prometheus and Grafana containers in compose

The current iteration takes observability *posture (c)* (see `observability.md`): every custom service exposes a `GET /metrics` endpoint, every metric increment is wired up in code, but no scraper or visualizer runs inside the compose stack. To inspect a metric the developer manually `curl`s `http://localhost:80NN/metrics`.

A future iteration should add two new compose services:

* **prometheus** — based on `prom/prometheus:latest`. Scrapes `/metrics` from every custom service on a 15-second interval. Configuration lives at `services/prometheus/prometheus.yml`; the scrape targets are addressed by docker-network service names (`gate:5000`, `workhorse:5000`, `housekeeper:5000`, `reception:5000`) so scaling-induced replica multiplicity is handled by Docker's embedded DNS. Web UI host-published on `9090:9090`.
* **grafana** — based on `grafana/grafana:latest`. Pre-provisioned data source pointing to `prometheus:9090`. A starter dashboard for each custom service (`gate`, `workhorse`, `housekeeper`, `reception`) is checked in under `services/grafana/dashboards/` and auto-loaded at boot. Web UI host-published on `3000:3000`. Default admin credentials `admin:admin` for local dev, with a warning to change for any non-dev deployment.

These additions are **pure compose-file changes** — no application-code changes are required, because the `/metrics` endpoints already exist and the metric set is already wired. The reason for deferring is the project's "lightweight" mandate (see *Mandatory concepts to follow*): two additional containers, two additional ports on the host, and two additional Dockerfile/config directories are a meaningful weight for a developer who only wants to play with the core five services. They are added once the developer actually wants graphs.

## Evaluate introduction of `uvloop`

The current iteration uses Python's stdlib asyncio event loop in all four async services (gate, workhorse, housekeeper, reception). [`uvloop`](https://github.com/MagicStack/uvloop) is a Cython-based drop-in replacement backed by `libuv` that typically delivers 2–4× higher event-loop throughput on the same code. Adoption is a one-line change at process startup (`asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())`) plus adding `uvloop` to each async service's `requirements.in`; no application code needs to be rewritten.

Deferred because:

* the project's traffic profile is low (one browser client, occasional submissions) and the slow path is numpy/plotly compute inside workhorse, not event-loop overhead, so the performance gain would be invisible;
* `uvloop` adds a small fixed RSS cost per process (~1–3 MB) and has a known buffer-retention asymmetry vs stdlib ([uvloop#548](https://github.com/MagicStack/uvloop/issues/548)) — RSS stays elevated after disconnects until glibc returns pages to the OS — which is academically interesting in a learning project but not worth the extra surface area right now;
* the swap is reversible at any time.

Worth reevaluating if any of: (a) one of the async services becomes measurably event-loop-bound under load, (b) reception starts handling many concurrent SSE/WebSocket connections, or (c) the project's "lightweight" mandate is relaxed.

## Reception frontend polish

A cluster of small, deferred UI improvements (MVP ships the simpler behavior described in [`workflows.md`](./workflows.md)):

* **Theme-aware Plotly figures.** The page has light/dark themes (see [`workflows.md`](./workflows.md) *Browser: theming*), but the Plotly figures themselves do not yet follow the active theme. A future iteration matches each figure's `paper_bgcolor` / `plot_bgcolor` and trace colours to the active light/dark theme.
* **Surface the `correlation_id` on upload failure.** When a file fails to upload, give the user a way to see its `correlation_id` so they can quote it in a support report (MVP only shows the gate error reason via the cross's `title` tooltip).
* **Pause `/api/data` polling when it serves no purpose.** Stop polling when `document.hidden === true` (Page Visibility API) and/or when a popup or modal is covering the data-table area; resume on `visibilitychange` / close. MVP polls unconditionally.
* **Diff-and-reorder table rendering.** Instead of fully re-rendering `<tbody>` on every poll, diff and reorder rows for smoother updates.
* **Raise static-asset cache TTL.** Reception currently sends `Cache-Control: public, max-age=3600` (1 hour) on `GET /static/*`. Revisit whether a longer TTL (or `immutable`) makes sense for the vendored, rarely-changing assets.

## Smarter health-probe logging

The current iteration logs successful probe (`/livez`, `/readyz`, `/startupz`) and `/metrics` responses at `TRACE` and always returns `200` (see [`observability.md`](./observability.md)). Once the probes do real work (see *Real liveness / readiness / startup checks* above), non-`200` probe responses and errors serving them should be promoted to `WARNING` / `ERROR` as appropriate, rather than staying at `TRACE`.

## Testing and CI

No automated tests or CI run in the current iteration (see [`dependencies.md`](./dependencies.md) and the project's MVP scope). Deferred:

* **Jenkinsfiles** for all microservices (build/lint/package pipelines).
* **Unit tests** — schema validations, data-processing (`compute()` math) per job type, and housekeeper database cleanups.
* **Integration tests** using **Playwright** for full user-experience tests driven through reception's UI.
