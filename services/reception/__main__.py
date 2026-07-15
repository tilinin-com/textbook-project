"""Reception entrypoint.

Serves the single-page app, static assets, the JSON API over the data table, and
proxies submissions to gate. See docs/mvp/requirements/http_api.md *Reception HTTP API*.
"""

from __future__ import annotations

import logging

from server import build_app

from project_library import env, log

logger = logging.getLogger("reception")


def main() -> None:
    from aiohttp import web

    log.setup("reception")
    logger.info("reception starting", extra=env.pool_startup_fields())
    web.run_app(
        build_app(),
        host="0.0.0.0",
        port=env.HTTP_LISTEN_PORT,
        access_log=None,
        print=None,
    )


if __name__ == "__main__":
    main()
