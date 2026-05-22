"""Workhorse: pgmq consumer for the 'new' queue.

Implements the full status state machine from REQUIREMENTS.md:
  - missing row             -> ack, continue
  - status in (done, error) -> ack, continue (existing state never overwritten)
  - status == 'processing'  -> previous attempt abandoned; mark error, ack
  - status == 'new'         -> claim, set_vt if non-default budget, compute,
                                 conditional final UPDATE, ack

Concurrency model: multiple workhorse replicas may run; pgmq's SKIP LOCKED
delivery guarantees a message is in-flight at most once at a time. The
conditional ``WHERE status='processing'`` predicate on the final UPDATE
prevents a late winner from clobbering the loser's abandonment-path write.
"""

from __future__ import annotations

import asyncio
import json
import logging
import signal
from typing import Any

import asyncpg
import yaml

from _shared.db import make_pool
from _shared.env import getenv_float, getenv_int, getenv_str
from _shared.schema import parse_submission
from _shared.yaml_io import ValidationError

from app.compute import COMPUTE

log = logging.getLogger("workhorse")


PGMQ_READ_SQL = "SELECT msg_id, message FROM pgmq.read($1, $2, $3)"
PGMQ_DELETE_SQL = "SELECT pgmq.delete($1, $2::bigint)"
PGMQ_SET_VT_SQL = "SELECT pgmq.set_vt($1, $2::bigint, $3::int)"

SELECT_DATA_SQL = "SELECT id, status, input FROM data WHERE id = $1"
CLAIM_SQL = (
    "UPDATE data SET status='processing', processing_start=now() "
    "WHERE id=$1 AND status='new'"
)
ABANDON_SQL = (
    "UPDATE data SET status='error', "
    "result='{\"error\":\"abandoned after timeout\"}', "
    "processing_stop=now() WHERE id=$1 AND status='processing'"
)
FINALIZE_SQL = (
    "UPDATE data SET status=$1, result=$2, processing_stop=now() "
    "WHERE id=$3 AND status='processing'"
)


def _input_to_params(input_text: str) -> dict:
    """The 'input' column stores the original YAML converted to minified JSON.
    Workhorse re-parses it (as JSON, since that's the on-disk form) and feeds
    the dict through the shared schema parser to recover typed values."""
    doc = json.loads(input_text)
    return parse_submission(doc)


