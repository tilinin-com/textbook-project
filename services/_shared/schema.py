"""Job-type registry shared between gate (validation) and workhorse (parsing).

Adding a new job type means adding one entry to ``KNOWN_TYPES``. The same
``parse`` function is what gate uses to reject bad input and what workhorse
uses to extract numerically-typed parameters for its compute kernel.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .yaml_io import ValidationError


@dataclass(frozen=True)
class JobType:
    name: str
    parse: Callable[[dict], dict]


def _require(doc: dict, key: str) -> Any:
    if key not in doc:
        raise ValidationError(f"missing required field {key!r}")
    return doc[key]


def _as_real(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"field {name!r} must be a real number, got {value!r}")
    return float(value)


def _as_positive_real(name: str, value: Any) -> float:
    v = _as_real(name, value)
    if v <= 0:
        raise ValidationError(f"field {name!r} must be positive, got {v}")
    return v


def _as_complex(name: str, value: Any) -> complex:
    """Accept either a bare YAML number (treated as real) or a quoted string
    parseable by Python's ``complex()`` (e.g. ``"1+2j"``).
    """
    if isinstance(value, bool):
        raise ValidationError(f"field {name!r} must be complex, got bool")
    if isinstance(value, (int, float)):
        return complex(float(value), 0.0)
    if isinstance(value, str):
        try:
            return complex(value.replace(" ", ""))
        except ValueError as exc:
            raise ValidationError(
                f"field {name!r}={value!r} is not a valid complex literal"
            ) from exc
    raise ValidationError(
        f"field {name!r} must be a number or complex string, got {type(value).__name__}"
    )


def _parse_max_processing_time(doc: dict) -> float | None:
    if "max_processing_time" not in doc:
        return None
    v = doc["max_processing_time"]
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValidationError(
            f"field 'max_processing_time' must be a positive number, got {v!r}"
        )
    if v <= 0:
        raise ValidationError(
            f"field 'max_processing_time' must be positive, got {v}"
        )
    return float(v)


def _parse_complex_exponent(doc: dict) -> dict:
    name = _require(doc, "name")
    if not isinstance(name, str) or not name:
        raise ValidationError("field 'name' must be a non-empty string")

    magnitude = _as_real("magnitude", _require(doc, "magnitude"))
    shift = _as_complex("shift", _require(doc, "shift"))
    frequency = _as_positive_real("frequency", _require(doc, "frequency"))
    phase = _as_real("phase", _require(doc, "phase"))
    t_min = _as_real("t_min", _require(doc, "t_min"))
    t_max = _as_real("t_max", _require(doc, "t_max"))
    t_step = _as_positive_real("t_step", _require(doc, "t_step"))

    if not (t_max > t_min):
        raise ValidationError(
            f"t_max ({t_max}) must be strictly greater than t_min ({t_min})"
        )
    if not (t_step < (t_max - t_min)):
        raise ValidationError(
            f"t_step ({t_step}) must be strictly less than t_max - t_min "
            f"({t_max - t_min})"
        )

    return {
        "type": "complex_exponent",
        "name": name,
        "magnitude": magnitude,
        "shift": shift,
        "frequency": frequency,
        "phase": phase,
        "t_min": t_min,
        "t_max": t_max,
        "t_step": t_step,
        "max_processing_time": _parse_max_processing_time(doc),
    }


KNOWN_TYPES: dict[str, JobType] = {
    "complex_exponent": JobType("complex_exponent", _parse_complex_exponent),
}


def parse_submission(doc: dict) -> dict:
    """Validate a YAML-derived dict and return a normalized parameter dict.

    The returned dict always contains ``type``, ``name``, ``max_processing_time``
    (possibly ``None``), and any type-specific fields.
    """
    type_ = doc.get("type")
    if not isinstance(type_, str) or not type_:
        raise ValidationError("missing or empty 'type' field")
    if type_ not in KNOWN_TYPES:
        raise ValidationError(
            f"unknown type {type_!r}; known types: {sorted(KNOWN_TYPES)}"
        )
    return KNOWN_TYPES[type_].parse(doc)
