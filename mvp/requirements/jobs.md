# Jobs

This document defines how textbook-project organizes job-type computations: the universal workhorse job-class interface, the result-document format that every computation produces, the shared validation contract between gate and workhorse, and the per-job-type specifications (input schema, computation, result figures). It is referenced from [`requirements.md`](./requirements.md).

# Job architecture

Each job type is implemented (in workhorse) as a separate class named accordingly (e.g. `FourierTransform` for `type: fourier_transform`). The classes live in `services/workhorse/jobs/` — one file per class, imported once on application startup into a `JOB_CLASSES: dict[str, type]` registry that mirrors the `SCHEMAS` registry from `project_library/schemas/` (see *Validation contract* below).

Workhorse's per-row processing loop:

* deserialize `input` JSON (that comes from the database);
* look up the schema in `SCHEMAS[row["type"]]`. If the lookup raises `KeyError` — the type was removed from the registry (or was never installed) between gate's insert and this read — finalize the row as `status='error'` with `result={"error": "unknown type: <X>"}` (where `<X>` is the row's raw `type` string), `pgmq.delete` the message, increment `workhorse_messages_processed_total{type=<X>, outcome="error"}`, and continue;
* otherwise, **re-validate** the deserialized dict via `parse_into(SCHEMAS[type], dict)` — this enforces the tolerant-reader rule (unknown fields silently dropped, missing required fields cause `ValidationError`); on failure, finalize the row as `status='error'` with `result={"error": str(e)}` and continue;
* determine the effective per-job timeout from the validated schema and set the pgmq visibility timeout accordingly;
* look up the job class in `JOB_CLASSES[type]` and construct it, passing the validated schema instance into the constructor;
* run `object.compute()` wrapped in `asyncio.wait_for(..., timeout=effective_timeout)`;
* the job object **NEVER** communicates with the database, network, filesystem, or any external resource — it is a pure local data transformation (primarily pure math). This makes jobs trivially unit-testable in isolation;
* if `object.errormsg()` returns a non-empty string, this is an error: set `status='error'` and `result={"error": object.errormsg()}`;
* if no error, set `status='done'` and `result=object.result()`;
* loop to the next pgmq message.

**Cardinality caveat on unknown-type errors.** Because the missing-type path emits `workhorse_messages_processed_total` with the row's raw `type` string as the `type` label value, an adversarial direct SQL insert with a garbage `type` could push unbounded label values into the metric. The project deliberately accepts this — the bogus value is human-visible in alert queries (`{type="some_typo"}` immediately points to the offending row class). See [`observability.md`](./observability.md) *Cardinality discipline*.

It is mandatory for each job class to implement `compute()`, `errormsg()`, and `result()` methods.

# Result document format

Every successful computation in workhorse produces a JSON document of the form:

```json
{
  "figures": [
    { "name": "<plot label>", "data": [...], "layout": {...} }
  ]
}
```

Each element of the `figures` array is a Plotly figure JSON document (`{"data": [...], "layout": {...}}` — the shape `plotly.js` accepts directly) plus a `name` string labelling the plot's purpose (`"Signal"`, `"Fourier transform"`, `"Complex exponent"`, etc.). Workhorse decides the names. The `figures` array always contains at least one entry, and the `name` field is mandatory on every entry (it is hidden in the popup when `figures.length === 1` but still stored).

## `result()` return shape

Each job's `result()` returns the **full** `{"figures": [...]}` dict — **not** just the list, **not** a JSON string. Each figure entry has the shape `{"name": <str>, **fig.to_dict()}`, i.e. a `name` plus the Plotly figure JSON that `plotly.js` accepts directly. The workhorse processing loop is the **sole** place where `json.dumps` runs before the DB write.

## Server-side production and browser-side rendering

Server side: workhorse builds each figure with `plotly.graph_objects` and stores `{"figures": [{"name": ..., **fig.to_dict()}, ...]}` in the `result` column. Reception serves the vendored `plotly.min.js` and renders one `<div>` per figure inside the popup, each via its own `Plotly.newPlot` call. The exact layout rules (single-figure vs multi-figure, where the `name` header appears) are defined in [`workflows.md`](./workflows.md) *Result popup rendering*.

## Failure case

When `status == 'error'`, `result` is instead `{"error": "<description>"}` (no `figures` field) and reception displays the message as plain text in the popup. The error result is **not** a Plotly figure document.

# Validation contract

Gate must validate inbound YAML/JSON; workhorse must re-validate the same input when it reads the row from the database. To prevent drift between the two, the per-job-type schema lives in **one** place: `services/project_library/schemas/`. Both services consume it from there.

## Layout

