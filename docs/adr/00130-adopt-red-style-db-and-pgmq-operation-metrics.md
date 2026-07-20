---
status: proposed
date: 2026-07-20
decision-makers: project owner
---

# Adopt RED-style DB and pgmq operation metrics across services

## Context and Problem Statement

[ADR-0110](00110-disable-default-prometheus-collectors-and-drop-gate-validation-detail.md) slimmed the Prometheus surface: default collectors are unregistered and `/metrics` shows only project-registered series. That removed generic "is the process struggling?" signals without replacing them with anything application-aware. Database and pgmq interactions — the only IO this system performs — were unobservable: no latency, no error rate, no pool saturation signal.

This branch (`metrics_red`) instruments every DB and pgmq touchpoint with RED-style (Rate, Errors, Duration) metrics, and reshapes workhorse's job counters around task outcomes.

## Decision

1. **Per-service DB operation metrics.** Every DB call site wraps its query in a timing/error pair:
   * `{service}_db_operation_duration_seconds{context,statement,table}` (Histogram)
   * `{service}_db_operation_errors_total{context,statement,table}` (Counter)
   * Implemented in `services/gate/db.py`, `services/workhorse/db.py`, `services/housekeeper/db.py`, `services/reception/handlers.py`. Label discipline: `context` is a short business-operation name (`new_task`, `read_task`, `sweep`, `list_data`, ...), `statement` is the SQL verb (`insert`, `select`, `update`, `delete`), `table` is the target table (`data`). All labels are static at the call site — no unbounded cardinality.
2. **Per-service pgmq operation metrics** (gate and workhorse, the two queue actors):
   * `{service}_pgmq_operation_duration_seconds{context,statement,queue}` / `{service}_pgmq_operation_errors_total{context,statement,queue}`, with `statement` ∈ `send` | `read` | `delete` | `set_vt` and `queue` = `new`.
3. **Pool-acquire metrics with explicit timeout** (gate and reception, the request-driven services):
   * `{service}_db_pool_acquire_duration_seconds` / `{service}_db_pool_acquire_errors_total`
   * `pool.acquire(timeout=1)` — a saturated pool fails fast and increments the error counter instead of queueing requests invisibly.
4. **Small pools to make saturation observable.** `docker-compose.yml` gains a shared `x-pg-pool-environment` anchor setting `PG_POOL_MIN_SIZE=1` / `PG_POOL_MAX_SIZE=2` for all four services (was 1/10 inline per service). Under load, pool contention now surfaces in the acquire metrics rather than being absorbed by oversized pools.
5. **Workhorse task-outcome counters reshaped:**
   * `workhorse_tasks_processed_total{type,outcome}` with `outcome` ∈ `success` | `error` replaces `workhorse_messages_processed_total`. Missing-row / stale-status / abandoned paths count as `outcome="error"` with `type="unknown"` where the type is unavailable.
   * `workhorse_computing_seconds_total` (Counter of busy wall-clock seconds; `rate()` yields per-replica utilization) replaces the `workhorse_in_flight` Gauge.
   * `workhorse_processing_timeouts_total` is dropped — a timeout is just one error cause, now visible as `outcome="error"` plus logs.

**Non-goals:** Distributed tracing; per-query SQL text labels; retry logic on acquire timeout (failure propagates to the caller as before); changing gate submission verdicts or HTTP middleware metrics (governed by ADR-0110); housekeeper sweep semantics (separate ADR).

## Consequences

* Good, because every IO edge (HTTP in, DB, pgmq) now has rate/error/duration visibility using only application-level series, consistent with ADR-0110's slim-surface philosophy
* Good, because pool exhaustion becomes an explicit, alertable signal (`acquire_errors_total`, acquire duration) instead of silent queueing
* Good, because `workhorse_computing_seconds_total` gives utilization via `rate()`, which aggregates correctly across replicas (a 0/1 gauge did not)
* Bad, because the metric wrapper pattern (try / `.time()` / except / `.inc()` / raise) adds ~8 lines of boilerplate per call site; a shared decorator was deliberately deferred
* Bad, because dashboards or queries referencing `workhorse_messages_processed_total`, `workhorse_processing_timeouts_total`, or `workhorse_in_flight` break
* Bad, because `PG_POOL_MAX_SIZE=2` caps DB concurrency per replica; throughput scaling now leans on replica count (`docker-compose.scale.yml`), which is the intended teaching point but a real limit

## Implementation Plan

The code change is already implemented on this branch. Remaining work:

* **Fix mislabeled metrics before acceptance**: `services/reception/handlers.py` `delete_data` labels its DELETE with `context="get_result", statement="select"` — copy-paste error; should be `context="delete_data", statement="delete"`.
* **Affected paths (already changed)**: `services/gate/db.py`, `services/workhorse/db.py`, `services/workhorse/server.py`, `services/housekeeper/db.py`, `services/reception/handlers.py`, `docker-compose.yml`
* **Documentation follow-ups**: update `.cursor/rules/observability.mdc` — add the RED metric families and label vocabulary, record the workhorse counter renames (the "Workhorse/housekeeper domain metrics unchanged from MVP" line is now stale), and note the 1s pool-acquire timeout and 2-connection pool cap
* **Patterns to follow**: new DB/pgmq call sites must wrap the call in the duration histogram and increment the error counter on exception, with static `context`/`statement`/`table|queue` labels
* **Patterns to avoid**: dynamic label values (IDs, SQL text, error messages); re-adding in-flight gauges; per-cause error counters when `outcome="error"` + logs suffice

### Verification

- [ ] Each of gate/workhorse/housekeeper `/metrics` exposes `{service}_db_operation_duration_seconds` (reception exposes it from `handlers.py`); gate and workhorse expose `{service}_pgmq_operation_*`
- [ ] Gate and reception expose `{service}_db_pool_acquire_*` and acquire with `timeout=1`
- [ ] `workhorse_tasks_processed_total{type,outcome}` increments exactly once per handled message; `workhorse_computing_seconds_total` grows while a job runs
- [ ] `grep -rn "workhorse_messages_processed_total\|workhorse_in_flight\|workhorse_processing_timeouts_total" services/` finds nothing
- [ ] `docker-compose.yml` applies `x-pg-pool-environment` (min 1 / max 2) to gate, housekeeper, workhorse, reception
- [ ] Reception `delete_data` labels corrected (`context="delete_data", statement="delete"`)

## Alternatives Considered

* **Shared instrumentation decorator/helper in `project_library`**: Deferred — four services duplicate the wrapper pattern today; centralize when the duplication becomes a maintenance problem. Keeping call sites explicit is easier to read for the educational audience.
* **Keep `workhorse_in_flight` gauge alongside the busy-seconds counter**: Rejected — the counter's `rate()` answers the same question and aggregates across replicas; two overlapping series violate the slim-surface principle.
* **Per-timeout counter (`workhorse_processing_timeouts_total`)**: Rejected — timeout is one error cause among several; cause-level detail belongs in logs, mirroring the ADR-0110 rationale for dropping gate validation-reason labels.

## More Information

* Builds on: [ADR-0110](00110-disable-default-prometheus-collectors-and-drop-gate-validation-detail.md) (slim surface, no default collectors)
* MVP baseline (stale on workhorse metric names): `docs/mvp/requirements/observability.md` *Per-service metric set*
* Revisit if: acquire timeouts fire under normal load (pool cap too aggressive), or the wrapper boilerplate spreads to a fifth service (centralize then)
