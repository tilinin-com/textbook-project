---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Publish images to private registry

## Context and Problem Statement

Every service `image:` in `docker-compose.yml` now points at `docker.h.tilinin.com:5000/textbook-project/<service>:<N>` with a hand-incremented tag (e.g. `gate:1`, `migrator:3`, `swiss-army-knife:5`), undocumented in MVP, which assumed a registry-less `docker compose up --build`. The same registry/tag convention is mirrored in `deployment/values/dev/*.yaml` (Helm chart values).

## Decision

All custom-service images are pushed to and pulled from a private registry with a manually incremented per-service integer tag, in the compose path.

**Scope note:** `deployment/charts/`/`deployment/values/` (Helm) is a distinct, separately-documented layer ([`deployment/README.md`](../../deployment/README.md)) not covered by [`docs/mvp/requirements/deployment.md`](../mvp/requirements/deployment.md). This ADR documents the compose-level convention only and cross-references the Helm mirror without claiming to govern it — a follow-up ADR should own the Helm-side convention explicitly if the two drift.

## Consequences

* Bad, because there is no automated tag-bump/CI step described anywhere — tags must be hand-incremented and kept in sync between `docker-compose.yml` and the corresponding `deployment/values/dev/*.yaml` file
* Neutral, because `docker compose up --build` still works standalone (`build:` + `image:` together, so a local build still tags and can push)

## Implementation Plan

* **Affected paths**: `docker-compose.yml` (all `services.*.image` keys)
* **Patterns to follow**: Image names follow `docker.h.tilinin.com:5000/textbook-project/<service>:<integer-tag>`
* **Patterns to avoid**: Do not assume MVP's registry-less local-only workflow without checking compose `image:` keys

### Verification

- [ ] Every `services.*.image` in `docker-compose.yml` matches `docker\.h\.tilinin\.com:5000/textbook-project/.+:\d+`

## Alternatives Considered

* **MVP local-only `docker compose up --build`**: Rejected because deployment now requires reproducible versioned images from a private registry.

## More Information

* Helm mirror: `deployment/values/dev/*.yaml` — not governed by this ADR beyond cross-reference
* Follow-up: dedicated ADR for Helm tag-bump workflow if compose and Helm tags drift
