"""Validation error type and the cross-type JobBase schema.

Schemas are stdlib dataclasses with an ``__post_init__`` that runs validation rules in
order, raising ``ValidationError`` on the first failure. Stdlib only — no Pydantic.
See docs/mvp/requirements/jobs.md *Validation contract*.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


class ValidationError(ValueError):
    """Raised by any project_library/schemas validator. Gate maps this to 400.

    ``reason`` is a short snake_case identifier matching the failing rule; gate uses it
    as the ``reason`` label on ``gate_validation_failures_total``.
    """

    def __init__(self, message: str, *, reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason


def is_real_number(value: object) -> bool:
    """True for a real int/float that is not a bool (bool is a subclass of int)."""
    return not isinstance(value, bool) and isinstance(value, (int, float))


def require_finite_real(value: object, field: str, reason: str) -> float:
    if not is_real_number(value):
        raise ValidationError(f"{field} must be a finite real number", reason=reason)
    if not math.isfinite(value):
        raise ValidationError(f"{field} must be a finite real number", reason=reason)
    return float(value)


@dataclass(kw_only=True)
class JobBase:
    name: str
    max_processing_time: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise ValidationError("name must be a string", reason="name_not_string")
        if not self.name.strip():
            raise ValidationError("name must not be empty", reason="name_empty")
        if len(self.name) > 200:
            raise ValidationError("name must be at most 200 characters", reason="name_too_long")

        if self.max_processing_time is not None:
            mpt = self.max_processing_time
            if not is_real_number(mpt):
                raise ValidationError(
                    "max_processing_time must be a number",
                    reason="max_processing_time_not_number",
                )
            if not math.isfinite(mpt):
                raise ValidationError(
                    "max_processing_time must be finite",
                    reason="max_processing_time_not_finite",
                )
            if mpt <= 0:
                raise ValidationError(
                    "max_processing_time must be strictly positive",
                    reason="max_processing_time_not_positive",
                )
