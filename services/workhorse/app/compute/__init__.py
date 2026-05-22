"""Dispatch table mapping job type -> compute function.

Each compute function takes the normalized parameter dict produced by
``_shared.schema.parse_submission`` and returns a Plotly figure dict
(``fig.to_dict()`` shape: ``{"data": [...], "layout": {...}}``).
"""

from __future__ import annotations

from typing import Callable

from .complex_exponent import compute as _complex_exponent

ComputeFn = Callable[[dict], dict]

COMPUTE: dict[str, ComputeFn] = {
    "complex_exponent": _complex_exponent,
}
