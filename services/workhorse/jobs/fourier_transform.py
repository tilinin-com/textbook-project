"""Fourier-transform job: DFT of a real, uniformly-sampled signal.

Renders the raw signal (2D) alongside its complex spectrum (3D stems + curve).
Pure math, no IO. See docs/mvp/requirements/jobs.md *fourier_transform*.
"""

from __future__ import annotations

import asyncio

import numpy as np
import plotly.graph_objects as go

from project_library.schemas.fourier_transform import FourierTransformSchema

# Plotly's default first colour; both spectrum traces share it per the spec.
_COLOR = "#1f77b4"

_WINDOW_FUNCS = {
    "hann": np.hanning,
    "hamming": np.hamming,
    "blackman": np.blackman,
    "bartlett": np.bartlett,
}


class FourierTransform:
    type = "fourier_transform"

    def __init__(self, params: FourierTransformSchema) -> None:
        self.params = params
        self._error = ""
        self._result: dict | None = None

    async def compute(self) -> None:
        p = self.params
        raw = p.signal  # list of floats, the faithful echo of input
        n = len(raw)
        dt = p.dt

        s = np.array(raw, dtype=float)
        if p.detrend:
            s = s - s.mean()
        if p.window != "none":
            s = s * _WINDOW_FUNCS[p.window](n)

        # ADR-0060: np.fft.fft + Figure.to_dict() run monolithically — GIL-blocks the whole process for this job's duration. See docs/adr/00060-accept-workhorse-yield-gil-asymmetry.md.
        x = np.fft.fft(s) / n
        freq = np.fft.fftfreq(n, d=dt)
        if p.t_start != 0:
            x = x * np.exp(-1j * 2 * np.pi * freq * p.t_start)
        x = np.fft.fftshift(x)
        freq = np.fft.fftshift(freq)
        await asyncio.sleep(0)

        signal_fig = self._signal_figure(p, n, dt, raw)
        spectrum_fig = await self._spectrum_figure(freq, x)

        self._result = {
            "figures": [
                {"name": "Signal", **signal_fig.to_dict()},
                {"name": "Fourier transform", **spectrum_fig.to_dict()},
            ]
        }

    @staticmethod
    def _signal_figure(p: FourierTransformSchema, n: int, dt: float, raw: list) -> go.Figure:
        t_axis = p.t_start + np.arange(n) * dt
        fig = go.Figure(go.Scatter(x=t_axis, y=raw, mode="lines"))
        fig.update_layout(xaxis_title="t, s", yaxis_title="Level")
        return fig

    async def _spectrum_figure(self, freq: np.ndarray, x: np.ndarray) -> go.Figure:
        re = x.real
        im = x.imag
        # N disconnected stems, separated by None, from (f_k,0,0) to (f_k,Re,Im).
        stem_x: list = []
        stem_y: list = []
        stem_z: list = []
        for k in range(len(freq)):
            fk = float(freq[k])
            stem_x.extend([fk, fk, None])
            stem_y.extend([0.0, float(re[k]), None])
            stem_z.extend([0.0, float(im[k]), None])
            if k % 1000 == 0:
                # Cooperative yield so timeouts / shutdown can interrupt a big signal.
                await asyncio.sleep(0)
        # Drop the trailing None separators (no separator after the last segment).
        for arr in (stem_x, stem_y, stem_z):
            arr.pop()

        stems = go.Scatter3d(
            x=stem_x,
            y=stem_y,
            z=stem_z,
            mode="lines",
            line=dict(width=2, color=_COLOR),
            showlegend=False,
        )
        curve = go.Scatter3d(
            x=freq,
            y=re,
            z=im,
            mode="lines+markers",
            line=dict(width=3, color=_COLOR),
            marker=dict(size=5, color=_COLOR),
            showlegend=False,
        )
        fig = go.Figure(data=[stems, curve])
        fig.update_layout(
            scene=dict(
                xaxis_title="f, Hz",
                yaxis_title="Re(X(f))",
                zaxis_title="Im(X(f))",
            )
        )
        return fig

    def errormsg(self) -> str:
        return self._error

    def result(self) -> dict:
        assert self._result is not None
        return self._result
