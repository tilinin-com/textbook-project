---
status: accepted
date: 2026-07-15
decision-makers: unattributed — retroactive documentation pass
---

# Relocate ruff config and lock dev tooling

## Context and Problem Statement

Ruff config moved from a documented root `pyproject.toml` (no longer exists) to standalone `ruff.toml`, gaining `extend-exclude` (excludes `services/reception/static`, `services/migrator/versions`) and `[lint.isort]` (`known-first-party = ["db", "project_library"]`). A new root `requirements_dev.in`/`.txt` formalizes `pip-tools` + `ruff` as a proper lockfile.

## Decision

Ruff configuration lives in `ruff.toml` (not `pyproject.toml`); dev tooling versions are pinned via `requirements_dev.in`/`.txt` compiled by `pip-tools`.

## Consequences

* Good, because dev tooling versions are now reproducible/lockable like runtime dependencies
* Neutral, because any tool that specifically looks for ruff config in `pyproject.toml` (rather than `ruff.toml`) needs updating — none currently does

## Implementation Plan

* **Affected paths**: `ruff.toml`, `requirements_dev.in`, `requirements_dev.txt`
* **Patterns to follow**: Run `ruff check .` and `ruff format .` from repo root without `--config`; regenerate dev lockfile with `pip-compile requirements_dev.in`
* **Patterns to avoid**: Do not recreate root `pyproject.toml` for ruff — config lives in `ruff.toml`

### Verification

- [ ] `pyproject.toml` does not exist at repo root
- [ ] `ruff check .` picks up `ruff.toml` with no explicit `--config` flag
- [ ] `pip-compile requirements_dev.in` reproduces `requirements_dev.txt`

## Alternatives Considered

* **Root `pyproject.toml` with ruff section (MVP)**: Rejected — standalone `ruff.toml` with expanded rules and excludes is the active config.

## More Information

* MVP baseline: [`docs/mvp/requirements/dependencies.md`](../mvp/requirements/dependencies.md) *Linting and formatting*
