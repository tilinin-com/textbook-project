---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Adopt MVP requirements as ADR baseline

## Context and Problem Statement

`docs/mvp/requirements/` is a point-in-time specification snapshot from when the MVP shipped. The running system has since drifted from it in nine undocumented ways (captured in ADRs 00020–00100). Without an explicit baseline anchor, there is no clear answer to "diff against what" when auditing or implementing changes.

## Decision

Treat `docs/mvp/requirements/*.md` as the immutable ledger baseline. Every subsequent ADR is framed as: baseline said X, active code does Y, because Z. Do not edit MVP requirement files to reflect post-MVP reality — new mandates belong in ADRs.

**Non-goals:** This ADR does not validate or correct the MVP spec itself; it only establishes it as the historical reference point.

## Consequences

* Good, because future drift has a clear diff target and agents know where to look for "what was originally specified."
* Neutral, because `docs/mvp/requirements/` itself stays frozen — living documentation lives in `docs/adr/` and `.cursor/rules/`.

## Implementation Plan

* **Affected paths**: `docs/adr/` (directory + index)
* **Patterns to follow**: Link back to the relevant MVP file when an ADR documents a deviation
* **Patterns to avoid**: Editing `docs/mvp/requirements/` to match current code

### Verification

- [ ] `docs/adr/README.md` exists and links every ADR in this ledger
- [ ] `docs/adr/00010-adopt-mvp-requirements-as-adr-baseline.md` is the only ADR with no prior ADR it revises

## More Information

* Baseline entry point: [`docs/mvp/requirements/requirements.md`](../mvp/requirements/requirements.md)
* All deviation ADRs: 00020 through 00100 in this directory
