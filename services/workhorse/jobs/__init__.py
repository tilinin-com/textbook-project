"""Workhorse job registry.

One class per job type, mirroring the SCHEMAS registry in project_library/schemas.
Each class implements compute()/errormsg()/result() and is pure local math (no IO).
See docs/mvp/requirements/jobs.md *Job architecture*.
"""

from __future__ import annotations

from jobs.complex_exponent import ComplexExponent
from jobs.fourier_transform import FourierTransform

JOB_CLASSES: dict[str, type] = {
    "complex_exponent": ComplexExponent,
    "fourier_transform": FourierTransform,
}

__all__ = ["JOB_CLASSES", "ComplexExponent", "FourierTransform"]
