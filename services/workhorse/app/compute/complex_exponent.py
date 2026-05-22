"""complex_exponent: f(t) = magnitude * exp(i*(2*pi*frequency*t + phase)) + shift,
rendered as a 3D helix (x=t, y=Re, z=Im)."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go


def compute(params: dict) -> dict:
    magnitude = params["magnitude"]
    shift: complex = params["shift"]
    frequency = params["frequency"]
    phase = params["phase"]
    t_min = params["t_min"]
    t_max = params["t_max"]
    t_step = params["t_step"]

    # The half-step in the stop value ensures t_max is included up to
    # floating-point tolerance, per REQUIREMENTS.md.
    t = np.arange(t_min, t_max + 0.5 * t_step, t_step)
    f = magnitude * np.exp(1j * (2.0 * np.pi * frequency * t + phase)) + shift

    fig = go.Figure(
        data=[
            go.Scatter3d(
                x=t.tolist(),
                y=np.real(f).tolist(),
                z=np.imag(f).tolist(),
                mode="lines",
                line=dict(width=4),
                name=params.get("name", "complex_exponent"),
            )
        ],
        layout=go.Layout(
            title=str(params.get("name", "complex_exponent")),
            scene=dict(
                xaxis_title="t",
                yaxis_title="Re f(t)",
                zaxis_title="Im f(t)",
            ),
            margin=dict(l=0, r=0, b=0, t=40),
        ),
    )
    return fig.to_dict()
