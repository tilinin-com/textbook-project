"""Schema for the ``fourier_transform`` job type. See docs/mvp/requirements/jobs.md."""

from __future__ import annotations

import math
from dataclasses import dataclass

from project_library.schemas._base import JobBase, ValidationError, is_real_number

_WINDOWS = frozenset({"none", "hann", "hamming", "blackman", "bartlett"})


def _positive_finite(value: object, field: str, reason: str) -> float:
    if not is_real_number(value):
        raise ValidationError(f"{field} must be a positive number", reason=reason)
    if not math.isfinite(value) or value <= 0:
        raise ValidationError(f"{field} must be a positive number", reason=reason)
    return float(value)


@dataclass(kw_only=True)
class FourierTransformSchema(JobBase):
    signal: object
    sample_rate: float | None = None
    t_step: float | None = None
    t_start: float | None = 0.0
    window: str | None = "none"
    detrend: bool | None = False

    def __post_init__(self) -> None:
        super().__post_init__()

        if not isinstance(self.signal, list):
            raise ValidationError("signal must be a list", reason="signal_not_list")
        if len(self.signal) < 2:
            raise ValidationError(
                "signal must contain at least 2 elements", reason="signal_too_short"
            )
        for element in self.signal:
            if not is_real_number(element) or not math.isfinite(element):
                raise ValidationError(
                    "signal must be a list of finite real numbers",
                    reason="signal_element_not_real",
                )
        self.signal = [float(x) for x in self.signal]

        has_rate = self.sample_rate is not None
        has_step = self.t_step is not None
        if has_rate and has_step:
            raise ValidationError(
                "specify exactly one of sample_rate or t_step, not both",
                reason="both_sample_rate_and_t_step_present",
            )
        if not has_rate and not has_step:
            raise ValidationError(
                "specify exactly one of sample_rate or t_step",
                reason="neither_sample_rate_nor_t_step_present",
            )
        if has_rate:
            self.sample_rate = _positive_finite(
                self.sample_rate, "sample_rate", "sample_rate_not_positive"
            )
        if has_step:
            self.t_step = _positive_finite(self.t_step, "t_step", "t_step_not_positive")

        if self.t_start is None:
            self.t_start = 0.0
        if not is_real_number(self.t_start) or not math.isfinite(self.t_start):
            raise ValidationError("t_start must be a finite real number", reason="t_start_not_real")
        self.t_start = float(self.t_start)

        if self.window is None:
            self.window = "none"
        if self.window not in _WINDOWS:
            raise ValidationError(
                "window must be one of none, hann, hamming, blackman, bartlett",
                reason="window_invalid",
            )

        if self.detrend is None:
            self.detrend = False
        if not isinstance(self.detrend, bool):
            raise ValidationError("detrend must be a boolean", reason="detrend_not_boolean")

    @property
    def dt(self) -> float:
        """Sample spacing in seconds, derived from sample_rate or t_step."""
        if self.sample_rate is not None:
            return 1.0 / self.sample_rate
        return float(self.t_step)
