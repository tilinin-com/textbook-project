---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Ship reception with single upload attempt

## Context and Problem Statement

`services/reception/static/app.js` sets `AUTO_ATTEMPTS = 1`. The spec'd 3-attempt cycle (1 initial + 2 automatic retries, 3000ms apart, per [`docs/mvp/requirements/workflows.md`](../mvp/requirements/workflows.md)) no longer runs automatically; `uploadWithRetries` still contains the retry-loop machinery, it just never loops. The manual-retry button (`manualRetry`) still works as documented.

## Decision

Ship with `AUTO_ATTEMPTS = 1` (no automatic retries); rely on the manual-retry button for transient (5xx/network) failures.

**Non-goals:** Removing the dead retry-loop code — it is left in place to make re-enabling trivial.

## Consequences

* Bad, because a user who submits a large batch during a transient blip sees failures they must manually retry one-by-one, rather than failures self-healing
* Neutral, because the retry-loop code path (`RETRY_DELAY_MS`, the `attempt < AUTO_ATTEMPTS` branch) is dead code at `AUTO_ATTEMPTS = 1` but remains for easy re-enablement

## Implementation Plan

* **Affected paths**: `services/reception/static/app.js` only
* **Patterns to follow**: Keep `manualRetry` and `uploadWithRetries` intact; change only `AUTO_ATTEMPTS` to re-enable auto-retry
* **Patterns to avoid**: Do not remove retry machinery while `AUTO_ATTEMPTS = 1` — intentional dead code

### Verification

- [ ] `grep -n "AUTO_ATTEMPTS" services/reception/static/app.js` shows the constant set to `1`
- [ ] Manually triggering a 5xx from gate and clicking the retry arrow succeeds

## Alternatives Considered

* **MVP 3-attempt auto-retry**: Rejected at ship time — product decision to reduce automatic retry noise; manual retry retained.

## More Information

* MVP baseline: [`docs/mvp/requirements/workflows.md`](../mvp/requirements/workflows.md) *Browser: submission UI*
