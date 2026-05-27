---
name: docker-context-localhost-tcp
description: Mandates that every `docker` CLI invocation in textbook-project uses the `localhost-tcp` Docker context (via the `DOCKER_CONTEXT=localhost-tcp` environment variable or the `--context=localhost-tcp` flag) to avoid touching `/var/run/docker.sock` directly. Applies to every docker subcommand — `docker compose`, `docker build`, `docker run`, `docker exec`, `docker ps`, `docker logs`, `docker inspect`, `docker pull`, `docker volume`, `docker network`, `docker system prune`, etc. Use whenever invoking the docker CLI for any reason while working on this project.
---

# Docker CLI policy: `localhost-tcp` context

textbook-project deliberately avoids touching `/var/run/docker.sock` directly. Every `docker` CLI invocation must go through the `localhost-tcp` Docker context, in one of two equivalent forms:

## Form A — environment variable

```bash
DOCKER_CONTEXT=localhost-tcp docker <args>
```

Convenient when running several `docker` commands back-to-back in the same shell. You may also `export DOCKER_CONTEXT=localhost-tcp` once at the start of a session, after which plain `docker <args>` calls inherit the setting.

## Form B — `--context` flag

```bash
docker --context=localhost-tcp <args>
```

Convenient for one-off, ad-hoc invocations where setting an env var would be overkill.

Either form is acceptable. Pick whichever suits the situation; do not mix them within a single command (e.g. don't pass both — it's redundant and noisy).

## Coverage

The policy applies to **every** `docker` subcommand without exception, including but not limited to:

* `docker compose ...` (every subcommand: `up`, `down`, `build`, `logs`, `exec`, `ps`, `restart`, `pull`, `pause`, `unpause`, `kill`, `rm`, `config`, …)
* `docker build`
* `docker run`
* `docker exec`
* `docker ps`
* `docker logs`
* `docker inspect`
* `docker image | container | volume | network ...`
* `docker pull`, `docker push`, `docker tag`
* `docker system prune`, `docker version`, `docker info`

## What is forbidden

* Invoking `docker` without one of the two forms above.
* Reading from or writing to `/var/run/docker.sock` by any other means (custom Python clients, `curl --unix-socket`, mounting the socket into containers, etc.).

## Quick reference

| Goal | Command |
|---|---|
| Bring the stack up | `DOCKER_CONTEXT=localhost-tcp docker compose up -d` |
| Tail one service's logs | `docker --context=localhost-tcp compose logs -f gate` |
| Inspect a running container | `docker --context=localhost-tcp ps` |
| Rebuild after code changes | `DOCKER_CONTEXT=localhost-tcp docker compose build workhorse` |
| Open a shell in a service | `docker --context=localhost-tcp compose exec gate sh` |
| Wipe everything | `DOCKER_CONTEXT=localhost-tcp docker compose down -v` |
