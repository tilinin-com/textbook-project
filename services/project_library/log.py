"""Structured logging: json + plain formatters, correlation filter, TRACE level.

See docs/mvp/requirements/observability.md *Logging*, *Formatter implementation*, and
*Custom TRACE level*.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timezone

from aiohttp import web

from project_library import env
from project_library.correlation import correlation_id_var

# Custom level below DEBUG (10) for ultra-high-frequency, low-signal access logs.
TRACE = 5

# stdlib LogRecord built-ins to exclude from emitted output (shared by both formatters).
_LOGRECORD_BUILTINS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)

# The six mandatory json keys are emitted explicitly, never as generic extras.
_MANDATORY_KEYS = frozenset({"ts", "level", "service", "logger", "msg", "correlation_id"})

# Health-probe + metrics paths whose successful (200) access logs are demoted to TRACE.
PROBE_PATHS = frozenset({"/livez", "/readyz", "/startupz", "/metrics"})


def _iso_utc_ms(created: float) -> str:
    dt = datetime.fromtimestamp(created, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _iter_extras(record: logging.LogRecord):
    for key, value in record.__dict__.items():
        if key in _LOGRECORD_BUILTINS or key in _MANDATORY_KEYS or key.startswith("_"):
            continue
        yield key, value


def _plain_value(value: object) -> str:
    text = str(value)
    if text == "" or any(c.isspace() for c in text) or '"' in text:
        return '"' + text.replace('"', '\\"') + '"'
    return text


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": _iso_utc_ms(record.created),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }
        for key, value in _iter_extras(record):
            payload[key] = value
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        elif record.exc_text:
            payload["exc_info"] = record.exc_text
        return json.dumps(payload, ensure_ascii=False, default=str)


class PlainFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created).astimezone()
        ts_str = ts.strftime("%Y-%m-%d %H:%M:%S %Z")
        cid = getattr(record, "correlation_id", "-")
        line = f"{ts_str} {record.levelname:<8} {cid} {record.getMessage()}"
        extras = [f"{k}={_plain_value(v)}" for k, v in _iter_extras(record)]
        if extras:
            line = f"{line} {' '.join(extras)}"
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        elif record.exc_text:
            line = f"{line}\n{record.exc_text}"
        return line


class CorrelationIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get()
        return True


def _install_trace_level() -> None:
    if logging.getLevelName("TRACE") != TRACE:
        logging.addLevelName(TRACE, "TRACE")

    def trace(self: logging.Logger, message, *args, **kwargs) -> None:
        if self.isEnabledFor(TRACE):
            self._log(TRACE, message, args, **kwargs)

    if not hasattr(logging.Logger, "trace"):
        logging.Logger.trace = trace  # type: ignore[attr-defined]


def setup(service: str, *, log_format: str | None = None, log_level: str | None = None) -> None:
    """Configure the root logger for a service. Idempotent enough for re-entry."""
    _install_trace_level()
    log_format = log_format or env.LOG_FORMAT
    log_level = log_level or env.LOG_LEVEL

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(CorrelationIdFilter())
    handler.setFormatter(PlainFormatter(service) if log_format == "plain" else JsonFormatter(service))

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)

    level = logging.getLevelName(log_level.upper())
    root.setLevel(level if isinstance(level, int) else logging.INFO)


def _route_template(request: web.Request) -> str:
    match_info = request.match_info
    if match_info is not None and match_info.route.resource is not None:
        return match_info.route.resource.canonical
    return request.path


def _log_access(logger: logging.Logger, request: web.Request, status: int, start: float) -> None:
    duration_ms = round((time.monotonic() - start) * 1000, 2)
    path = _route_template(request)
    extra = {
        "method": request.method,
        "path": path,
        "http_status": status,
        "duration_ms": duration_ms,
    }
    if path in PROBE_PATHS and status == 200:
        level = TRACE
    elif status >= 500:
        level = logging.ERROR
    elif status >= 400:
        level = logging.WARNING
    else:
        level = logging.INFO
    logger.log(level, "http request", extra=extra)


"""
ADR-0100: access_log_middleware lives here, not in a separate middleware module. For context, see
docs/adr/00100-add-access-log-middleware-to-log-py.md. This colocation is intentional and enforced by ADR-0100.
"""


@web.middleware
async def access_log_middleware(request: web.Request, handler):
    logger = logging.getLogger("http")
    start = time.monotonic()
    try:
        response = await handler(request)
    except web.HTTPException as exc:
        _log_access(logger, request, exc.status, start)
        raise
    except Exception:
        _log_access(logger, request, 500, start)
        raise
    _log_access(logger, request, response.status, start)
    return response
