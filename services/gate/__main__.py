"""Gate entrypoint: HTTP service that accepts, validates, and queues submissions.

Launched as `python /app`. See docs/mvp/requirements/http_api.md and docs/mvp/requirements/workflows.md.
"""

from __future__ import annotations

import logging

from aiohttp import web
from server import build_app

from project_library import env, log

logger = logging.getLogger("gate")


def main() -> None:
    log.setup("gate")
    logger.info("gate starting", extra=env.pool_startup_fields())
    web.run_app(
        build_app(),
        host="0.0.0.0",
        port=env.HTTP_LISTEN_PORT,
        access_log=None,
        print=None,
    )


if __name__ == "__main__":
    main()
