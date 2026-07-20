---
status: proposed
date: 2026-07-20
decision-makers: project owner
---

# Restrict housekeeper sweep to finalized rows with combined age-and-count retention

## Context and Problem Statement

The MVP sweep predicate (`docs/mvp/requirements/workflows.md` *Housekeeper*) deleted rows that were either older than `MAX_DATA_AGE` **or** outside the newest `MAX_DATA_COUNT` rows. Two problems:

1. The count rule ignored row status: an in-flight row (`new` / `processing`, `processing_stop IS NULL`) could be deleted mid-computation the moment enough newer submissions arrived — deleting work the workhorse was actively doing.
2. The OR semantics meant a burst of old-but-within-count rows survived age-based cleanup inconsistently.

## Decision

Rewrite `_SWEEP_SQL` in `services/housekeeper/db.py`:

* Only rows with `processing_stop IS NOT NULL` (finalized: `done` or `error`) are ever eligible for deletion. In-flight rows are untouchable regardless of age or count.
* The keep-set is the newest `MAX_DATA_COUNT` rows (by `received_at DESC`) **among rows finalized within `MAX_DATA_AGE`**. Every other finalized row is deleted — retention now requires being both recent enough *and* within the count budget.

**Non-goals:** Changing the sweep cadence (`DATA_POLL_INTERVAL`), the abandoned-row handling in workhorse (visibility-timeout path), or the env-var vocabulary.

## Consequences

* Good, because the sweep can no longer destroy in-progress work — stuck `processing` rows are the workhorse's abandon logic's responsibility, not housekeeper's
* Good, because retention semantics are simpler to state: "keep at most N finalized rows, none older than AGE"
* Bad, because rows stuck in `new`/`processing` forever (e.g. orphaned by a crashed replica whose message expired without redelivery) are never cleaned by housekeeper; if that leak materializes, a follow-up decision is needed
* Neutral, because the MVP workflows doc still describes the OR predicate — frozen baseline, stale on this point, governed by this ADR

## Implementation Plan

Already implemented in `services/housekeeper/db.py` (`_SWEEP_SQL`, CTE `keep_safe`). Remaining work:

* Update `.cursor/rules/database.mdc` (or the rule owning housekeeper behavior) with the new predicate
* **Patterns to avoid**: adding status values to the delete predicate without revisiting this ADR

### Verification

- [ ] Sweep with rows in `new`/`processing` older than `MAX_DATA_AGE` deletes none of them
- [ ] With `MAX_DATA_COUNT=10` and 15 recently-finalized rows, the 5 oldest finalized rows are deleted
- [ ] A finalized row older than `MAX_DATA_AGE` is deleted even when total row count is below `MAX_DATA_COUNT`

## Alternatives Considered

* **Keep MVP OR-predicate but add a status guard**: Rejected — still leaves the confusing OR retention story; the CTE form states the policy directly.
* **Let housekeeper also reap stale in-flight rows**: Rejected — overlaps with workhorse's visibility-timeout abandon path (`mark_abandoned`); two actors mutating the same rows invites races.

## More Information

* MVP baseline (stale on this point): `docs/mvp/requirements/workflows.md` *Housekeeper* sweep predicate
* Related: workhorse abandoned-row handling in `services/workhorse/server.py` (`_abandon_after_visibility_timeout`)
