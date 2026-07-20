---
status: superseded
date: 2026-07-20
decision-makers: unattributed — retroactive documentation pass
---

# Accept workhorse yield/GIL asymmetry

## Context and Problem Statement

`services/workhorse/jobs/complex_exponent.py` is a hand-rolled pure-Python loop (no `numpy`/`plotly` package) that calls `await asyncio.sleep(0)` every 100 samples, cooperatively yielding to the event loop throughout. `services/workhorse/jobs/fourier_transform.py` still calls `np.fft.fft`/`fftshift` and builds figures via `go.Figure(...).to_dict()` as monolithic, non-chunked calls — only the pure-Python stem-assembly loop yields (every 1000 points). Because asyncio is single-threaded and the GIL allows only one thread to run Python bytecode at a time, a large/slow `fourier_transform` job blocks the entire workhorse process for the duration of the FFT + figure serialization, including that replica's own `/metrics` and `/livez` endpoints served by the same `aiohttp` app (`services/workhorse/server.py` `build_app`).

**No fix is implemented in this revision.** This ADR records the asymmetry and its operational consequence so a future ADR can supersede it once a fix is prioritized.

## Decision Drivers

* Observability/health-check availability under load (a blocked `/livez` can trigger orchestrator restarts mid-computation)
* Implementation cost of fixing the asymmetry vs documenting it as accepted behavior
* Whether `numpy`/`plotly`'s C-extension calls release the GIL during `fft`/`to_dict()` for this workload shape (they largely do not)

## Considered Options

* Leave both jobs as-is and document the asymmetry as accepted current behavior (chosen for this pass)
* Move `fourier_transform`'s `np.fft.fft`/figure-serialization onto `asyncio.to_thread`/a thread executor so the event loop stays responsive
* Hand-chunk the FFT computation the way `complex_exponent` chunks its loop (defeats the purpose of using `numpy`'s vectorized `fft`)
* Move workhorse job execution into a separate process pool, decoupling `/metrics`/`/livez` from job compute entirely

## Decision Outcome

Chosen option: "Leave both jobs as-is and document the asymmetry", because this ADR records reality without prescribing a fix, so scope does not creep into a refactor before it is prioritized.

### Consequences

* Bad, because a slow `fourier_transform` job degrades that replica's health-check responsiveness for the job's full duration — under `docker-compose.scale.yml`, other replicas remain healthy, but a single-replica deployment has a real availability gap
* Neutral, because `complex_exponent`'s design (no `numpy`/`plotly`, manual `struct.pack` + base64 into Plotly's `bdata` wire format) is not wrong, just inconsistent with `fourier_transform`'s
* Good, because writing this down means the next agent touching either job file understands why the two look so different before "fixing" the inconsistency by accident

## Implementation Plan

* **Affected paths (documentation-only this pass)**: `services/workhorse/jobs/complex_exponent.py`, `services/workhorse/jobs/fourier_transform.py` — add `# ADR-0060` comments only
* **Affected paths (if/when Option 2 or 4 is later adopted)**: `services/workhorse/jobs/fourier_transform.py`, `services/workhorse/server.py` (`_compute`/`_process_new` in the surrounding `Worker` class if moving to `to_thread`)
* **Patterns to avoid**: Do not assume both job types yield to the event loop equally — they do not today

### Verification

- [ ] Both job files carry an `# ADR-0060` comment
- [ ] This ADR explicitly states no fix implemented in this revision

## Pros and Cons of the Options

### Document asymmetry (chosen)

* Good, because zero code risk; makes the inconsistency discoverable
* Bad, because operational risk under single-replica FFT load remains

### asyncio.to_thread for fourier_transform

* Good, because localized fix in one file; event loop stays responsive
* Bad, because thread-hop overhead may dominate for small jobs where FFT is already fast

### Process pool for job execution

* Good, because fully isolates `/metrics`/`/livez` from any job's compute cost
* Bad, because much larger architecture change (IPC, shared Prometheus registry across processes) out of proportion to the currently-observed problem

### Hand-chunk FFT like complex_exponent

* Good, because consistent yielding pattern across job types
* Bad, because defeats vectorized `numpy` FFT performance benefits

## More Information

* MVP baseline: [`docs/mvp/requirements/jobs.md`](../mvp/requirements/jobs.md) (pure in-process `compute()` for all job types)
* Superseded by: [ADR-0120](00120-replace-workhorse-numpy-plotly-with-chunked-pure-python-dft.md) (2026-07-20) — `fourier_transform` now uses chunked pure-Python DFT with cooperative yielding; numpy/plotly removed from workhorse
