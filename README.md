# textbook-project

A classic, deliberately-iconic microservices playground for infrastructure learning (docker-compose, Kubernetes, Prometheus, Grafana, AWS). It evaluates textbook math operations (a complex exponent, a Fourier transform) and plots the results with Plotly.

## Screenshot
![Fourier transform](./screenshot_fourier_transform.png)
The authoritative specification for MVP lives in [`docs/mvp/requirements/`](./docs/mvp/requirements/) — start at [`docs/mvp/requirements/requirements.md`](./docs/mvp/requirements/requirements.md).

Post-MVP architecture decision records (ADRs) listed in [`docs/adr/README.md`](./docs/adr/README.md).

## Services

In mandatory deployment order:
`postgres` -> `migrator` -> `housekeeper` -> `workhorse` -> `gate` -> `reception`.

## Running

```bash
# default single-replica stack; reception UI on http://localhost:8000
docker compose up --build

# scale workhorse (drops workhorse host-port publishing)
docker compose -f docker-compose.yml -f docker-compose.scale.yml up --build --scale workhorse=3
```

Host ports: reception `8000`, gate `8001`, housekeeper `8002`, workhorse `8003`,
postgres `5432` (all map to container port `5000` for the custom services).

## Dependencies and lockfiles

Each service (and `services/project_library`) declares direct dependencies in a
`requirements.in` with loose `>=X.Y,<X+1` ranges. The fully-pinned `requirements.txt`
lockfile is generated with [`pip-tools`](https://github.com/jazzband/pip-tools) and is
what each Dockerfile installs. To regenerate a lockfile after editing a `.in`:

```bash
pip install pip-tools
# from the service directory (so the -r ../project_library/requirements.in include doesn't fail):
cd services/<service>
pip-compile --output-file=requirements.txt requirements.in
```

`services/project_library/requirements.in` is never compiled standalone — each service
includes it via `-r ../project_library/requirements.in`, so the per-service lockfile
resolves the full graph in one place.

## Linting

```bash
pip install ruff
ruff check .
```

Autoformat, optionally
```bash
ruff format .
```
