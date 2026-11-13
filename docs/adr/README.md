# Architecture Decision Records (ADR)

Architecture Decision Records capture important decisions made after the MVP baseline shipped. They document how the running system diverges from the frozen spec in `docs/mvp/requirements/`.

## Conventions

- Directory: `docs/adr/`
- Naming: `NNNN-present-tense-imperative-verb-phrase.md` (step-10 numbering)
- Status values: `proposed`, `accepted`, `rejected`, `deprecated`, `superseded`
- Baseline: [`docs/mvp/requirements/`](../mvp/requirements/) is immutable — new mandates go here in ADRs, not in MVP edits

## Workflow

- Read relevant ADRs before implementing changes that touch architecture.
- New decisions: create as `proposed`, iterate, then mark `accepted`.
- Superseded decisions: create a new ADR and link both ways.

## ADRs

- [Adopt MVP requirements as ADR baseline](00010-adopt-mvp-requirements-as-adr-baseline.md) (accepted, 2026-07-15)
- [Vendor pgmq as raw SQL, not extension](00020-vendor-pgmq-as-raw-sql-not-extension.md) (accepted, 2026-07-15)
- [Bootstrap Postgres role via swiss-army-knife](00030-bootstrap-postgres-role-via-swiss-army-knife.md) (accepted, 2026-07-15)
- [Assemble PG DSN from discrete env vars](00040-assemble-pg-dsn-from-discrete-env-vars.md) (accepted, 2026-07-15)
- [Store data columns as bytea with orjson](00050-store-data-columns-as-bytea-with-orjson.md) (accepted, 2026-07-15)
- [Accept workhorse yield/GIL asymmetry](00060-accept-workhorse-yield-gil-asymmetry.md) (superseded by ADR-0120, 2026-07-20)
- [Ship reception with single upload attempt](00070-ship-reception-with-single-upload-attempt.md) (accepted, 2026-07-15)
- [Publish images to private registry](00080-publish-images-to-private-registry.md) (accepted, 2026-07-15)
- [Relocate ruff config and lock dev tooling](00090-relocate-ruff-config-and-lock-dev-tooling.md) (accepted, 2026-07-15)
- [Add access log middleware to log.py](00100-add-access-log-middleware-to-log-py.md) (accepted, 2026-07-15)
- [Disable default Prometheus collectors and drop gate validation-failure detail metrics](00110-disable-default-prometheus-collectors-and-drop-gate-validation-detail.md) (proposed, 2026-07-16)
- [Replace workhorse numpy/plotly stack with chunked pure-Python DFT](00120-replace-workhorse-numpy-plotly-with-chunked-pure-python-dft.md) (proposed, 2026-07-20; supersedes ADR-0060)
- [Adopt RED-style DB and pgmq operation metrics across services](00130-adopt-red-style-db-and-pgmq-operation-metrics.md) (proposed, 2026-07-20)
- [Restrict housekeeper sweep to finalized rows with combined age-and-count retention](00140-restrict-housekeeper-sweep-to-finalized-rows.md) (proposed, 2026-07-20)
- [Append optional Amazon RDS TLS parameters to the computed PG_DSN](00150-append-optional-amazon-rds-tls-parameters-to-the-computed-pg-dsn.md) (proposed, 2026-11-12; extends ADR-0040)
