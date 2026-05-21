# Future work

Items deliberately deferred out of the current scope of work. Tracked here so they do not clutter `REQUIREMENTS.md`.

## Fourier transform job type

A new `type: fourier` (exact YAML schema TBD). Same general workflow as `complex_exponent`: gate validates and queues, workhorse computes and stores a Plotly figure JSON in `result`, reception renders it with `Plotly.newPlot`.

Open design questions to resolve when picking this up:

* Input representation — raw samples inline in the YAML, a URL to a file, or a reference to a previously-submitted dataset?
* Window function (rectangular / Hann / Hamming / Blackman) selection.
* Output figure shape — magnitude vs frequency, magnitude+phase as subplots, or a spectrogram for windowed transforms?
* Performance budget for workhorse (NumPy `fft`/`rfft` is fine for small N; larger N may require chunking or a heavier worker tier).

## Gate exposed for external batch submissions

Currently the browser only ever talks to reception, and gate is only reached by reception (even though gate is published on the host for debugging).

The intent here is for gate to eventually become a first-class external API surface so that other systems can submit batches of YAML documents directly, without going through the reception UI. Expected work:

* Define a batch endpoint (e.g. `PUT /submit/batch`) that accepts a list of YAML documents and inserts/enqueues them atomically or per-document (decide which).
* Decide on authentication (API key? mTLS? deferred?).
* Decide on rate limiting and request-size limits.
* Decide on response shape for partial-success batches.
* Promote gate from "internal, exposed for debugging" to "intended for external clients" in the network posture (likely behind a reverse proxy with TLS termination).