async def _process_one(
    pool: asyncpg.Pool,
    msg_id: int,
    payload: Any,
    default_timeout: float,
    vt_margin: float,
) -> None:
    # pgmq stores the message as jsonb; asyncpg returns it as a Python value.
    # Our payload is the row id, encoded as a JSON number.
    if isinstance(payload, (bytes, str)):
        try:
            data_id = int(json.loads(payload) if isinstance(payload, (bytes, str)) else payload)
        except (TypeError, ValueError):
            log.error("msg %s: unparseable payload %r; deleting", msg_id, payload)
            async with pool.acquire() as conn:
                await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return
    elif isinstance(payload, (int, float)):
        data_id = int(payload)
    else:
        log.error("msg %s: unexpected payload type %r; deleting", msg_id, type(payload))
        async with pool.acquire() as conn:
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
        return

    async with pool.acquire() as conn:
        row = await conn.fetchrow(SELECT_DATA_SQL, data_id)
        if row is None:
            log.info("msg %s: data id=%s missing; ack and continue", msg_id, data_id)
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        status = row["status"]
        if status in ("done", "error"):
            log.info(
                "msg %s: data id=%s already %s; ack and continue",
                msg_id, data_id, status,
            )
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        if status == "processing":
            log.warning(
                "msg %s: data id=%s found in 'processing' (vt expired); "
                "marking error=abandoned",
                msg_id, data_id,
            )
            await conn.execute(ABANDON_SQL, data_id)
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        if status != "new":
            log.error(
                "msg %s: data id=%s has unexpected status %r; ack and continue",
                msg_id, data_id, status,
            )
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        # status == 'new' -> claim.
        await conn.execute(CLAIM_SQL, data_id)

        # Parse and determine effective timeout.
        try:
            params = _input_to_params(row["input"])
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            err = {"error": f"could not re-parse stored input: {exc}"}
            await conn.execute(FINALIZE_SQL, "error", json.dumps(err), data_id)
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        effective_timeout = params.get("max_processing_time") or default_timeout

        # Align pgmq visibility timeout to the effective per-job budget.
        if effective_timeout != default_timeout:
            new_vt = int(effective_timeout + vt_margin)
            try:
                await conn.execute(PGMQ_SET_VT_SQL, "new", msg_id, new_vt)
            except Exception:
                log.exception("msg %s: pgmq.set_vt failed; continuing", msg_id)

        type_ = params["type"]
        compute_fn = COMPUTE.get(type_)
        if compute_fn is None:
            err = {"error": f"no compute function registered for type {type_!r}"}
            await conn.execute(FINALIZE_SQL, "error", json.dumps(err), data_id)
            await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)
            return

        # Run the computation off the event loop, under a wall-clock budget.
        loop = asyncio.get_running_loop()
        try:
            figure = await asyncio.wait_for(
                loop.run_in_executor(None, compute_fn, params),
                timeout=effective_timeout,
            )
            new_status = "done"
            result_text = json.dumps(figure, default=_json_default)
        except asyncio.TimeoutError:
            new_status = "error"
            result_text = json.dumps({
                "error": f"computation exceeded max_processing_time of {effective_timeout}s"
            })
        except Exception as exc:
            log.exception("msg %s: computation failed for id=%s", msg_id, data_id)
            new_status = "error"
            result_text = json.dumps({
                "error": f"{type(exc).__name__}: {exc}"
            })

        # Conditional finalize: a peer that ran the abandonment branch may have
        # already moved this row out of 'processing'. If so we honor their write.
        finalize = await conn.execute(FINALIZE_SQL, new_status, result_text, data_id)
        if finalize.endswith(" 0"):
            log.warning(
                "msg %s: id=%s finalize affected 0 rows; honoring peer's state",
                msg_id, data_id,
            )
        await conn.execute(PGMQ_DELETE_SQL, "new", msg_id)


def _json_default(o: Any) -> Any:
    # numpy scalars and arrays sometimes leak through fig.to_dict()
    try:
        import numpy as np

        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
    except Exception:
        pass
    raise TypeError(f"object of type {type(o).__name__} is not JSON serializable")


async def run() -> None:
    dsn = getenv_str("PG_DSN", "postgresql://app:app@postgres:5432/textbookproject")
    poll_interval = getenv_float("WORKHORSE_POLL_INTERVAL", 2.0)
    default_timeout = getenv_float("WORKHORSE_DEFAULT_PROCESSING_TIMEOUT", 60.0)
    vt_margin = getenv_float("WORKHORSE_VT_MARGIN", 10.0)

    log.info(
        "starting: poll=%ss default_timeout=%ss vt_margin=%ss",
        poll_interval, default_timeout, vt_margin,
    )

    pool = await make_pool(dsn, max_size=2)
    stop = asyncio.Event()

    def _on_signal() -> None:
        log.info("shutdown signal received")
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _on_signal)

    initial_vt = int(default_timeout + vt_margin)

    try:
        while not stop.is_set():
            try:
                async with pool.acquire() as conn:
                    rows = await conn.fetch(PGMQ_READ_SQL, "new", initial_vt, 1)
            except Exception:
                log.exception("pgmq.read failed; sleeping then retrying")
                try:
                    await asyncio.wait_for(stop.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    pass
                continue

            if not rows:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    pass
                continue

            for r in rows:
                try:
                    await _process_one(
                        pool, r["msg_id"], r["message"], default_timeout, vt_margin,
                    )
                except Exception:
                    log.exception("unhandled error processing msg %s; leaving for redelivery", r["msg_id"])
            # immediately loop back without sleeping to drain backlog
    finally:
        await pool.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
