"""Correlation-ID context variable and aiohttp middleware.

A correlation ID is minted at the earliest point a submission enters the system
(reception, or gate when called directly) and propagated unchanged via the
``X-Correlation-ID`` header. See docs/mvp/requirements/observability.md *Correlation ID*.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar

from aiohttp import web

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


@web.middleware
async def correlation_id_middleware(request: web.Request, handler):
    cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    token = correlation_id_var.set(cid)
    try:
        response = await handler(request)
        response.headers["X-Correlation-ID"] = cid
        return response
    finally:
        correlation_id_var.reset(token)
