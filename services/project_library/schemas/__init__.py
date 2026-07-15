"""Job validation contract: schema registry, tolerant-reader parser, error type.

Single source of truth for what each job-type's YAML/JSON input must look like.
Consumed by gate (synchronous validation) and workhorse (re-validation).
See docs/mvp/requirements/jobs.md *Validation contract*.
"""

from __future__ import annotations

from dataclasses import fields

from project_library.schemas._base import JobBase, ValidationError
from project_library.schemas.complex_exponent import ComplexExponentSchema
from project_library.schemas.fourier_transform import FourierTransformSchema

SCHEMAS: dict[str, type] = {
    "complex_exponent": ComplexExponentSchema,
    "fourier_transform": FourierTransformSchema,
}

__all__ = ["JobBase", "ValidationError", "SCHEMAS", "parse_into"]


def parse_into(cls: type, data: dict):
    """Construct a schema dataclass from a dict, ignoring unknown keys.

    Unknown keys are silently filtered (tolerant reader); missing required fields raise
    ValidationError via the TypeError->ValidationError conversion; type/value errors are
    raised from each schema's __post_init__.
    """
    known = {f.name for f in fields(cls)}
    filtered = {k: v for k, v in data.items() if k in known}
    try:
        return cls(**filtered)
    except TypeError as exc:
        raise ValidationError(str(exc), reason="missing_required_field") from exc
