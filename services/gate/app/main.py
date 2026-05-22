"""Gate HTTP API. PUT /submit accepts a raw YAML body, validates it, and in a
single DB transaction inserts a `data` row and enqueues its id onto the pgmq
'new' queue."""

from __future__ import annotations

import json
import logging

from aiohttp import web

from _shared.db import make_pool
from _shared.env import getenv_str
from _shared.schema import parse_submission
from _shared.yaml_io import ValidationError, parse_yaml_bytes

log = logging.getLogger("gate")


INSERT_SQL = (
    "INSERT INTO data (input, name, type, status) "
    "VALUES ($1, $2, $3, 'new') RETURNING id"
)
ENQUEUE_SQL = "SELECT pgmq.send('new', to_jsonb($1::bigint))"


async def submit(request: web.Request) -> web.Response:
    body = await request.read()
    try:
        doc = parse_yaml_bytes(body)
        params = parse_submission(doc)
    except ValidationError as exc:
        return web.json_response({"error": str(exc)}, status=400)

    minified = json.dumps(doc, separators=(",", ":"), default=str)

    pool = request.app["pool"]
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    INSERT_SQL, minified, params["name"], params["type"]
                )
                await conn.execute(ENQUEUE_SQL, row["id"])
    except Exception:
        log.exception("submit: DB insert/enqueue failed")
        return web.json_response({"error": "internal error"}, status=500)

    return web.json_response({"id": row["id"]}, status=201)


async def health(_: web.Request) -> web.Response:
    return web.json_response({"ok": True})


async def _on_startup(app: web.Application) -> None:
    dsn = getenv_str("PG_DSN", "postgresql://app:app@postgres:5432/textbookproject")
    app["pool"] = await make_pool(dsn, max_size=8)
    log.info("gate ready")


async def _on_cleanup(app: web.Application) -> None:
    pool = app.get("pool")
    if pool is not None:
        await pool.close()


def make_app() -> web.Application:
    app = web.Application(client_max_size=1024 * 1024)
    app.router.add_put("/submit", submit)
    app.router.add_get("/health", health)
    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    web.run_app(make_app(), host="0.0.0.0", port=8080, access_log=None)


if __name__ == "__main__":
    main()
