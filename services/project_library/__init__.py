"""Shared library copied into every custom service image at /app/project_library.

Provides env-var helpers, structured logging, correlation-ID propagation, an asyncpg
pool wrapper, the Prometheus /metrics + health-probe routes, and the job validation
contract (project_library.schemas). See docs/mvp/requirements/dependencies.md.
"""
