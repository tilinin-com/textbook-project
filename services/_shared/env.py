"""Strict environment-variable helpers. Fail fast on malformed values."""

from __future__ import annotations

import os


class EnvError(RuntimeError):
    pass


def getenv_str(name: str, default: str) -> str:
    return os.environ.get(name, default)


def getenv_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise EnvError(f"env var {name}={raw!r} is not an integer") from exc


def getenv_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise EnvError(f"env var {name}={raw!r} is not a number") from exc
