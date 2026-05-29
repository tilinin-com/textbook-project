"""Workhorse core: the pgmq processing loop, status state machine, and the
minimal aiohttp app that serves /metrics + health probes alongside the loop.

A single asyncio event loop runs both halves in one process; both register
against the default Prometheus REGISTRY. See requirements/workflows.md *Workhorse*
and requirements/observability.md *Metrics*.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math

import db
import numpy as np
from aiohttp import web
from jobs import JOB_CLASSES
from project_library import env
from project_library.correlation import correlation_id_var
from project_library.log import access_log_middleware
from project_library.metrics import register_default_routes
from project_library.schemas import SCHEMAS, ValidationError, parse_into
from prometheus_client import Counter, Gauge

logger = logging.getLogger("workhorse")

MESSAGES = Counter(
    "workhorse_messages_processed_total",
    "Pgmq messages handled, by job type and outcome.",
    ["type", "outcome"],
)
TIMEOUTS = Counter(
    "workhorse_processing_timeouts_total",
    "Jobs whose compute() exceeded the effective max_processing_time.",
    ["type"],
)
IN_FLIGHT = Gauge(
    "workhorse_in_flight",
    "Whether this replica is currently computing a job (0 or 1).",
)


def _json_default(obj: object) -> object:
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    raise TypeError(f"not JSON serializable: {type(obj).__name__}")


def _dumps(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False, default=_json_default)


class Worker:
    def __init__(self, pool, shutdown: asyncio.Event) -> None:
        self.pool = pool
        self.shutdown = shutdown
        self.compute_task: asyncio.Task | None = None

    def request_shutdown(self) -> None:
        logger.info("shutdown requested")
        self.shutdown.set()
        task = self.compute_task
        if task is not None and not task.done():
            task.cancel()

    async def run(self) -> None:
        default_vt = int(env.WORKHORSE_DEFAULT_PROCESSING_TIMEOUT + env.WORKHORSE_VT_MARGIN)
        while not self.shutdown.is_set():
            message = await db.read_message(self.pool, default_vt)
            if message is None:
                try:
                    await asyncio.wait_for(self.shutdown.wait(), env.WORKHORSE_POLL_INTERVAL)
                except (asyncio.TimeoutError, TimeoutError):
                    pass
                continue
            await self._handle(message)
        logger.info("worker loop exited")

    async def _handle(self, message) -> None:
        msg_id = message["msg_id"]
        data_id = int(message["message"])
        row = await db.get_row(self.pool, data_id)

        if row is None:
            logger.info("row missing; dropping message", extra={"data_id": data_id})
            await db.delete_message(self.pool, msg_id)
            return

        token = correlation_id_var.set(str(row["correlation_id"]))
        try:
            status = row["status"]
            if status in ("done", "error"):
                logger.info(
                    "row already finalized; dropping message",
                    extra={"data_id": data_id, "status": status},
                )
                await db.delete_message(self.pool, msg_id)
                return
            if status == "processing":
                await self._recover_abandoned(data_id, row["type"])
                await db.delete_message(self.pool, msg_id)
                return
            await self._process_new(msg_id, data_id, row)
        finally:
            correlation_id_var.reset(token)

    async def _recover_abandoned(self, data_id: int, type_: str) -> None:
        if await db.mark_abandoned(self.pool, data_id):
            logger.warning(
                "recovered abandoned row after visibility timeout",
                extra={"data_id": data_id, "type": type_, "reason": "abandoned_after_timeout"},
            )
            MESSAGES.labels(type=type_, outcome="error").inc()

    async def _process_new(self, msg_id: int, data_id: int, row) -> None:
        type_ = row["type"]
        if not await db.mark_processing(self.pool, data_id):
            logger.info("row no longer 'new'; dropping message", extra={"data_id": data_id})
            await db.delete_message(self.pool, msg_id)
            return

        schema_cls = SCHEMAS.get(type_)
        if schema_cls is None:
            result = {"error": f"unknown type: {type_}"}
            await self._finalize(msg_id, data_id, type_, "error", result)
            return

        validator = logging.getLogger(f"workhorse.validate.{type_}")
        try:
            params = parse_into(schema_cls, json.loads(row["input"]))
        except ValidationError as exc:
            validator.warning(
                "re-validation failed",
                extra={"type": type_, "reason": "revalidation"},
            )
            await self._finalize(msg_id, data_id, type_, "error", {"error": str(exc)})
            return

        effective = (
            params.max_processing_time
            if params.max_processing_time is not None
            else env.WORKHORSE_DEFAULT_PROCESSING_TIMEOUT
        )
        if effective != env.WORKHORSE_DEFAULT_PROCESSING_TIMEOUT:
            vt = max(1, int(math.ceil(effective + env.WORKHORSE_VT_MARGIN)))
            await db.set_vt(self.pool, msg_id, vt)

        job = JOB_CLASSES[type_](params)
        status, result = await self._compute(job, type_, effective)
        await self._finalize(msg_id, data_id, type_, status, result)

    async def _compute(self, job, type_: str, effective: float) -> tuple[str, dict]:
        IN_FLIGHT.inc()
        self.compute_task = asyncio.ensure_future(
            asyncio.wait_for(job.compute(), timeout=effective)
        )
        try:
            await self.compute_task
        except (asyncio.TimeoutError, TimeoutError):
            TIMEOUTS.labels(type=type_).inc()
            return "error", {"error": f"computation exceeded max_processing_time of {effective}s"}
        except asyncio.CancelledError:
            return "error", {"error": "interrupted by worker shutdown"}
        except Exception as exc:  # noqa: BLE001 - any compute failure becomes a row error
            logger.exception("job computation failed", extra={"type": type_})
            return "error", {"error": f"{type(exc).__name__}: {exc}"}
        else:
            errormsg = job.errormsg()
            if errormsg:
                return "error", {"error": errormsg}
            return "done", job.result()
        finally:
            IN_FLIGHT.dec()
            self.compute_task = None

    async def _finalize(
        self, msg_id: int, data_id: int, type_: str, status: str, result: dict
    ) -> None:
        applied = await db.finalize(self.pool, data_id, status, _dumps(result))
        outcome = "success" if status == "done" else "error"
        if applied:
            level = logging.INFO if status == "done" else logging.WARNING
            logger.log(
                level,
                "job finalized",
                extra={"data_id": data_id, "type": type_, "status": status},
            )
            MESSAGES.labels(type=type_, outcome=outcome).inc()
        else:
            logger.info(
                "row already finalized by another worker; honoring existing state",
                extra={"data_id": data_id, "type": type_},
            )
        await db.delete_message(self.pool, msg_id)


def build_app() -> web.Application:
    app = web.Application(middlewares=[access_log_middleware])
    register_default_routes(app)
    return app
