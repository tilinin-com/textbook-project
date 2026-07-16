"""Workhorse core: the pgmq processing loop, status state machine, and the
minimal aiohttp app that serves /metrics + health probes alongside the loop.

A single asyncio event loop runs both halves in one process; both register
against the default Prometheus REGISTRY. See docs/mvp/requirements/workflows.md *Workhorse*
and docs/mvp/requirements/observability.md *Metrics*.
"""

from __future__ import annotations

import asyncio
import logging
import math

import numpy as np
# ADR-0050: orjson for data.result (bytea) serialization. See docs/adr/00050-store-data-columns-as-bytea-with-orjson.md.
import orjson
from aiohttp import web
from jobs import JOB_CLASSES
from prometheus_client import REGISTRY, GC_COLLECTOR, PLATFORM_COLLECTOR, PROCESS_COLLECTOR, Counter, Gauge

import db
from project_library import env
from project_library.correlation import correlation_id_var
from project_library.log import access_log_middleware
from project_library.metrics import register_default_routes
from project_library.schemas import SCHEMAS, ValidationError, parse_into

logger = logging.getLogger("workhorse")

# Disable generic prometheus_client collectors (GC, platform, process).
REGISTRY.unregister(GC_COLLECTOR)
REGISTRY.unregister(PLATFORM_COLLECTOR)
REGISTRY.unregister(PROCESS_COLLECTOR)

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


# TODO: remove this function after getting rid of numpy in fft job
def _json_default(obj: object) -> object:
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    raise TypeError(f"not JSON serializable: {type(obj).__name__}")


def _dumps(payload: dict) -> str:
    return orjson.dumps(payload, default=_json_default)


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
            IN_FLIGHT.inc()
            await self._handle(message)
            IN_FLIGHT.dec()
        logger.info("worker loop exited")

    async def _handle(self, message) -> None:
        msg_id = message["msg_id"]
        data_id = int(message["message"])
        logger.debug("new message", extra={"msg_id": msg_id, "data_id": data_id})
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
                await self._abandon_after_visibility_timeout(data_id, row["type"])
                await db.delete_message(self.pool, msg_id)
                return
            await self._process_new(msg_id, data_id, row)
        finally:
            correlation_id_var.reset(token)

    async def _abandon_after_visibility_timeout(self, data_id: int, type_: str) -> None:
        if await db.mark_abandoned(self.pool, data_id):
            logger.warning(
                "abandoning row after visibility timeout",
                extra={"data_id": data_id, "type": type_, "reason": "abandoned_after_timeout"},
            )
            MESSAGES.labels(type=type_, outcome="error").inc()

    async def _process_new(self, msg_id: int, data_id: int, row) -> None:

        if not await db.mark_processing(self.pool, data_id):
            logger.info("row no longer 'new'; dropping message", extra={"data_id": data_id})
            await db.delete_message(self.pool, msg_id)
            return

        type_ = row["type"]
        logger.debug("processing new row", extra={"data_id": data_id, "type": type_})
        schema_cls = SCHEMAS.get(type_)
        if schema_cls is None:
            result = {"error": f"unknown type: {type_}"}
            await self._finalize(msg_id, data_id, type_, "error", result)
            return

        validator = logging.getLogger(f"workhorse.validate.{type_}")
        try:
            params = parse_into(schema_cls, orjson.loads(row["input"]))
        except ValidationError as exc:
            validator.warning(
                "re-validation failed",
                extra={"type": type_, "reason": "revalidation"},
            )
            await self._finalize(msg_id, data_id, type_, "error", {"error": str(exc)})
            return

        max_processing_time = env.WORKHORSE_DEFAULT_PROCESSING_TIMEOUT
        if params.max_processing_time is not None:
            max_processing_time = params.max_processing_time
            vt = max(1, int(math.ceil(max_processing_time + env.WORKHORSE_VT_MARGIN)))
            logger.debug(
                "max_processing_time and vt recalculated",
                extra={"max_processing_time": max_processing_time, "vt": vt},
            )
            await db.set_vt(self.pool, msg_id, vt)

        job = JOB_CLASSES[type_](params)
        logger.debug("job class name", extra={"job_class_name": type(job).__name__})
        status, result = await self._compute(job, type_, max_processing_time)
        await self._finalize(msg_id, data_id, type_, status, result)

    async def _compute(self, job, type_: str, max_processing_time: float) -> tuple[str, dict]:

        self.compute_task = asyncio.ensure_future(
            asyncio.wait_for(job.compute(), timeout=max_processing_time)
        )
        try:
            logger.debug("awaiting for computation to complete")
            await self.compute_task
        except (asyncio.TimeoutError, TimeoutError):
            logger.debug("computation timed out")
            TIMEOUTS.labels(type=type_).inc()
            return "error", {
                "error": f"computation exceeded max_processing_time of {max_processing_time}s"
            }
        except asyncio.CancelledError:
            logger.debug("computation cancelled")
            return "error", {"error": "interrupted by worker shutdown"}
        except Exception as exc:  # noqa: BLE001 - any compute failure becomes a row error
            logger.exception("job computation failed", extra={"type": type_})
            return "error", {"error": f"{type(exc).__name__}: {exc}"}
        else:
            errormsg = job.errormsg()
            if errormsg:
                logger.debug("computation failed", extra={"error": errormsg})
                return "error", {"error": errormsg}
            logger.debug("computation completed")
            return "done", job.result()
        finally:
            self.compute_task = None

    async def _finalize(
        self, msg_id: int, data_id: int, type_: str, status: str, result: dict
    ) -> None:
        dumped = _dumps(result)
        logger.debug("result of computation dumped to json")
        applied = await db.finalize(self.pool, data_id, status, dumped)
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
