"""Fourier-transform job: DFT of a real, uniformly-sampled signal.

Renders the raw signal (2D) alongside its complex spectrum (3D stems + curve).
Pure math, no IO. See docs/mvp/requirements/jobs.md *fourier_transform*.
"""

from __future__ import annotations

import asyncio
import base64
import gc
import struct
from cmath import exp, pi
from collections import deque

from project_library.schemas.fourier_transform import FourierTransformSchema


class FourierTransform:
    type = "fourier_transform"

    def __init__(self, params: FourierTransformSchema) -> None:
        self.params = params
        self._error = ""
        self._result: dict | None = None

    # ADR-0120: O(N²) pure-Python DFT with periodic asyncio.sleep(0) yields; figures are static
    # Plotly bdata dicts (no numpy/plotly package). Supersedes ADR-0060. See:
    # docs/adr/00120-replace-workhorse-numpy-plotly-with-chunked-pure-python-dft.md.

    async def compute(self) -> None:
        p = self.params
        # signal samples themselves
        signal = p.signal
        # number of samples
        N = len(signal)
        # sampling step (or delta t)
        dt = p.dt
        # frequency step (or delta f)
        df = 1 / N / dt
        # bandwidth (lower limit)
        lower_bandwidth = -(N // 2) * df

        # detrend the signal
        if p.detrend:
            mean = sum(signal) / N
            for n in range(N):
                signal[n] -= mean
                if n % 100 == 0:
                    await asyncio.sleep(0)

        # do the DFT. dft = DFT(signal)
        dft = [0.0] * N
        for n in range(N):
            for m in range(N):
                dft[n] += signal[m] * exp(-1j * 2 * pi * m * n / N)
                if m % 100 == 0:
                    await asyncio.sleep(0)
            dft[n] /= N

        dft = deque(dft)
        dft.rotate(N // 2)
        dft = list(dft)

        # calculate frequencies
        frequencies = [0.0] * N
        for m in range(N):
            frequencies[m] = lower_bandwidth + m * df
            if m % 100 == 0:
                await asyncio.sleep(0)

        # correct phases due to time shift
        if p.t_start != 0:
            for m in range(N):
                dft[m] *= exp(-1j * 2 * pi * frequencies[m] * p.t_start)
                if m % 100 == 0:
                    await asyncio.sleep(0)

        # DFT
        # Curve
        x = bytearray()  # frequency
        for idx in range(N):
            x.extend(struct.pack("<d", frequencies[idx]))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        x = base64.b64encode(x)
        x = x.decode("utf-8")
        gc.collect()

        z = bytearray()  # real part
        y = bytearray()  # imaginary part
        for idx in range(N):
            z.extend(struct.pack("<d", dft[idx].real))
            y.extend(struct.pack("<d", dft[idx].imag))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        z = base64.b64encode(z)
        z = z.decode("utf-8")
        gc.collect()
        y = base64.b64encode(y)
        y = y.decode("utf-8")
        gc.collect()

        spectrum_figure_dict = self._spectrum_figure()
        spectrum_figure_dict["data"][1]["x"]["bdata"] = x
        spectrum_figure_dict["data"][1]["y"]["bdata"] = y
        spectrum_figure_dict["data"][1]["z"]["bdata"] = z

        # Stems
        SIZE_OF_DOUBLE = struct.calcsize("<d")
        x = bytearray()  # frequency
        for idx in range(N):
            x.extend(struct.pack("<3d", frequencies[idx], frequencies[idx], float("nan")))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        del frequencies
        gc.collect()
        del x[-SIZE_OF_DOUBLE:]
        x = base64.b64encode(x)
        x = x.decode("utf-8")
        gc.collect()

        z = bytearray()  # real part
        y = bytearray()  # imaginary part
        for idx in range(N):
            z.extend(struct.pack("<3d", 0.0, dft[idx].real, float("nan")))
            y.extend(struct.pack("<3d", 0.0, dft[idx].imag, float("nan")))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        del dft
        gc.collect()
        del z[-SIZE_OF_DOUBLE:]
        z = base64.b64encode(z)
        z = z.decode("utf-8")
        del y[-SIZE_OF_DOUBLE:]
        y = base64.b64encode(y)
        y = y.decode("utf-8")
        gc.collect()

        spectrum_figure_dict["data"][0]["x"]["bdata"] = x
        spectrum_figure_dict["data"][0]["y"]["bdata"] = y
        spectrum_figure_dict["data"][0]["z"]["bdata"] = z

        # signal
        s = bytearray()  # signal values
        for idx in range(N):
            s.extend(struct.pack("<d", signal[idx]))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        del signal
        gc.collect()
        s = base64.b64encode(s)
        s = s.decode("utf-8")
        gc.collect()

        t = bytearray()  # time
        for idx in range(N):
            t.extend(struct.pack("<d", p.t_start + idx * dt))
            if idx % 100 == 0:
                await asyncio.sleep(0)

        t = base64.b64encode(t)
        t = t.decode("utf-8")
        gc.collect()

        signal_figure_dict = self._signal_figure()
        signal_figure_dict["data"][0]["x"]["bdata"] = t
        signal_figure_dict["data"][0]["y"]["bdata"] = s

        self._result = {"figures": [signal_figure_dict, spectrum_figure_dict]}

    def _signal_figure(self) -> dict:
        return {
            "name": "Signal",
            "data": [
                {
                    "mode": "lines",
                    "x": {"dtype": "f8", "bdata": None},
                    "y": {"dtype": "f8", "bdata": None},
                    "type": "scatter",
                }
            ],
            "layout": {
                "template": {
                    "data": {
                        "histogram2dcontour": [
                            {
                                "type": "histogram2dcontour",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "choropleth": [{"type": "choropleth", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "histogram2d": [
                            {
                                "type": "histogram2d",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "heatmap": [
                            {
                                "type": "heatmap",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "contourcarpet": [{"type": "contourcarpet", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "contour": [
                            {
                                "type": "contour",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "surface": [
                            {
                                "type": "surface",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "mesh3d": [{"type": "mesh3d", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "scatter": [
                            {"fillpattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2}, "type": "scatter"}
                        ],
                        "parcoords": [{"type": "parcoords", "line": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}],
                        "scatterpolargl": [
                            {"type": "scatterpolargl", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "bar": [
                            {
                                "error_x": {"color": "#2a3f5f"},
                                "error_y": {"color": "#2a3f5f"},
                                "marker": {
                                    "line": {"color": "#E5ECF6", "width": 0.5},
                                    "pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2},
                                },
                                "type": "bar",
                            }
                        ],
                        "scattergeo": [
                            {"type": "scattergeo", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scatterpolar": [
                            {"type": "scatterpolar", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "histogram": [
                            {
                                "marker": {"pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2}},
                                "type": "histogram",
                            }
                        ],
                        "scattergl": [{"type": "scattergl", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}],
                        "scatter3d": [
                            {
                                "type": "scatter3d",
                                "line": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                                "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                            }
                        ],
                        "scattermap": [
                            {"type": "scattermap", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scattermapbox": [
                            {"type": "scattermapbox", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scatterternary": [
                            {"type": "scatterternary", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scattercarpet": [
                            {"type": "scattercarpet", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "carpet": [
                            {
                                "aaxis": {
                                    "endlinecolor": "#2a3f5f",
                                    "gridcolor": "white",
                                    "linecolor": "white",
                                    "minorgridcolor": "white",
                                    "startlinecolor": "#2a3f5f",
                                },
                                "baxis": {
                                    "endlinecolor": "#2a3f5f",
                                    "gridcolor": "white",
                                    "linecolor": "white",
                                    "minorgridcolor": "white",
                                    "startlinecolor": "#2a3f5f",
                                },
                                "type": "carpet",
                            }
                        ],
                        "table": [
                            {
                                "cells": {"fill": {"color": "#EBF0F8"}, "line": {"color": "white"}},
                                "header": {"fill": {"color": "#C8D4E3"}, "line": {"color": "white"}},
                                "type": "table",
                            }
                        ],
                        "barpolar": [
                            {
                                "marker": {
                                    "line": {"color": "#E5ECF6", "width": 0.5},
                                    "pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2},
                                },
                                "type": "barpolar",
                            }
                        ],
                        "pie": [{"automargin": True, "type": "pie"}],
                    },
                    "layout": {
                        "autotypenumbers": "strict",
                        "colorway": [
                            "#636efa",
                            "#EF553B",
                            "#00cc96",
                            "#ab63fa",
                            "#FFA15A",
                            "#19d3f3",
                            "#FF6692",
                            "#B6E880",
                            "#FF97FF",
                            "#FECB52",
                        ],
                        "font": {"color": "#2a3f5f"},
                        "hovermode": "closest",
                        "hoverlabel": {"align": "left"},
                        "paper_bgcolor": "white",
                        "plot_bgcolor": "#E5ECF6",
                        "polar": {
                            "bgcolor": "#E5ECF6",
                            "angularaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "radialaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                        },
                        "ternary": {
                            "bgcolor": "#E5ECF6",
                            "aaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "baxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "caxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                        },
                        "coloraxis": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                        "colorscale": {
                            "sequential": [
                                [0.0, "#0d0887"],
                                [0.1111111111111111, "#46039f"],
                                [0.2222222222222222, "#7201a8"],
                                [0.3333333333333333, "#9c179e"],
                                [0.4444444444444444, "#bd3786"],
                                [0.5555555555555556, "#d8576b"],
                                [0.6666666666666666, "#ed7953"],
                                [0.7777777777777778, "#fb9f3a"],
                                [0.8888888888888888, "#fdca26"],
                                [1.0, "#f0f921"],
                            ],
                            "sequentialminus": [
                                [0.0, "#0d0887"],
                                [0.1111111111111111, "#46039f"],
                                [0.2222222222222222, "#7201a8"],
                                [0.3333333333333333, "#9c179e"],
                                [0.4444444444444444, "#bd3786"],
                                [0.5555555555555556, "#d8576b"],
                                [0.6666666666666666, "#ed7953"],
                                [0.7777777777777778, "#fb9f3a"],
                                [0.8888888888888888, "#fdca26"],
                                [1.0, "#f0f921"],
                            ],
                            "diverging": [
                                [0, "#8e0152"],
                                [0.1, "#c51b7d"],
                                [0.2, "#de77ae"],
                                [0.3, "#f1b6da"],
                                [0.4, "#fde0ef"],
                                [0.5, "#f7f7f7"],
                                [0.6, "#e6f5d0"],
                                [0.7, "#b8e186"],
                                [0.8, "#7fbc41"],
                                [0.9, "#4d9221"],
                                [1, "#276419"],
                            ],
                        },
                        "xaxis": {
                            "gridcolor": "white",
                            "linecolor": "white",
                            "ticks": "",
                            "title": {"standoff": 15},
                            "zerolinecolor": "white",
                            "automargin": True,
                            "zerolinewidth": 2,
                        },
                        "yaxis": {
                            "gridcolor": "white",
                            "linecolor": "white",
                            "ticks": "",
                            "title": {"standoff": 15},
                            "zerolinecolor": "white",
                            "automargin": True,
                            "zerolinewidth": 2,
                        },
                        "scene": {
                            "xaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                            "yaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                            "zaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                        },
                        "shapedefaults": {"line": {"color": "#2a3f5f"}},
                        "annotationdefaults": {"arrowcolor": "#2a3f5f", "arrowhead": 0, "arrowwidth": 1},
                        "geo": {
                            "bgcolor": "white",
                            "landcolor": "#E5ECF6",
                            "subunitcolor": "white",
                            "showland": True,
                            "showlakes": True,
                            "lakecolor": "white",
                        },
                        "title": {"x": 0.05},
                        "mapbox": {"style": "light"},
                    },
                },
                "xaxis": {"title": {"text": "t, s"}},
                "yaxis": {"title": {"text": "Level"}},
            },
        }

    def errormsg(self) -> str:
        return self._error

    def result(self) -> dict:
        assert self._result is not None
        return self._result

    def _spectrum_figure(self) -> dict:
        return {
            "name": "Fourier transform",
            "data": [
                {
                    "line": {"color": "#1f77b4", "width": 2},
                    "mode": "lines",
                    "showlegend": False,
                    "x": {"dtype": "f8", "bdata": None},
                    "y": {"dtype": "f8", "bdata": None},
                    "z": {"dtype": "f8", "bdata": None},
                    "type": "scatter3d",
                },
                {
                    "line": {"color": "#1f77b4", "width": 3},
                    "marker": {"color": "#1f77b4", "size": 5},
                    "mode": "lines+markers",
                    "showlegend": False,
                    "x": {"dtype": "f8", "bdata": None},
                    "y": {"dtype": "f8", "bdata": None},
                    "z": {"dtype": "f8", "bdata": None},
                    "type": "scatter3d",
                },
            ],
            "layout": {
                "template": {
                    "data": {
                        "histogram2dcontour": [
                            {
                                "type": "histogram2dcontour",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "choropleth": [{"type": "choropleth", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "histogram2d": [
                            {
                                "type": "histogram2d",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "heatmap": [
                            {
                                "type": "heatmap",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "contourcarpet": [{"type": "contourcarpet", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "contour": [
                            {
                                "type": "contour",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "surface": [
                            {
                                "type": "surface",
                                "colorbar": {"outlinewidth": 0, "ticks": ""},
                                "colorscale": [
                                    [0.0, "#0d0887"],
                                    [0.1111111111111111, "#46039f"],
                                    [0.2222222222222222, "#7201a8"],
                                    [0.3333333333333333, "#9c179e"],
                                    [0.4444444444444444, "#bd3786"],
                                    [0.5555555555555556, "#d8576b"],
                                    [0.6666666666666666, "#ed7953"],
                                    [0.7777777777777778, "#fb9f3a"],
                                    [0.8888888888888888, "#fdca26"],
                                    [1.0, "#f0f921"],
                                ],
                            }
                        ],
                        "mesh3d": [{"type": "mesh3d", "colorbar": {"outlinewidth": 0, "ticks": ""}}],
                        "scatter": [
                            {"fillpattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2}, "type": "scatter"}
                        ],
                        "parcoords": [{"type": "parcoords", "line": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}],
                        "scatterpolargl": [
                            {"type": "scatterpolargl", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "bar": [
                            {
                                "error_x": {"color": "#2a3f5f"},
                                "error_y": {"color": "#2a3f5f"},
                                "marker": {
                                    "line": {"color": "#E5ECF6", "width": 0.5},
                                    "pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2},
                                },
                                "type": "bar",
                            }
                        ],
                        "scattergeo": [
                            {"type": "scattergeo", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scatterpolar": [
                            {"type": "scatterpolar", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "histogram": [
                            {
                                "marker": {"pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2}},
                                "type": "histogram",
                            }
                        ],
                        "scattergl": [{"type": "scattergl", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}],
                        "scatter3d": [
                            {
                                "type": "scatter3d",
                                "line": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                                "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                            }
                        ],
                        "scattermap": [
                            {"type": "scattermap", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scattermapbox": [
                            {"type": "scattermapbox", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scatterternary": [
                            {"type": "scatterternary", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "scattercarpet": [
                            {"type": "scattercarpet", "marker": {"colorbar": {"outlinewidth": 0, "ticks": ""}}}
                        ],
                        "carpet": [
                            {
                                "aaxis": {
                                    "endlinecolor": "#2a3f5f",
                                    "gridcolor": "white",
                                    "linecolor": "white",
                                    "minorgridcolor": "white",
                                    "startlinecolor": "#2a3f5f",
                                },
                                "baxis": {
                                    "endlinecolor": "#2a3f5f",
                                    "gridcolor": "white",
                                    "linecolor": "white",
                                    "minorgridcolor": "white",
                                    "startlinecolor": "#2a3f5f",
                                },
                                "type": "carpet",
                            }
                        ],
                        "table": [
                            {
                                "cells": {"fill": {"color": "#EBF0F8"}, "line": {"color": "white"}},
                                "header": {"fill": {"color": "#C8D4E3"}, "line": {"color": "white"}},
                                "type": "table",
                            }
                        ],
                        "barpolar": [
                            {
                                "marker": {
                                    "line": {"color": "#E5ECF6", "width": 0.5},
                                    "pattern": {"fillmode": "overlay", "size": 10, "solidity": 0.2},
                                },
                                "type": "barpolar",
                            }
                        ],
                        "pie": [{"automargin": True, "type": "pie"}],
                    },
                    "layout": {
                        "autotypenumbers": "strict",
                        "colorway": [
                            "#636efa",
                            "#EF553B",
                            "#00cc96",
                            "#ab63fa",
                            "#FFA15A",
                            "#19d3f3",
                            "#FF6692",
                            "#B6E880",
                            "#FF97FF",
                            "#FECB52",
                        ],
                        "font": {"color": "#2a3f5f"},
                        "hovermode": "closest",
                        "hoverlabel": {"align": "left"},
                        "paper_bgcolor": "white",
                        "plot_bgcolor": "#E5ECF6",
                        "polar": {
                            "bgcolor": "#E5ECF6",
                            "angularaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "radialaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                        },
                        "ternary": {
                            "bgcolor": "#E5ECF6",
                            "aaxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "baxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                            "caxis": {"gridcolor": "white", "linecolor": "white", "ticks": ""},
                        },
                        "coloraxis": {"colorbar": {"outlinewidth": 0, "ticks": ""}},
                        "colorscale": {
                            "sequential": [
                                [0.0, "#0d0887"],
                                [0.1111111111111111, "#46039f"],
                                [0.2222222222222222, "#7201a8"],
                                [0.3333333333333333, "#9c179e"],
                                [0.4444444444444444, "#bd3786"],
                                [0.5555555555555556, "#d8576b"],
                                [0.6666666666666666, "#ed7953"],
                                [0.7777777777777778, "#fb9f3a"],
                                [0.8888888888888888, "#fdca26"],
                                [1.0, "#f0f921"],
                            ],
                            "sequentialminus": [
                                [0.0, "#0d0887"],
                                [0.1111111111111111, "#46039f"],
                                [0.2222222222222222, "#7201a8"],
                                [0.3333333333333333, "#9c179e"],
                                [0.4444444444444444, "#bd3786"],
                                [0.5555555555555556, "#d8576b"],
                                [0.6666666666666666, "#ed7953"],
                                [0.7777777777777778, "#fb9f3a"],
                                [0.8888888888888888, "#fdca26"],
                                [1.0, "#f0f921"],
                            ],
                            "diverging": [
                                [0, "#8e0152"],
                                [0.1, "#c51b7d"],
                                [0.2, "#de77ae"],
                                [0.3, "#f1b6da"],
                                [0.4, "#fde0ef"],
                                [0.5, "#f7f7f7"],
                                [0.6, "#e6f5d0"],
                                [0.7, "#b8e186"],
                                [0.8, "#7fbc41"],
                                [0.9, "#4d9221"],
                                [1, "#276419"],
                            ],
                        },
                        "xaxis": {
                            "gridcolor": "white",
                            "linecolor": "white",
                            "ticks": "",
                            "title": {"standoff": 15},
                            "zerolinecolor": "white",
                            "automargin": True,
                            "zerolinewidth": 2,
                        },
                        "yaxis": {
                            "gridcolor": "white",
                            "linecolor": "white",
                            "ticks": "",
                            "title": {"standoff": 15},
                            "zerolinecolor": "white",
                            "automargin": True,
                            "zerolinewidth": 2,
                        },
                        "scene": {
                            "xaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                            "yaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                            "zaxis": {
                                "backgroundcolor": "#E5ECF6",
                                "gridcolor": "white",
                                "linecolor": "white",
                                "showbackground": True,
                                "ticks": "",
                                "zerolinecolor": "white",
                                "gridwidth": 2,
                            },
                        },
                        "shapedefaults": {"line": {"color": "#2a3f5f"}},
                        "annotationdefaults": {"arrowcolor": "#2a3f5f", "arrowhead": 0, "arrowwidth": 1},
                        "geo": {
                            "bgcolor": "white",
                            "landcolor": "#E5ECF6",
                            "subunitcolor": "white",
                            "showland": True,
                            "showlakes": True,
                            "lakecolor": "white",
                        },
                        "title": {"x": 0.05},
                        "mapbox": {"style": "light"},
                    },
                },
                "scene": {
                    "xaxis": {"title": {"text": "f, Hz"}},
                    "yaxis": {"title": {"text": "Im(f)"}},
                    "zaxis": {"title": {"text": "Re(f)"}},
                },
            },
        }
