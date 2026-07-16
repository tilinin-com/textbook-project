---
status: proposed
date: 2026-07-16
decision-makers: project owner
---

# Disable default Prometheus collectors and drop gate validation-failure detail metrics

## Context and Problem Statement

[`docs/mvp/requirements/observability.md`](../mvp/requirements/observability.md) mandates two things this working tree intentionally leaves behind:

1. **Default collectors** — `prometheus_client` auto-registers `process_*`, `python_*`, and `python_gc_*` collectors. The MVP says they are part of the contract and must not be disabled.
2. **Minimum gate metric set** — besides `gate_submissions_total{type,outcome}`, gate must expose `gate_validation_failures_total{type,reason}` breaking rejected validations down by failing rule.

This project is educational: clarity of the metric surface matters more than exhaustive process/runtime detalization. Invalid submissions are rare in practice; keeping a per-`reason` counter adds Prometheus noise that is not worth listening to. The verdict "invalid" (`outcome=rejected_validation` on `gate_submissions_total`) is enough for metrics; deeper investigation belongs in structured logs (gate already logs `reason` on validation failure).

Separately, gate is gaining reception-style HTTP request counter/histogram middleware (`gate_http_requests_total`, `gate_http_request_duration_seconds`). MVP allows adding metrics; document that addition so agents treat it as part of the active contract rather than a one-off.

## Decision

1. **Unregister default collectors** in every custom HTTP service (`gate`, `reception`, `workhorse`, `housekeeper`): call `REGISTRY.unregister` on `GC_COLLECTOR`, `PLATFORM_COLLECTOR`, and `PROCESS_COLLECTOR` at process start. `/metrics` exposes only project-registered metrics.
2. **Drop `gate_validation_failures_total`.** Keep `gate_submissions_total` with `outcome` ∈ `accepted` | `rejected_validation` | `rejected_unknown_type` | `rejected_malformed` as the sole Prometheus verdict for inbound submissions. Use logs (not Prometheus labels) when a specific validation rule must be diagnosed.
3. **Add gate HTTP middleware metrics** mirroring reception: `gate_http_requests_total{path,method,status}` and `gate_http_request_duration_seconds{path,method}`, skipping `PROBE_PATHS`.

**Non-goals:** Changing access-log middleware ([ADR-0100](00100-add-access-log-middleware-to-log-py.md)); health probe routes; workhorse/housekeeper domain metrics (`workhorse_*`, `housekeeper_*`); CLI, favicon, sample fixtures, or image tags.

## Consequences

* Good, because `/metrics` stays small and readable for learners — app intent is visible without process/GC/platform noise
* Good, because gate submission metrics answer "accepted vs rejected" without a rarely-fired `reason` dimension
* Good, because gate HTTP volume/latency is observable the same way reception already is
* Bad, because operators lose default `process_*` / `python_*` / `python_gc_*` series for "is this process stuck?" without logs or external tooling
* Bad, because dashboards or alerts that assumed `gate_validation_failures_total` must be rewritten (or never built)
* Bad, because agents reading only the MVP observability doc will see contradictory "do not disable" / minimum-metric wording until they consult this ADR and the active `.mdc` rule

## Implementation Plan

* **Affected paths**:
  * `services/gate/server.py`, `services/reception/server.py`, `services/workhorse/server.py`, `services/housekeeper/server.py` — unregister the three default collectors; gate also defines HTTP metrics middleware
  * `services/gate/handlers.py` — remove `VALIDATION_FAILURES` / `gate_validation_failures_total`
  * `services/project_library/schemas/_base.py` — update the `ValidationError` docstring so it no longer claims `reason` feeds `gate_validation_failures_total` (it remains for logs)
  * `.cursor/rules/observability.mdc` — when this ADR is accepted, record the slim-metrics contract as active state (MVP wording is frozen and stale on these points)
* **Dependencies**: none (existing `prometheus_client`)
* **Patterns to follow**: One unregister block per service at module import time (same three collectors); HTTP metrics middleware shaped like reception's (`PROBE_PATHS` skip, route-template `path` labels)
* **Patterns to avoid**: Re-enabling default collectors "for completeness"; re-adding `gate_validation_failures_total`; putting validation `reason` on any Prometheus metric; duplicating access-log middleware (still ADR-0100 / `project_library.log`)

### Verification

- [ ] Each of `gate`, `reception`, `workhorse`, `housekeeper` `server.py` unregisters `GC_COLLECTOR`, `PLATFORM_COLLECTOR`, and `PROCESS_COLLECTOR`
- [ ] `grep -rn gate_validation_failures_total services/` finds no live metric registration or `.inc()` (docstring/comment cleanup in `_base.py` done)
- [ ] `gate_submissions_total` still increments with `outcome=rejected_validation` on validation failure; logs still carry `reason`
- [ ] Gate `/metrics` exposes `gate_http_requests_total` and `gate_http_request_duration_seconds`; probe paths are not labeled series
- [ ] `.cursor/rules/observability.mdc` states default collectors are disabled and validation detail is logs-only (after acceptance / write-drafted pass)

## Alternatives Considered

* **Keep MVP default collectors**: Rejected — educational clarity outweighs exhaustive process/runtime series; the noise is not worth the rare diagnostic win.
* **Keep `gate_validation_failures_total` alongside `gate_submissions_total`**: Rejected — invalid format is rare; per-`reason` cardinality is overhead; logs already carry `reason` for investigation.
* **Centralize unregister in `project_library/metrics.py`**: Deferred — current change matches the per-service unregister already in the working tree; centralize later if duplication becomes a maintenance issue (would not change the decision itself).

## More Information

* MVP baseline (stale on these points): [`docs/mvp/requirements/observability.md`](../mvp/requirements/observability.md) — *Default collectors* and *Per-service metric set* / gate
* Related: [ADR-0100](00100-add-access-log-middleware-to-log-py.md) (shared access logging; unchanged)
* Revisit if: production ops need process/GC series without logs, or validation-reason rates become a frequent alert signal
