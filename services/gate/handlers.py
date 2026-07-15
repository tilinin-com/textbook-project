"""Gate request handlers: the single user-facing PUT /submit endpoint.

Strict Content-Type dispatch -> parse -> validate against project_library.schemas
-> transactional INSERT + pgmq.send. See docs/mvp/requirements/workflows.md *Gate* and
docs/mvp/requirements/http_api.md *Gate HTTP API*.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

# ADR-0050: orjson (aliased as json) — data.input is bytea, no utf-8 round-trip needed. See docs/adr/00050-store-data-columns-as-bytea-with-orjson.md.
import orjson as json
import yaml
from aiohttp import web
from prometheus_client import Counter

import db
from project_library.correlation import correlation_id_var
from project_library.schemas import SCHEMAS, ValidationError, parse_into

logger = logging.getLogger("gate")

SUBMISSIONS = Counter(
    "gate_submissions_total",
    "Inbound submissions by job type and final outcome.",
    ["type", "outcome"],
)
VALIDATION_FAILURES = Counter(
    "gate_validation_failures_total",
    "Validation rejections broken down by failing rule.",
    ["type", "reason"],
)

_YAML_TYPES = frozenset({"application/x-yaml", "text/yaml", "application/yaml"})
_JSON_TYPES = frozenset({"application/json"})

_UNKNOWN = "unknown"


def _reject(*, type_label: str, outcome: str, message: str, status: int = 400) -> web.Response:
    SUBMISSIONS.labels(type=type_label, outcome=outcome).inc()
    return web.json_response({"error": message}, status=status)


async def submit(request: web.Request) -> web.Response:
    content_type = request.content_type
    body = await request.read()

    if content_type in _YAML_TYPES:
        logger.debug("payload is YAML")
        loader = yaml.safe_load
    elif content_type in _JSON_TYPES:
        logger.debug("payload is JSON")
        loader = json.loads
    else:
        logger.warning(
            "rejected submission: unsupported content-type",
            extra={"content_type": content_type or "", "http_status": 400},
        )
        return _reject(
            type_label=_UNKNOWN,
            outcome="rejected_malformed",
            message="unsupported content-type",
        )

    start_time = time.monotonic()
    try:
        logger.debug("parsing payload started")
        parsed = await asyncio.to_thread(loader, body)
        duration = round(time.monotonic() - start_time, 2)
        logger.debug(f"parsing payload finished in {duration} seconds")
    except (yaml.YAMLError, json.JSONDecodeError, ValueError) as exc:
        duration = round(time.monotonic() - start_time, 2)
        logger.warning(
            "rejected submission: malformed payload",
            extra={
                "reason": "malformed",
                "error": str(exc),
                "http_status": 400,
                "duration": duration,
            },
        )
        return _reject(
            type_label=_UNKNOWN,
            outcome="rejected_malformed",
            message="malformed request body",
        )

    if not isinstance(parsed, dict):
        logger.warning("rejected submission: root not a mapping", extra={"http_status": 400})
        return _reject(
            type_label=_UNKNOWN,
            outcome="rejected_malformed",
            message="yaml root must be a mapping",
        )

    raw_type = parsed.get("type")
    try:
        schema_cls = SCHEMAS[raw_type]
    except (KeyError, TypeError):
        logger.warning(
            "rejected submission: unknown or missing type",
            extra={"type": str(raw_type), "http_status": 400},
        )
        return _reject(
            type_label=_UNKNOWN,
            outcome="rejected_unknown_type",
            message="unknown or missing type",
        )

    type_str = str(raw_type)
    try:
        params = parse_into(schema_cls, parsed)
    except ValidationError as exc:
        reason = getattr(exc, "reason", None) or "invalid"
        logging.getLogger(f"gate.validators.{type_str}").warning(
            "validation failed",
            extra={"type": type_str, "reason": reason, "http_status": 400},
        )
        VALIDATION_FAILURES.labels(type=type_str, reason=reason).inc()
        return _reject(
            type_label=type_str,
            outcome="rejected_validation",
            message=str(exc),
        )

    minified = json.dumps(parsed)
    correlation_id = uuid.UUID(correlation_id_var.get())

    row_id = await db.insert_and_enqueue(
        request.app["pool"],
        input_json=minified,
        name=params.name,
        type_=type_str,
        correlation_id=correlation_id,
    )

    SUBMISSIONS.labels(type=type_str, outcome="accepted").inc()
    logger.info(
        "submission accepted",
        extra={"type": type_str, "data_id": row_id},
    )
    return web.json_response({"id": row_id}, status=201)
