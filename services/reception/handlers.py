"""Reception request handlers: the SPA, static assets, the JSON API over the
``data`` table, and the server-side proxy to gate.

The browser only ever talks to reception; submissions are proxied to gate over a
single shared aiohttp.ClientSession. See docs/mvp/requirements/http_api.md *Reception HTTP API*
and docs/mvp/requirements/workflows.md *Reception (server-side proxy)*.
"""

from __future__ import annotations

import logging
import pathlib
from datetime import timezone

import aiohttp
import asyncpg
from aiohttp import web
from prometheus_client import Counter, Histogram

from project_library import env
from project_library.correlation import correlation_id_var

logger = logging.getLogger("reception")

SUBMISSIONS = Counter(
    "reception_submissions_total",
    "Subset of /api/submit requests by outcome.",
    ["outcome"],
)
GATE_PROXY_DURATION = Histogram(
    "reception_gate_proxy_duration_seconds",
    "Latency of the upstream PUT /submit call to gate.",
)

DB_POOL_ACQUIRE_DURATION = Histogram(
    "reception_db_pool_acquire_duration_seconds",
    "Duration of database pool acquire.",
)
DB_POOL_ACQUIRE_ERRORS = Counter(
    "reception_db_pool_acquire_errors_total",
    "Number of database pool acquire errors.",
)

DB_OPERATION_DURATION = Histogram(
    "reception_db_operation_duration_seconds",
    "Duration of database operations.",
    ["context", "statement", "table"],
)
DB_OPERATION_ERRORS = Counter(
    "reception_db_operation_errors_total",
    "Number of database operation errors.",
    ["context", "statement", "table"],
)

_BASE_DIR = pathlib.Path(__file__).resolve().parent
STATIC_DIR = _BASE_DIR / "static"
TEMPLATES_DIR = _BASE_DIR / "templates"

_DATA_PROJECTION = (
    "SELECT id, received_at, processing_start, processing_stop, "
    "name, type, status, correlation_id FROM data ORDER BY received_at DESC"
)


async def get_db_connection(request: web.Request) -> asyncpg.Connection:
    try:
        with DB_POOL_ACQUIRE_DURATION.time():
            return await request.app["pool"].acquire(timeout=1)
    except Exception:
        DB_POOL_ACQUIRE_ERRORS.inc()
        raise


async def release_db_connection(request: web.Request, conn: asyncpg.Connection) -> None:
    if conn is not None:
        await request.app["pool"].release(conn)


def _iso_utc_ms(dt) -> str | None:
    if dt is None:
        return None
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _render_index() -> str:
    html = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
    return html.replace("__RECEPTION_REFRESH_INTERVAL_MS__", str(env.RECEPTION_REFRESH_INTERVAL_MS))


async def index(request: web.Request) -> web.Response:
    return web.Response(text=_render_index(), content_type="text/html", charset="utf-8")


async def favicon(request: web.Request) -> web.StreamResponse:
    target = (STATIC_DIR / "favicon.ico").resolve()

    if STATIC_DIR.resolve() not in target.parents or not target.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(target, headers={"Cache-Control": "public, max-age=3600"})


async def static_asset(request: web.Request) -> web.StreamResponse:
    filename = request.match_info["filename"]
    target = (STATIC_DIR / filename).resolve()
    if STATIC_DIR.resolve() not in target.parents or not target.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(target, headers={"Cache-Control": "public, max-age=3600"})


async def list_data(request: web.Request) -> web.Response:
    conn = await get_db_connection(request)
    try:
        with DB_OPERATION_DURATION.labels(context="list_tasks", statement="select", table="data").time():
            rows = await conn.fetch(_DATA_PROJECTION)
    except Exception:
        DB_OPERATION_ERRORS.labels(context="list_tasks", statement="select", table="data").inc()
        raise
    finally:
        await release_db_connection(request, conn)

    payload = [
        {
            "id": row["id"],
            "received_at": _iso_utc_ms(row["received_at"]),
            "processing_start": _iso_utc_ms(row["processing_start"]),
            "processing_stop": _iso_utc_ms(row["processing_stop"]),
            "name": row["name"],
            "type": row["type"],
            "status": row["status"],
            "correlation_id": str(row["correlation_id"]),
        }
        for row in rows
    ]
    return web.json_response(payload)


def _parse_id(request: web.Request) -> int:
    try:
        return int(request.match_info["id"])
    except (KeyError, ValueError):
        raise web.HTTPNotFound()


async def get_result(request: web.Request) -> web.Response:
    data_id = _parse_id(request)
    row = None
    conn = await get_db_connection(request)
    try:
        with DB_OPERATION_DURATION.labels(context="get_result", statement="select", table="data").time():
            row = await conn.fetchrow("SELECT status, result FROM data WHERE id = $1", data_id)
    except Exception:
        DB_OPERATION_ERRORS.labels(context="get_result", statement="select", table="data").inc()
        raise
    finally:
        await release_db_connection(request, conn)

    if row is None:
        return web.json_response({"error": "not found"}, status=404)
    if row["status"] in ("new", "processing"):
        return web.json_response({"error": "not finalized"}, status=409)
    # ADR-0050: data.result is bytea; decode before emitting as the JSON response body.
    return web.Response(text=row["result"].decode("utf-8"), content_type="application/json", charset="utf-8")


async def delete_data(request: web.Request) -> web.Response:
    data_id = _parse_id(request)
    tag = None
    conn = await get_db_connection(request)
    try:
        with DB_OPERATION_DURATION.labels(context="delete_task", statement="delete", table="data").time():
            tag = await conn.execute("DELETE FROM data WHERE id = $1", data_id)
    except Exception:
        DB_OPERATION_ERRORS.labels(context="delete_task", statement="delete", table="data").inc()
        raise
    finally:
        await release_db_connection(request, conn)

    if int(tag.rsplit(" ", 1)[-1]) == 0:
        return web.json_response({"error": "not found"}, status=404)
    return web.Response(status=204)


async def submit(request: web.Request) -> web.StreamResponse:
    body = await request.read()
    content_type = request.headers.get("Content-Type", "application/x-yaml")
    cid = correlation_id_var.get()
    session: aiohttp.ClientSession = request.app["gate_client"]
    url = f"{env.GATE_URL}/submit"
    headers = {"Content-Type": content_type, "X-Correlation-ID": cid}

    try:
        with GATE_PROXY_DURATION.time():
            async with session.put(url, data=body, headers=headers) as upstream:
                upstream_body = await upstream.read()
                status = upstream.status
                upstream_ct = upstream.headers.get("Content-Type", "application/json")
    except aiohttp.ClientError:
        SUBMISSIONS.labels(outcome="network_error").inc()
        logger.warning("gate unreachable", extra={"http_status": 502})
        return web.json_response({"error": "gate unreachable"}, status=502)
    except TimeoutError:
        SUBMISSIONS.labels(outcome="network_error").inc()
        logger.warning("gate timed out", extra={"http_status": 502})
        return web.json_response({"error": "gate unreachable"}, status=502)

    outcome = "accepted" if status < 400 else "rejected_by_gate"
    SUBMISSIONS.labels(outcome=outcome).inc()
    return web.Response(body=upstream_body, status=status, content_type=upstream_ct.split(";")[0])
