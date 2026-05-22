# Agent shell-command plan

This file lists **every** shell command the agent will execute during the MVP
build, smoke test, and teardown. Review it before approving.

## How approval works

* The agent will read this file and execute every non-comment, non-blank line
  inside the bash code fences below, **in order**.
* **Lines starting with `#` are comments** — informational only, never executed.
  Leave or delete them; either way changes nothing.
* **To approve a command**, leave its line as is.
* **To skip a command**, delete its line.
* **To skip an entire phase**, delete every command line in that phase. The
  comment headers can stay; they have no effect.
* Multi-line commands are not used. Every command fits on one line, so partial
  deletion is impossible.

## Permissions: one upfront grant, reused for the whole run

The agent's sandbox is in its own network namespace — its `127.0.0.1` is **not**
the host's `127.0.0.1`. To reach the host's Docker daemon and the host-published
service ports, the agent must share the host's network namespace.

**Operational policy: `full_network` is requested EXACTLY ONCE, at the start of
Phase 2, and reused for every subsequent command without re-prompting.** The
user does not participate interactively per command. Concretely:

* The single `full_network` grant covers every Phase 2–11 invocation: every
  `docker ...` call (build, up, ps, logs, exec, compose down, etc.) and every
  smoke-test `curl http://127.0.0.1:{8000,8080}/...`.
* The grant stays in effect through the mandatory teardown in Phase 10 and the
  optional image cleanup in Phase 11. The agent does **not** re-request it
  between phases, between docker subcommands, or between smoke-test curls.
* `full_network` grants access to the host's network namespace (loopback +
  bridge + physical NICs become visible). It is *less invasive than `all`*:
  filesystem isolation stays in place; only network namespacing is dropped.

### The single exception: Phase 1 runs WITHOUT `full_network`

Phase 1's `curl https://raw.githubusercontent.com/...` is reachable via the
default sandbox proxy and explicitly does **not** require `full_network`. Under
`full_network` the sandbox loses that proxy and falls back to the host's
resolver, which on this machine does **not** resolve
`raw.githubusercontent.com`. So Phase 1 must run first, on the default
(allowlist) sandbox network, *before* the `full_network` grant is requested at
the top of Phase 2.

No permission of any kind is needed for file edits/writes inside the workspace.

No git permissions are requested. Git is explicitly out of scope.

## Host prerequisites (one-time setup, done by you, NOT by the agent)

The agent assumes a Docker context named `localhost-tcp` is already configured
on your host. Verify with:

```bash
docker context ls | grep localhost-tcp
docker --context=localhost-tcp version --format '{{.Server.Version}}'
```

If both succeed, the agent has everything it needs.

## Files created outside this runbook

The agent writes these via file-write tools (no shell), as part of the coding
phase. They are referenced by paths below.

* `samples/valid.yaml` — a well-formed `complex_exponent` submission.
* `samples/malformed.yaml` — broken YAML.
* `samples/unknown_type.yaml` — well-formed YAML, unknown `type:` value.
* `samples/bad_timeout.yaml` — `max_processing_time: -1`.

If you want a smoke test removed, you can also just delete the corresponding
sample file later — the related `curl` will then fail, but nothing else breaks.

---

## Phase 1 — Vendor plotly.min.js

Pulled from the plotly.js v3.5.1 release tag in the official GitHub repo
(`raw.githubusercontent.com` is in the default sandbox allowlist, so no extra
permissions are needed). One-shot; safe to re-run.

```bash
# Fetch plotly.js v3.5.1 from the project's GitHub dist/ directory and vendor it.
curl -fSL -o services/reception/static/plotly.min.js https://raw.githubusercontent.com/plotly/plotly.js/v3.5.1/dist/plotly.min.js
# Sanity-check the file exists and is non-trivial.
test -s services/reception/static/plotly.min.js && wc -c services/reception/static/plotly.min.js
```

---

## Phase 2 — Build all images

First, sanity-check that the Docker daemon is reachable via the `localhost-tcp`
context. If this fails with "Could not connect" or "Forbidden", fix the host
prerequisite (or grant permissions) before continuing.

```bash
# Confirm the daemon is reachable via the localhost-tcp context.
DOCKER_CONTEXT=localhost-tcp docker version --format '{{.Server.Version}}'
```

First build is slow (~3–5 min): the postgres image clones and compiles `pgmq`
v1.11.0 from source. Subsequent runs are cached.

```bash
# Build every service image declared in docker-compose.yml.
DOCKER_CONTEXT=localhost-tcp docker compose build
```

---

## Phase 3 — Bring the stack up

