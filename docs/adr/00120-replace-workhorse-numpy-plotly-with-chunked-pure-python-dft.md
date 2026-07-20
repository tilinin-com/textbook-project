---
status: proposed
date: 2026-07-20
decision-makers: project owner
---

# Replace workhorse numpy/plotly stack with chunked pure-Python DFT

## Context and Problem Statement

[ADR-0060](00060-accept-workhorse-yield-gil-asymmetry.md) accepted an asymmetry: `complex_exponent` is a pure-Python loop that yields to the event loop every 100 samples, while `fourier_transform` called `np.fft.fft`/`fftshift` and serialized figures via `plotly.graph_objects` as monolithic, GIL-holding calls. A large FFT job blocked that replica's entire event loop — including its own `/metrics` and `/livez` — for the job's full duration. ADR-0060 documented the gap and deferred the fix.

The fix has now been prioritized and implemented on this branch: the availability gap is closed by making `fourier_transform` follow the same cooperative-yield pattern as `complex_exponent`, which removes the need for `numpy` and the `plotly` Python package in workhorse entirely.

Note the tech mandate "Plotly for figures" is untouched: figures are still Plotly-format JSON documents rendered by the vendored `plotly.min.js` in the browser. Only the *server-side Python* `plotly` package (used to build those dicts) is gone.

## Decision

1. **Drop `numpy` and `plotly` from `services/workhorse/requirements.in`** (and the compiled lockfile). Workhorse's only job-facing third-party dependency remains `orjson`.
2. **Compute the DFT by hand** in `services/workhorse/jobs/fourier_transform.py`: an O(N²) pure-Python double loop using `cmath.exp`, with `await asyncio.sleep(0)` every 100 inner iterations so the event loop (health probes, `/metrics`) stays responsive throughout. Detrending, frequency-axis generation, and phase correction are chunked the same way.
3. **Assemble figures as static Plotly-format dicts** with binary `bdata` arrays: float64 values packed via `struct.pack("<d", ...)` into `bytearray`s and base64-encoded — the same wire format `complex_exponent` already uses. Explicit `gc.collect()` calls release large intermediate buffers between packing stages.
4. **Remove the numpy JSON serialization shim** in `services/workhorse/server.py` (`_json_default` / `_dumps`); plain `orjson.dumps` suffices now.
5. **Drop the `window` parameter** from `FourierTransformSchema` (`services/project_library/schemas/fourier_transform.py`). Windowing was a numpy-era feature; input documents containing `window` are now rejected as unknown fields per the existing schema contract.

**Non-goals:** Changing `complex_exponent` (already compliant); moving computation to threads or a process pool; changing the result-document format (`{"figures": [...]}` with `bdata` remains); reintroducing FFT (O(N log N)) in pure Python.

## Consequences

* Good, because the ADR-0060 availability gap is closed: a long `fourier_transform` job no longer starves `/livez`, `/readyz`, or `/metrics` on its replica — both job types now yield uniformly
* Good, because the workhorse image loses its two heaviest dependencies (`numpy`, `plotly` + transitive `narwhals`, `packaging`), shrinking build time and attack surface
* Good, because both job files now follow one pattern — no more "why do these two look so different?" trap for future agents
* Bad, because the DFT is O(N²) instead of numpy's O(N log N) FFT: large signals (e.g. the 10,000-sample stress fixtures in `contrib/samples/stress/`) take orders of magnitude longer wall-clock time; the per-job `max_processing_time` timeout is now the effective guardrail against runaway jobs
* Bad, because the `window` feature is gone from the input schema; previously-valid documents that set `window` now fail validation
* Neutral, because MVP `docs/mvp/requirements/jobs.md` and `dependencies.md` still describe the numpy/plotly implementation — frozen baseline, stale on this point, governed by this ADR

## Implementation Plan

The code change is already implemented on this branch. Remaining work is documentation:

* **Affected paths (already changed)**: `services/workhorse/jobs/fourier_transform.py`, `services/workhorse/server.py`, `services/workhorse/requirements.in` / `requirements.txt`, `services/project_library/schemas/fourier_transform.py`
* **Documentation follow-ups**:
  * Mark [ADR-0060](00060-accept-workhorse-yield-gil-asymmetry.md) `superseded`, link both ways
  * Update the `# ADR-0060` comments in both job files to reference this ADR as the governing decision for the chunked-yield + manual `bdata` pattern
  * Update `.cursor/rules/jobs.mdc` and `.cursor/rules/dependencies.mdc` to state workhorse has no numpy/plotly and both jobs use the chunked pure-Python pattern
* **Patterns to follow**: any future job type must chunk long computations with periodic `await asyncio.sleep(0)` and emit Plotly `bdata` dicts directly
* **Patterns to avoid**: reintroducing `numpy`/`plotly` into any service requirements "for convenience"; monolithic non-yielding compute calls in `compute()`

### Verification

- [ ] `grep -rn "numpy\|import plotly" services/` finds no live import
- [ ] `services/workhorse/requirements.in` contains only the project-library include and `orjson`
- [ ] Both job `compute()` bodies contain periodic `await asyncio.sleep(0)` in every O(N) or larger loop
- [ ] ADR-0060 status is `superseded` and links here; job-file comments reference this ADR
- [ ] A `fourier_transform` submission still renders signal + 3D spectrum figures in the popup (sample: `contrib/samples/preseed/fft_square_pulses_period_4_step_01.json`, regenerated on this branch)

## Alternatives Considered

* **`asyncio.to_thread` for the numpy FFT** (ADR-0060 option 2): Rejected — keeps two heavyweight dependencies for one job type and leaves two divergent job patterns; thread-hop complexity for an educational codebase.
* **Process pool for job execution** (ADR-0060 option 4): Rejected — IPC and cross-process Prometheus registry complexity out of proportion to the problem.
* **Pure-Python radix-2 FFT (O(N log N)) instead of naive DFT**: Rejected for now — restricts N to powers of two or requires padding logic; the timeout already bounds worst-case cost. Revisit if realistic signal sizes routinely hit the timeout.

## More Information

* Supersedes: [ADR-0060](00060-accept-workhorse-yield-gil-asymmetry.md)
* MVP baseline (stale on this point): `docs/mvp/requirements/jobs.md` (fourier_transform computation steps), `docs/mvp/requirements/dependencies.md` (workhorse package set)
* Revisit if: job sizes grow such that O(N²) makes legitimate submissions time out — then a pure-Python FFT or a compute-offload ADR should supersede this one
