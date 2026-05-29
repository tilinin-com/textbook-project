"""Complex-exponent job: evaluates f(t) = magnitude*e^{i(2*pi*freq*t + phase)} + shift.

Pure math, no IO. Renders a single Scatter3d helix (x=t, y=Re, z=Im). See
requirements/jobs.md *complex_exponent*.
"""

from __future__ import annotations

import asyncio

import numpy as np
import plotly.graph_objects as go
from project_library.schemas.complex_exponent import ComplexExponentSchema


class ComplexExponent:
    type = "complex_exponent"

    def __init__(self, params: ComplexExponentSchema) -> None:
        self.params = params
        self._error = ""
        self._result: dict | None = None

    async def compute(self) -> None:
        p = self.params
        # +0.5*t_step so the final sample at t_max is included up to fp tolerance.
        t = np.arange(p.t_min, p.t_max + 0.5 * p.t_step, p.t_step)
        await asyncio.sleep(0)
        f = p.magnitude * np.exp(1j * (2 * np.pi * p.frequency * t + p.phase)) + p.shift_value

        fig = go.Figure(go.Scatter3d(x=t, y=f.real, z=f.imag, mode="lines"))
        fig.update_layout(
            scene=dict(
                xaxis_title="t",
                yaxis_title="Re(f(t))",
                zaxis_title="Im(f(t))",
            )
        )
        self._result = {"figures": [{"name": "Complex exponent", **fig.to_dict()}]}

    def errormsg(self) -> str:
        return self._error

    def result(self) -> dict:
        assert self._result is not None
        return self._result