```bash
# Start everything in the background. Migrator runs once and exits 0;
# long-lived services come up only after migrator completes successfully.
DOCKER_CONTEXT=localhost-tcp docker compose up -d
# Show service states. Expected: migrator=exited(0), others=running/healthy.
DOCKER_CONTEXT=localhost-tcp docker compose ps
# Give workhorse and housekeeper a few seconds to settle into their loops.
sleep 5
```

---

## Phase 4 — Smoke test: reception serves the page and statics

```bash
# Reception serves the single-page HTML at /.
curl -fsS -o /dev/null -w "GET /            -> %{http_code}\n" http://localhost:8000/
# Reception serves the vendored plotly.min.js.
curl -fsS -I http://localhost:8000/static/plotly.min.js | head -n1
# /api/data is initially an empty JSON array.
curl -fsS http://localhost:8000/api/data
echo
```

---

## Phase 5 — Smoke test: happy-path submission

```bash
# Submit a valid complex_exponent YAML via the reception entrypoint.
curl -fsS -X PUT -H 'Content-Type: application/x-yaml' --data-binary @samples/valid.yaml http://localhost:8000/api/submit
echo
# Wait for workhorse to process the job (default budget is 60s; this job is tiny).
sleep 8
# Listing should now show one row with status=done.
curl -fsS http://localhost:8000/api/data
echo
# Fetch the result of row id=1; expect a Plotly figure JSON ({"data":[...], "layout":{...}}).
curl -fsS -o /dev/null -w "GET /api/data/1/result -> %{http_code}\n" http://localhost:8000/api/data/1/result
curl -fsS http://localhost:8000/api/data/1/result | head -c 400
echo
```

---

## Phase 6 — Smoke test: direct gate submission (host-published for debugging)

```bash
# Same valid YAML, but submitted to gate directly. Should also succeed and create row id=2.
curl -fsS -X PUT -H 'Content-Type: application/x-yaml' --data-binary @samples/valid.yaml http://localhost:8080/submit
echo
sleep 8
curl -fsS http://localhost:8000/api/data
echo
```

---

## Phase 7 — Smoke test: validation failures (each must return 400)

```bash
# Malformed YAML.
curl -sS -o /dev/null -w "malformed       -> %{http_code}\n" -X PUT -H 'Content-Type: application/x-yaml' --data-binary @samples/malformed.yaml http://localhost:8000/api/submit
# Well-formed YAML with unknown type.
curl -sS -o /dev/null -w "unknown_type    -> %{http_code}\n" -X PUT -H 'Content-Type: application/x-yaml' --data-binary @samples/unknown_type.yaml http://localhost:8000/api/submit
# Negative max_processing_time.
curl -sS -o /dev/null -w "bad_timeout     -> %{http_code}\n" -X PUT -H 'Content-Type: application/x-yaml' --data-binary @samples/bad_timeout.yaml http://localhost:8000/api/submit
```

---

## Phase 8 — Smoke test: missing row → 404

```bash
# Non-existent row id should return 404.
curl -sS -o /dev/null -w "GET /api/data/99999/result -> %{http_code}\n" http://localhost:8000/api/data/99999/result
```

---

## Phase 9 — Inspection (optional; agent runs only if a smoke test failed)

```bash
# Per-service log tails.
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 postgres
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 migrator
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 gate
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 workhorse
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 reception
DOCKER_CONTEXT=localhost-tcp docker compose logs --tail=200 housekeeper
# Raw DB state.
DOCKER_CONTEXT=localhost-tcp docker compose exec -T postgres psql -U app -d textbookproject -c "SELECT id, status, name, type, received_at, processing_start, processing_stop FROM data ORDER BY id;"
# Queue metrics.
DOCKER_CONTEXT=localhost-tcp docker compose exec -T postgres psql -U app -d textbookproject -c "SELECT * FROM pgmq.metrics('new');"
```

---

## Phase 10 — Mandatory teardown

The agent guarantees these run even if earlier phases failed.

```bash
# Stop all containers and remove anonymous + named volumes (drops postgres data).
DOCKER_CONTEXT=localhost-tcp docker compose down -v
# Verify nothing is left.
DOCKER_CONTEXT=localhost-tcp docker compose ps
DOCKER_CONTEXT=localhost-tcp docker volume ls
```

---

## Phase 11 — Optional: also remove locally-built images

Choose this if you want the next `docker compose up` to rebuild everything from
scratch (e.g., to time how long postgres+pgmq compilation takes from a cold cache).

```bash
# Remove the four service images we built locally (postgres, migrator, gate, workhorse, reception, housekeeper).
DOCKER_CONTEXT=localhost-tcp docker compose down --rmi local
```
