"""Schema for the ``complex_exponent`` job type. See docs/mvp/requirements/jobs.md."""

from __future__ import annotations

import math
from dataclasses import dataclass

from project_library.schemas._base import (
    JobBase,
    ValidationError,
    require_finite_real,
)


def _parse_shift(value: object) -> complex:
    """Accept a bare finite real number, or a string parseable by complex()."""
    if isinstance(value, bool):
        raise ValidationError(
            "shift must be a real number or complex string", reason="shift_invalid"
        )
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValidationError("shift must be finite", reason="shift_not_finite")
        return complex(float(value), 0.0)
    if isinstance(value, str):
        try:
            parsed = complex(value.strip())
        except ValueError as exc:
            raise ValidationError(
                f"shift is not a parseable complex value: {value!r}",
                reason="shift_unparseable",
            ) from exc
        if not (math.isfinite(parsed.real) and math.isfinite(parsed.imag)):
            raise ValidationError("shift must be finite", reason="shift_not_finite")
        return parsed
    raise ValidationError("shift must be a real number or a complex string", reason="shift_invalid")


@dataclass(kw_only=True)
class ComplexExponentSchema(JobBase):
    magnitude: float
    shift: object
    frequency: float
    phase: float
    t_min: float
    t_max: float
    t_step: float

    def __post_init__(self) -> None:
        super().__post_init__()
        self.magnitude = require_finite_real(self.magnitude, "magnitude", "magnitude_not_real")
        self.shift_value: complex = _parse_shift(self.shift)
        self.frequency = require_finite_real(self.frequency, "frequency", "frequency_not_real")
        self.phase = require_finite_real(self.phase, "phase", "phase_not_real")
        self.t_min = require_finite_real(self.t_min, "t_min", "t_min_not_real")
        self.t_max = require_finite_real(self.t_max, "t_max", "t_max_not_real")
        self.t_step = require_finite_real(self.t_step, "t_step", "t_step_not_real")

        if not self.t_max > self.t_min:
            raise ValidationError(
                "t_max must be strictly greater than t_min",
                reason="t_max_not_greater_than_t_min",
            )
        if not self.t_step > 0:
            raise ValidationError("t_step must be strictly positive", reason="t_step_not_positive")
        if not self.t_step < (self.t_max - self.t_min):
            raise ValidationError(
                "t_step must be strictly less than (t_max - t_min)",
                reason="t_step_too_large",
            )
