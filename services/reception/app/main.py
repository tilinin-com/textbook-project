"""Reception: human-facing aiohttp service.

Serves the single-page HTML, vendored static assets, and a small JSON API
backed by direct SELECTs on the `data` table. Forwards browser submissions
to gate's PUT /submit verbatim.
"""

from __future__ import annotations

import logging
from pathlib import Path

import aiohttp
from aiohttp import web

from _shared.db import make_pool
from _shared.env import getenv_int, getenv_str

log = logging.getLogger("reception")

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
STATIC = ROOT.parent / "static"


LIST_SQL = (
    "SELECT id, received_at, processing_start, processing_stop, name, type, status "
    "FROM data ORDER BY received_at DESC"
)
RESULT_SQL = "SELECT status, result FROM data WHERE id = $1"
DELETE_SQL = "DELETE FROM data WHERE id = $1"


def _iso(ts) -> str | None:
    return None if ts is None else ts.isoformat()


async def index(request: web.Request) -> web.Response:
    template = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    interval = request.app["refresh_interval_ms"]
    html = template.replace("{{REFRESH_INTERVAL_MS}}", str(interval))
    return web.Response(text=html, content_type="text/html")


async def list_data(request: web.Request) -> web.Response:
    pool = request.app["pool"]
    async with pool.acquire() as conn:
        rows = await conn.fetch(LIST_SQL)
    payload = [
        {
            "id": r["id"],
            "received_at": _iso(r["received_at"]),
            "processing_start": _iso(r["processing_start"]),
            "processing_stop": _iso(r["processing_stop"]),
            "name": r["name"],
            "type": r["type"],
            "status": r["status"],
        }
        for r in rows
    ]
    return web.json_response(payload)


async def get_result(request: web.Request) -> web.Response:
    try:
        data_id = int(request.match_info["id"])
    except ValueError:
        return web.json_response({"error": "bad id"}, status=400)

    pool = request.app["pool"]
    async with pool.acquire() as conn:
        row = await conn.fetchrow(RESULT_SQL, data_id)

    if row is None:
        return web.json_response({"error": "not found"}, status=404)
    if row["status"] in ("new", "processing"):
        return web.json_response({"error": "not finalized"}, status=409)
    # result is stored as JSON text; pass through verbatim.
    return web.Response(
        text=row["result"] or "null", content_type="application/json"
    )


async def delete_data(request: web.Request) -> web.Response:
    try:
        data_id = int(request.match_info["id"])
    except ValueError:
        return web.json_response({"error": "bad id"}, status=400)

    pool = request.app["pool"]
    async with pool.acquire() as conn:
        # Safe regardless of status: workhorse's row-fetch and conditional
        # UPDATEs all no-op when the row has vanished, so a delete that races
        # an in-flight job just causes the message to be acked by workhorse
        # without persisting any result.
        tag = await conn.execute(DELETE_SQL, data_id)
    if tag.endswith(" 0"):
        return web.json_response({"error": "not found"}, status=404)
    return web.Response(status=204)


async def submit_proxy(request: web.Request) -> web.Response:
    body = await request.read()
    content_type = request.headers.get("Content-Type", "application/x-yaml")
    target = request.app["gate_url"].rstrip("/") + "/submit"

    session: aiohttp.ClientSession = request.app["http"]
    try:
        async with session.put(
            target, data=body, headers={"Content-Type": content_type}
        ) as upstream:
            resp_body = await upstream.read()
            # Preserve upstream Content-Type verbatim (may include charset=,
            # which aiohttp's `content_type=` kwarg rejects).
            return web.Response(
                body=resp_body,
                status=upstream.status,
                headers={
                    "Content-Type": upstream.headers.get(
                        "Content-Type", "application/json"
                    )
                },
            )
    except aiohttp.ClientError as exc:
        log.exception("submit_proxy: upstream gate call failed")
        return web.json_response(
            {"error": f"gate unreachable: {exc}"}, status=502
        )


async def _on_startup(app: web.Application) -> None:
    dsn = getenv_str("PG_DSN", "postgresql://app:app@postgres:5432/textbookproject")
    app["pool"] = await make_pool(dsn, max_size=4)
    app["http"] = aiohttp.ClientSession()
    log.info("reception ready (gate_url=%s)", app["gate_url"])


async def _on_cleanup(app: web.Application) -> None:
    sess = app.get("http")
    if sess is not None:
        await sess.close()
    pool = app.get("pool")
    if pool is not None:
        await pool.close()


def make_app() -> web.Application:
    app = web.Application(client_max_size=1024 * 1024)
    app["gate_url"] = getenv_str("GATE_URL", "http://gate:8080")
    app["refresh_interval_ms"] = getenv_int("RECEPTION_REFRESH_INTERVAL_MS", 2000)

    app.router.add_get("/", index)
    app.router.add_static("/static/", path=str(STATIC), show_index=False)
    app.router.add_get("/api/data", list_data)
    app.router.add_get(r"/api/data/{id:\d+}/result", get_result)
    app.router.add_delete(r"/api/data/{id:\d+}", delete_data)
    app.router.add_put("/api/submit", submit_proxy)

    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    web.run_app(make_app(), host="0.0.0.0", port=8000, access_log=None)


if __name__ == "__main__":
    main()
