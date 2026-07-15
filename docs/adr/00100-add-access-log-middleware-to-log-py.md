---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Add access log middleware to log.py

## Context and Problem Statement

`services/project_library/log.py` now contains `access_log_middleware` plus its `_log_access`/`_route_template`/`PROBE_PATHS` helpers. [`docs/mvp/requirements/dependencies.md`](../mvp/requirements/dependencies.md) explicitly says `log.py` is "purely formatters + filter — no middleware here." All four HTTP services (`gate`, `workhorse`, `housekeeper`, `reception`) import and register it.

## Decision

`access_log_middleware` and its helpers live in `project_library/log.py` alongside the formatters/filter, rather than in a separate `middleware.py`.

**Non-goals:** Splitting into `middleware.py` in this pass — worth doing if either module grows further.

## Consequences

* Good, because every service gets consistent access logging (including the `PROBE_PATHS`-based TRACE demotion for `/livez`/`/readyz`/`/startupz`/`/metrics`) from one shared import, no per-service reimplementation
* Bad, because `log.py` now has two responsibilities (formatting infrastructure + HTTP access logging) that `dependencies.md` explicitly said should stay separate

## Implementation Plan

* **Affected paths**: `services/project_library/log.py` (definition — the entry point for the comment)
* **Consumers**: `services/gate/server.py`, `services/workhorse/server.py`, `services/housekeeper/server.py`, `services/reception/server.py` import it but do not need their own `# ADR-0100` comment per "one comment at the entry point" guidance
* **Patterns to follow**: All HTTP services register `access_log_middleware` from `project_library.log`
* **Patterns to avoid**: Do not duplicate access-log logic in individual services

### Verification

- [ ] `grep -rn "access_log_middleware" services/*/server.py` shows all four services importing from `project_library.log`
- [ ] No service defines its own copy of access-log middleware

## Alternatives Considered

* **Separate `middleware.py` (implied by MVP spec wording)**: Rejected for now — colocation keeps one import path; split if either module grows.

## More Information

* MVP baseline: [`docs/mvp/requirements/dependencies.md`](../mvp/requirements/dependencies.md) and [`docs/mvp/requirements/observability.md`](../mvp/requirements/observability.md)
* Code reference: `# ADR-0100` in `services/project_library/log.py`
