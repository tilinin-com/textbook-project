"""Complex-exponent job: evaluates f(t) = magnitude*e^{i(2*pi*freq*t + phase)} + shift.

Pure math, no IO. Renders a single Scatter3d helix (x=t, y=Re, z=Im). See
requirements/jobs.md *complex_exponent*.
"""

from __future__ import annotations

import asyncio
import struct
import base64

from math import pi, sin, cos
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
        steps = int((p.t_max - p.t_min + 0.5 * p.t_step) / p.t_step)
        t = bytearray()
        f_real = bytearray()
        f_imag = bytearray()
        for i in range(steps):
            t_current = p.t_min + i * p.t_step
            arg_current = 2 * pi * p.frequency * t_current + p.phase
            f_real_current = p.magnitude * cos(arg_current) + p.shift_value.real
            f_imag_current = p.magnitude * sin(arg_current) + p.shift_value.imag
            t.extend(struct.pack("<d", t_current))
            f_real.extend(struct.pack("<d", f_real_current))
            f_imag.extend(struct.pack("<d", f_imag_current))
            if i % 100 == 0:
                await asyncio.sleep(0)

        figure_dict = self._figure_dict()

        t = base64.b64encode(t)
        t = t.decode("utf-8")
        figure_dict["data"][0]["x"]["bdata"] = t

        f_real = base64.b64encode(f_real)
        f_real = f_real.decode("utf-8")
        figure_dict["data"][0]["y"]["bdata"] = f_real

        f_imag = base64.b64encode(f_imag)
        f_imag = f_imag.decode("utf-8")
        figure_dict["data"][0]["z"]["bdata"] = f_imag

        self._result = {"figures": [figure_dict]}

    def errormsg(self) -> str:
        return self._error

    def result(self) -> dict:
        assert self._result is not None
        return self._result

    def _figure_dict(self) -> dict:
        return {
            "name": "Complex exponent",
            "data": [
                {
                    "mode": "lines",
                    "x": { "dtype": "f8", "bdata": None },
                    "y": { "dtype": "f8", "bdata": None },
                    "z": { "dtype": "f8", "bdata": None },
                    "type": "scatter3d"
                }
            ],
            "layout": {
                "scene": {
                    "xaxis": { "title": { "text": "t" } },
                    "yaxis": { "title": { "text": "Re(f(t))" } },
                    "zaxis": { "title": { "text": "Im(f(t))" } }
                },
                "template": {
                    "data": {
                        "histogram2dcontour": [
                            {
                                "type": "histogram2dcontour",
                                "colorbar": { "outlinewidth": 0, "ticks": "" },
                                "colorscale": [
                                [ 0.0, "#0d0887" ],
                                [ 0.1111111111111111, "#46039f" ],
                                [ 0.2222222222222222, "#7201a8" ],
                                [ 0.3333333333333333, "#9c179e" ],
                                [ 0.4444444444444444, "#bd3786" ],
                                [ 0.5555555555555556, "#d8576b" ],
                                [ 0.6666666666666666, "#ed7953" ],
                                [ 0.7777777777777778, "#fb9f3a" ],
                                [ 0.8888888888888888, "#fdca26" ],
                                [ 1.0, "#f0f921" ]
                                ]
                            }
                        ],
                        "choropleth": [
                            {
                                "type": "choropleth",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                }
                            }
                        ],
                        "histogram2d": [
                            {
                                "type": "histogram2d",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                },
                                "colorscale": [
                                    [ 0.0, "#0d0887" ],
                                    [ 0.2222222222222222, "#7201a8" ],
                                    [ 0.3333333333333333, "#9c179e" ],
                                    [ 0.4444444444444444, "#bd3786" ],
                                    [ 0.5555555555555556, "#d8576b" ],
                                    [ 0.6666666666666666, "#ed7953" ],
                                    [ 0.7777777777777778, "#fb9f3a" ],
                                    [ 0.8888888888888888, "#fdca26" ],
                                    [ 1.0, "#f0f921" ]
                                ]
                            }
                        ],
                        "heatmap": [
                            {
                                "type": "heatmap",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                },
                                "colorscale": [
                                    [ 0.0, "#0d0887" ],
                                    [ 0.1111111111111111, "#46039f" ],
                                    [ 0.2222222222222222, "#7201a8" ],
                                    [ 0.3333333333333333, "#9c179e" ],
                                    [ 0.4444444444444444, "#bd3786" ],
                                    [ 0.5555555555555556, "#d8576b" ],
                                    [ 0.6666666666666666, "#ed7953" ],
                                    [ 0.7777777777777778, "#fb9f3a" ],
                                    [ 0.8888888888888888, "#fdca26" ],
                                    [ 1.0, "#f0f921" ]
                                ]
                            }
                        ],
                        "contourcarpet": [
                            {
                                "type": "contourcarpet",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                }
                            }
                        ],
                        "contour": [
                            {
                                "type": "contour",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                },
                                "colorscale": [
                                    [ 0.0, "#0d0887" ],
                                    [ 0.1111111111111111, "#46039f" ],
                                    [ 0.2222222222222222, "#7201a8" ],
                                    [ 0.3333333333333333, "#9c179e" ],
                                    [ 0.4444444444444444, "#bd3786" ],
                                    [ 0.5555555555555556, "#d8576b" ],
                                    [ 0.6666666666666666, "#ed7953" ],
                                    [ 0.7777777777777778, "#fb9f3a" ],
                                    [ 0.8888888888888888, "#fdca26" ],
                                    [ 1.0, "#f0f921" ]
                                ]
                            }
                        ],
                        "surface": [
                            {
                                "type": "surface",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                },
                                "colorscale": [
                                    [ 0.0, "#0d0887" ],
                                    [ 0.1111111111111111, "#46039f" ],
                                    [ 0.2222222222222222, "#7201a8" ],
                                    [ 0.3333333333333333, "#9c179e" ],
                                    [ 0.4444444444444444, "#bd3786" ],
                                    [ 0.5555555555555556, "#d8576b" ],
                                    [ 0.6666666666666666, "#ed7953" ],
                                    [ 0.7777777777777778, "#fb9f3a" ],
                                    [ 0.8888888888888888, "#fdca26" ],
                                    [ 1.0, "#f0f921" ]
                                ]
                            }
                        ],
                        "mesh3d": [
                            {
                                "type": "mesh3d",
                                "colorbar": {
                                    "outlinewidth": 0,
                                    "ticks": ""
                                }
                            }
                        ],
                        "scatter": [
                            {
                                "fillpattern": {
                                    "fillmode": "overlay",
                                    "size": 10,
                                    "solidity": 0.2
                                },
                                "type": "scatter"
                            }
                        ],
                        "parcoords": [
                            {
                                "type": "parcoords",
                                "line": {
                                    "colorbar": {
                                        "outlinewidth": 0,
                                        "ticks": ""
                                    }
                                }
                            }
                        ],
                        "scatterpolargl": [
                        {
                            "type": "scatterpolargl",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "bar": [
                        {
                            "error_x": {
                            "color": "#2a3f5f"
                            },
                            "error_y": {
                            "color": "#2a3f5f"
                            },
                            "marker": {
                            "line": {
                                "color": "#E5ECF6",
                                "width": 0.5
                            },
                            "pattern": {
                                "fillmode": "overlay",
                                "size": 10,
                                "solidity": 0.2
                            }
                            },
                            "type": "bar"
                        }
                        ],
                        "scattergeo": [
                        {
                            "type": "scattergeo",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scatterpolar": [
                        {
                            "type": "scatterpolar",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "histogram": [
                        {
                            "marker": {
                            "pattern": {
                                "fillmode": "overlay",
                                "size": 10,
                                "solidity": 0.2
                            }
                            },
                            "type": "histogram"
                        }
                        ],
                        "scattergl": [
                        {
                            "type": "scattergl",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scatter3d": [
                        {
                            "type": "scatter3d",
                            "line": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            },
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scattermap": [
                        {
                            "type": "scattermap",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scattermapbox": [
                        {
                            "type": "scattermapbox",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scatterternary": [
                        {
                            "type": "scatterternary",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "scattercarpet": [
                        {
                            "type": "scattercarpet",
                            "marker": {
                            "colorbar": {
                                "outlinewidth": 0,
                                "ticks": ""
                            }
                            }
                        }
                        ],
                        "carpet": [
                        {
                            "aaxis": {
                            "endlinecolor": "#2a3f5f",
                            "gridcolor": "white",
                            "linecolor": "white",
                            "minorgridcolor": "white",
                            "startlinecolor": "#2a3f5f"
                            },
                            "baxis": {
                            "endlinecolor": "#2a3f5f",
                            "gridcolor": "white",
                            "linecolor": "white",
                            "minorgridcolor": "white",
                            "startlinecolor": "#2a3f5f"
                            },
                            "type": "carpet"
                        }
                        ],
                        "table": [
                        {
                            "cells": {
                            "fill": {
                                "color": "#EBF0F8"
                            },
                            "line": {
                                "color": "white"
                            }
                            },
                            "header": {
                            "fill": {
                                "color": "#C8D4E3"
                            },
                            "line": {
                                "color": "white"
                            }
                            },
                            "type": "table"
                        }
                        ],
                        "barpolar": [
                        {
                            "marker": {
                            "line": {
                                "color": "#E5ECF6",
                                "width": 0.5
                            },
                            "pattern": {
                                "fillmode": "overlay",
                                "size": 10,
                                "solidity": 0.2
                            }
                            },
                            "type": "barpolar"
                        }
                        ],
                        "pie": [
                        {
                            "automargin": True,
                            "type": "pie"
                        }
                    ]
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
                    "#FECB52"
                    ],
                    "font": {
                    "color": "#2a3f5f"
                    },
                    "hovermode": "closest",
                    "hoverlabel": {
                    "align": "left"
                    },
                    "paper_bgcolor": "white",
                    "plot_bgcolor": "#E5ECF6",
                    "polar": {
                    "bgcolor": "#E5ECF6",
                    "angularaxis": {
                        "gridcolor": "white",
                        "linecolor": "white",
                        "ticks": ""
                    },
                    "radialaxis": {
                        "gridcolor": "white",
                        "linecolor": "white",
                        "ticks": ""
                    }
                    },
                    "ternary": {
                    "bgcolor": "#E5ECF6",
                    "aaxis": {
                        "gridcolor": "white",
                        "linecolor": "white",
                        "ticks": ""
                    },
                    "baxis": {
                        "gridcolor": "white",
                        "linecolor": "white",
                        "ticks": ""
                    },
                    "caxis": {
                        "gridcolor": "white",
                        "linecolor": "white",
                        "ticks": ""
                    }
                    },
                    "coloraxis": {
                    "colorbar": {
                        "outlinewidth": 0,
                        "ticks": ""
                    }
                    },
                    "colorscale": {
                    "sequential": [
                        [
                        0.0,
                        "#0d0887"
                        ],
                        [
                        0.1111111111111111,
                        "#46039f"
                        ],
                        [
                        0.2222222222222222,
                        "#7201a8"
                        ],
                        [
                        0.3333333333333333,
                        "#9c179e"
                        ],
                        [
                        0.4444444444444444,
                        "#bd3786"
                        ],
                        [
                        0.5555555555555556,
                        "#d8576b"
                        ],
                        [
                        0.6666666666666666,
                        "#ed7953"
                        ],
                        [
                        0.7777777777777778,
                        "#fb9f3a"
                        ],
                        [
                        0.8888888888888888,
                        "#fdca26"
                        ],
                        [
                        1.0,
                        "#f0f921"
                        ]
                    ],
                    "sequentialminus": [
                        [
                        0.0,
                        "#0d0887"
                        ],
                        [
                        0.1111111111111111,
                        "#46039f"
                        ],
                        [
                        0.2222222222222222,
                        "#7201a8"
                        ],
                        [
                        0.3333333333333333,
                        "#9c179e"
                        ],
                        [
                        0.4444444444444444,
                        "#bd3786"
                        ],
                        [
                        0.5555555555555556,
                        "#d8576b"
                        ],
                        [
                        0.6666666666666666,
                        "#ed7953"
                        ],
                        [
                        0.7777777777777778,
                        "#fb9f3a"
                        ],
                        [
                        0.8888888888888888,
                        "#fdca26"
                        ],
                        [
                        1.0,
                        "#f0f921"
                        ]
                    ],
                    "diverging": [
                        [
                        0,
                        "#8e0152"
                        ],
                        [
                        0.1,
                        "#c51b7d"
                        ],
                        [
                        0.2,
                        "#de77ae"
                        ],
                        [
                        0.3,
                        "#f1b6da"
                        ],
                        [
                        0.4,
                        "#fde0ef"
                        ],
                        [
                        0.5,
                        "#f7f7f7"
                        ],
                        [
                        0.6,
                        "#e6f5d0"
                        ],
                        [
                        0.7,
                        "#b8e186"
                        ],
                        [
                        0.8,
                        "#7fbc41"
                        ],
                        [
                        0.9,
                        "#4d9221"
                        ],
                        [
                        1,
                        "#276419"
                        ]
                    ]
                    },
                    "xaxis": {
                    "gridcolor": "white",
                    "linecolor": "white",
                    "ticks": "",
                    "title": {
                        "standoff": 15
                    },
                    "zerolinecolor": "white",
                    "automargin": True,
                    "zerolinewidth": 2
                    },
                    "yaxis": {
                    "gridcolor": "white",
                    "linecolor": "white",
                    "ticks": "",
                    "title": {
                        "standoff": 15
                    },
                    "zerolinecolor": "white",
                    "automargin": True,
                    "zerolinewidth": 2
                    },
                    "scene": {
                    "xaxis": {
                        "backgroundcolor": "#E5ECF6",
                        "gridcolor": "white",
                        "linecolor": "white",
                        "showbackground": True,
                        "ticks": "",
                        "zerolinecolor": "white",
                        "gridwidth": 2
                    },
                    "yaxis": {
                        "backgroundcolor": "#E5ECF6",
                        "gridcolor": "white",
                        "linecolor": "white",
                        "showbackground": True,
                        "ticks": "",
                        "zerolinecolor": "white",
                        "gridwidth": 2
                    },
                    "zaxis": {
                        "backgroundcolor": "#E5ECF6",
                        "gridcolor": "white",
                        "linecolor": "white",
                        "showbackground": True,
                        "ticks": "",
                        "zerolinecolor": "white",
                        "gridwidth": 2
                    }
                    },
                    "shapedefaults": {
                    "line": {
                        "color": "#2a3f5f"
                    }
                    },
                    "annotationdefaults": {
                    "arrowcolor": "#2a3f5f",
                    "arrowhead": 0,
                    "arrowwidth": 1
                    },
                    "geo": {
                    "bgcolor": "white",
                    "landcolor": "#E5ECF6",
                    "subunitcolor": "white",
                    "showland": True,
                    "showlakes": True,
                    "lakecolor": "white"
                    },
                    "title": {
                    "x": 0.05
                    },
                    "mapbox": {
                    "style": "light"
                    }
                }
                }
            }
            }