```
services/project_library/schemas/
  __init__.py                # exports ValidationError, parse_into, SCHEMAS, JobBase
  _base.py                   # JobBase: cross-type fields (name, max_processing_time)
  complex_exponent.py        # ComplexExponentSchema (inherits JobBase)
  fourier_transform.py       # FourierTransformSchema (inherits JobBase)
```

## Mechanism

Each schema is a stdlib `@dataclass` with explicit field types and defaults, plus a `__post_init__` method that runs the validation rules in order and raises `ValidationError(<spec-exact wording>)` on the first failed rule. Stdlib only — no Pydantic, no attrs, no external dependency.

Why dataclasses + `__post_init__`:

* Pure stdlib — adds nothing to any service's `requirements.txt`.
* Every type check is explicit `isinstance` (cleanly handles the spec's "booleans are rejected" rule by testing `isinstance(x, bool)` before `isinstance(x, (int, float))`, since `bool` is a subclass of `int` in Python).
* Validator code is plain Python, readable line-by-line, no metaprogramming.
* Error messages are spec-exact: each `raise ValidationError(...)` uses the same wording that appears in the per-job-type *Validation* list below. Diff visibility is trivial.

## Cross-type fields: `JobBase`

Fields that exist on **every** job type — `name` and `max_processing_time` — live on a shared `JobBase` `@dataclass` in `services/project_library/schemas/_base.py`. Every concrete `*Schema` inherits from `JobBase`, and its `__post_init__` calls `super().__post_init__()` first so the cross-type rules apply uniformly before the per-type rules run.

`name` rules:

* must be a `str`;
* after `.strip()` must be non-empty;
* max length 200 characters;
* no other character restrictions.

`max_processing_time` rules (optional, default `None`):

* must be `int` or `float` — booleans are rejected via an explicit `isinstance(x, bool)` pre-check, because in Python `bool` is a subclass of `int`;
* must be finite (`math.isfinite`);
* must be strictly positive. No upper bound.

`type` is **not** a `JobBase` field — gate dispatches on it *before* `parse_into` (see *How gate consumes it* below), and workhorse already has it via `row["type"]`. Type validation collapses three failure modes — missing `type` key, `type: null`, unknown value — into a single `400 {"error": "unknown or missing type"}` response. This is intentional: it keeps gate's dispatch a single `try / except KeyError`.

## Helper function and error class

A single helper in `project_library/schemas/__init__.py` consolidates the "tolerant reader" behavior:

```python
from dataclasses import fields

class ValidationError(ValueError):
    """Raised by any project_library/schemas validator. Gate maps this to 400."""

def parse_into(cls, data: dict):
    """Construct a schema dataclass from a dict, ignoring unknown keys."""
    known = {f.name for f in fields(cls)}
    filtered = {k: v for k, v in data.items() if k in known}
    try:
        return cls(**filtered)
    except TypeError as e:
        # missing required field — TypeError message names which one
        raise ValidationError(str(e)) from e
```

Tolerant-reader behavior:

* **Unknown keys** in the input dict are silently filtered before construction.
* **Missing required fields** raise `ValidationError` (via `TypeError` → `ValidationError` conversion).
* **Type or value errors** raise `ValidationError` from `__post_init__`.

## Registry

```python
# project_library/schemas/__init__.py (continued)
from .complex_exponent import ComplexExponentSchema
from .fourier_transform import FourierTransformSchema

SCHEMAS: dict[str, type] = {
    "complex_exponent": ComplexExponentSchema,
    "fourier_transform": FourierTransformSchema,
}
```

## How gate consumes it

```python
from project_library.schemas import SCHEMAS, ValidationError, parse_into

try:
    schema_cls = SCHEMAS[payload.get("type")]
    params = parse_into(schema_cls, payload)
except KeyError:
    return web.json_response({"error": "unknown or missing type"}, status=400)
except ValidationError as e:
    return web.json_response({"error": str(e)}, status=400)

# params is now a fully-validated schema instance; proceed with insert + enqueue
```

## How workhorse consumes it

```python
from project_library.schemas import SCHEMAS, ValidationError, parse_into

raw_input = json.loads(row["input"])
schema_cls = SCHEMAS[row["type"]]
try:
    params = parse_into(schema_cls, raw_input)
except ValidationError as e:
    # gate already validated; this should never trip — but defense in depth
    return finalize_error(row, str(e))

job = JOB_CLASSES[row["type"]](params)
await asyncio.wait_for(job.compute(), timeout=effective_timeout)
```

## Why two layers of validation

Gate validates synchronously at submit time so the user gets immediate `400` feedback. Workhorse re-validates because:

* `data.input` is stored as opaque text and nothing prevents direct SQL modification;
* schemas may evolve across rolling deployments — a row inserted under the old schema gets read by workhorse under the new schema;
* pure defense in depth: the cost of re-running validators is microseconds, the cost of an invalid input reaching `compute()` is a hard crash without a clean error.

A re-validation failure in workhorse counts toward the existing `workhorse_messages_processed_total{outcome="error"}` metric (see [`observability.md`](./observability.md)). It does NOT get a dedicated counter — if it ever becomes common, the existing counter will surface it, and the per-row `ERROR` log line will name the failing rule.

Workhorse emits its validation log lines under the logger name `workhorse.validate.<type>` (e.g. `workhorse.validate.fourier_transform`), mirroring gate's `gate.validators.<type>` convention.

# Job types

## `complex_exponent`

YAML(or equal json) submission format:

```yaml
type: complex_exponent
name: some name
magnitude: 1.5             # real
shift: "1+2j"              # complex; either a quoted string parseable by Python's
                           # complex() (e.g. "1+2j", "1.5", "-3-4j"), OR a bare YAML
                           # number (treated as the real part, imaginary part = 0)
frequency: 2.0             # real
phase: 0.5                 # real, radians
t_min: 0.0                 # mandatory; real
t_max: 5.0                 # mandatory; real, strictly greater than t_min
t_step: 0.01               # mandatory; positive, strictly less than (t_max - t_min)
max_processing_time: 10    # OPTIONAL; positive seconds. Falls back to
                           # WORKHORSE_DEFAULT_PROCESSING_TIMEOUT if omitted.
```

The author of the YAML(or json) is responsible for choosing `t_min`, `t_max`, and `t_step` appropriately for the rendered plot, and for setting `max_processing_time` when the expected wall-time exceeds the default.

**Validation** (performed by gate; on the first failed rule it returns `400 {"error": "<message>"}`):

* `name` (inherited from `JobBase`) — see *Cross-type fields*;
* `max_processing_time` (inherited from `JobBase`) — see *Cross-type fields*;
* `magnitude` must be a finite real number (booleans rejected via explicit `isinstance(x, bool)` pre-check);
* `shift` must be either a finite real number (bare YAML number, imaginary part 0) or a quoted string parseable by Python's `complex()` (e.g. `"1+2j"`, `"-3-4j"`, `"1.5"`); the resulting complex must be fully finite (both real and imaginary parts);
* `frequency`, `phase` — each must be a finite real number;
* `t_min`, `t_max`, `t_step` — each is mandatory and must be a finite real number;
* `t_max` must be **strictly greater** than `t_min`;
* `t_step` must be **strictly positive** and **strictly less than** `(t_max - t_min)`.

Computation:

\[ f(t) = \text{magnitude} \cdot e^{\,i\,(2\pi \cdot \text{frequency} \cdot t + \text{phase})} + \text{shift} \]

sampled at `t = t_min, t_min + t_step, t_min + 2*t_step, …, t_max`. Implemented with `numpy.arange(t_min, t_max + 0.5*t_step, t_step)` so the final sample at `t_max` is always included up to floating-point tolerance.

Result: `result.figures` is a single-element list with `name: "Complex exponent"`. The figure is a single Plotly `Scatter3d` trace with `mode = 'lines'`, axes mapped as:

* `x = t`,
* `y = Re(f(t))`,
* `z = Im(f(t))`.

Default Plotly 3D camera. With this mapping the trace appears on screen as a helix (which it literally is). Because `figures.length === 1`, the popup hides the `name`.

## `fourier_transform`

Computes the discrete Fourier transform of a real-valued, uniformly-sampled signal and renders the input signal alongside its complex spectrum in 3D.

YAML(or equal json) submission format:

```yaml
type: fourier_transform
name: some name
signal: [x1, x2, ..., xn]   # mandatory; list of finite real numbers; n >= 2
sample_rate: 44100          # mandatory IFF t_step is absent; positive number, Hz
t_step: 2.27e-5             # mandatory IFF sample_rate is absent; positive number, seconds.
                            # Specify EXACTLY ONE of sample_rate or t_step.
t_start: 0.0                # OPTIONAL; finite real, default 0.0. Time coordinate of signal[0].
window: none                # OPTIONAL; one of {none, hann, hamming, blackman, bartlett}.
                            # Default: none. NumPy-native only; no scipy dependency.
detrend: false              # OPTIONAL; boolean. If true, np.mean(signal) is subtracted
                            # before windowing and FFT. Default: false.
max_processing_time: 10     # OPTIONAL; positive seconds. Falls back to
                            # WORKHORSE_DEFAULT_PROCESSING_TIMEOUT if omitted.
```

**Validation** (performed by gate; on the first failed rule it returns `400 {"error": "<message>"}`):

* `name` (inherited from `JobBase`) — see *Cross-type fields*;
* `max_processing_time` (inherited from `JobBase`) — see *Cross-type fields*;
* `signal` must be a list of **finite real numbers** (NaN, Inf, complex-string values, booleans, strings, and nulls are rejected), with `len(signal) >= 2`;
* **exactly one** of `sample_rate` or `t_step` must be present, and is a positive finite number — specifying both, or neither, is rejected;
* `t_start` (if present) must be a finite real number;
* `window` (if present) must be one of: `none`, `hann`, `hamming`, `blackman`, `bartlett`;
* `detrend` (if present) must be a boolean (`true` / `false`).

There is no upper bound on `len(signal)`; the author of the YAML is responsible for sizing the signal and for raising `max_processing_time` when N is large.

**Computation.** Let `N = len(signal)` and `dt = 1/sample_rate` if `sample_rate` was supplied, else `dt = t_step`. Workhorse performs, in this exact order:

1. `s = np.array(signal, dtype=float)`
2. if `detrend`: `s = s - s.mean()`
3. if `window != "none"`: `s = s * w(N)` where `w` is one of `np.hanning`, `np.hamming`, `np.blackman`, `np.bartlett`
4. `X = np.fft.fft(s) / N`                                                  # full two-sided spectrum; divide by N (strict, no window-amplitude correction)
5. `f = np.fft.fftfreq(N, d=dt)`
6. if `t_start != 0`: `X = X * np.exp(-1j * 2*np.pi * f * t_start)`         # time-shift theorem
7. `X = np.fft.fftshift(X);  f = np.fft.fftshift(f)`                         # DC in the middle, negative frequencies on the left

Detrending precedes windowing so that the subtracted quantity is the signal's true mean rather than the (shape-dependent) mean of the windowed signal. The `/N` normalization is applied strictly even when a window is in use, so the window's amplitude attenuation is **visible** in the spectrum (a Hann window roughly halves the spike heights compared to `window: none`); this is the textbook-pedagogical choice — the user can see what windowing does to amplitudes. Likewise, `t_start ≠ 0` visibly rotates each bin's complex value in the Re-Im plane (the time-shift theorem); the helix's stem lengths are unchanged but their orientations shift with frequency.

**Result.** `result.figures` is a **two-element list** rendered horizontally in the popup:

1. **Signal** (`name: "Signal"`) — 2D Cartesian plot of the input signal.
   * single Plotly `Scatter` trace with `mode = "lines"`;
   * `x = t_start + n·dt` for `n = 0..N-1` (the time axis honours `t_start`);
   * `y = signal` — the **raw** values from the YAML. Windowing and detrending do NOT affect this panel; it is a faithful echo of `input`;
   * x-axis title `"t, s"`, y-axis title `"Level"`;
   * no in-figure title (the HTML `<h3>` "Signal" above the plot is sufficient).

2. **Fourier transform** (`name: "Fourier transform"`) — 3D Cartesian plot of the complex spectrum. Axes mapped as:
   * `x = f` (frequency, Hz, fftshift'd so DC is centred),
   * `y = Re(X(f))`,
   * `z = Im(X(f))`.

   Two `Scatter3d` traces in the same figure, both in Plotly's default first colour (`#1f77b4`), both with `showlegend = False`:

   * **stems** (`mode = "lines"`, `line.width = 2`): N disconnected line segments from `(f_k, 0, 0)` (the foot, on the frequency axis) to `(f_k, Re(X[k]), Im(X[k]))` (the tip, the spectrum value at that frequency). Each stem lies in the y-z plane at its frequency — strictly orthogonal to the f-axis. Implemented by interleaving `None` separators in the coordinate arrays so they render as N disconnected segments:
     ```
     x = [f0, f0, None, f1, f1, None, ..., f_{N-1}, f_{N-1}]
     y = [0,  Re0, None, 0, Re1, None, ..., 0, Re_{N-1}]
     z = [0,  Im0, None, 0, Im1, None, ..., 0, Im_{N-1}]
     ```
   * **curve + tips** (`mode = "lines+markers"`, `line.width = 3`, `marker.size = 5`): connects all the stem tips in order of ascending frequency, with markers at each tip; `x = f`, `y = X.real`, `z = X.imag`. Hover stays on (the user sees `(f, Re, Im)` per bin).

   x-axis title `"f, Hz"`, y-axis title `"Re(X(f))"`, z-axis title `"Im(X(f))"`. Default Plotly 3D camera. No in-figure title. With this mapping the spectrum reads as a stem-plot wrapped in a continuous track — a rollercoaster / DNA-strand visualization of the complex spectrum that makes conjugate symmetry visible by inspection (for real input the curve is symmetric in `Re` and anti-symmetric in `Im` across `f = 0`).
