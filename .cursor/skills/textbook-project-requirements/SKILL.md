---
name: textbook-project-requirements
description: Locates the complete specification of textbook-project, which is split across multiple markdown files in the requirements/ folder at the repository root. Use whenever working on this project — answering questions about its services (postgres, migrator, gate, workhorse, housekeeper, reception), its database schema, the pgmq queue, the request lifecycle, job architecture and the validation contract (_shared/schemas/, parse_into, ValidationError), job types (complex_exponent, fourier_transform), the result document format, the popup rendering rules, observability (correlation IDs, LOG_FORMAT, /metrics endpoints), environment variables, docker-compose layout, scaling, or any other requirement of textbook-project.
---

# textbook-project requirements

All authoritative specifications for textbook-project live under the **`requirements/`** folder at the repository root. There is no `REQUIREMENTS.md` in the repo root and no other location holds spec content.

## File map

| File | Purpose |
|---|---|
| `requirements/requirements.md` | Main spec. Entry point. Defines the service list and deployment order, networking and host ports, project layout, database schema, the pgmq queue, the general workflow (submission → validation → enqueue → processing → display), HTTP APIs (reception and gate), result document format, the env-var configuration, and the scaling model. Job-related content (architecture, validation contract, per-job-type specs) is in `jobs.md`. |
| `requirements/jobs.md` | Job architecture (workhorse class interface, `JOB_CLASSES` registry), the validation contract (`_shared/schemas/` dataclasses with `__post_init__` validators, `parse_into` helper, `ValidationError`, gate consumes it synchronously, workhorse re-validates as defense in depth), and the per-job-type specifications for `complex_exponent` and `fourier_transform` (input YAML, computation steps, result figures). |
| `requirements/future.md` | Items deliberately out of scope for the current iteration and tracked separately: direct external access to gate, complex-valued signals for `fourier_transform`, Prometheus + Grafana containers in compose. |
| `requirements/observability.md` | Logging, metrics, and correlation-ID specification. Covers the `X-Correlation-ID` HTTP header and `data.correlation_id` DB column, the `LOG_FORMAT` env var (`json` vs `plain`) with the exact line shape of each, the `/metrics` endpoint on every service (port `5000` inside the container, served by the same aiohttp app), and the minimum per-service metric set. |
| `requirements/exercises.md` | DevOps learning agenda (not part of the spec contract). A list of practice items the developer wants to work through while iterating on the project. Reference it for "what should I try next?", not for "what does the spec say?" |

## How to use this skill

1. **Always start at `requirements/requirements.md`.** It is the entry point and contains a *Cross-references* section pointing to the companion documents.
2. **Follow links one level deep.** If `requirements.md` says "see `jobs.md` for X" or "see `observability.md` for Y", read that document. Do not assume the answer is in `requirements.md` alone.
3. **Treat all four files as the spec.** A statement in `jobs.md` (e.g. the `parse_into` helper) or in `observability.md` (e.g. about `LOG_FORMAT=plain`) is not optional reading just because it lives in a side file — it is part of the contract.
4. **When proposing changes to the spec, decide which file owns the topic** before editing. Job-class interface, validation, and per-type input/output specs belong in `jobs.md`. Logging and metrics decisions belong in `observability.md`. Out-of-scope deferrals belong in `future.md`. Everything else belongs in `requirements.md`. Cross-link rather than duplicate.

## What is NOT in the spec

The spec does not commit to:

* a specific Python package version for `aiohttp`, `asyncpg`, `numpy`, `plotly`, `alembic`, or `prometheus_client` (only `python:3.13-slim-trixie` and `plotly.js v3.5.1` are pinned);
* any UI styling beyond the few specific sizes named in `requirements.md` *General workflow* (50×200 px submit button, 48×48 px row-action icons).

These remain implementation choices for the developer.
