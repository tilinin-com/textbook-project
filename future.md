# Future work

Items deliberately out of scope for the current iteration but worth keeping on the radar.

## Direct browser-to-gate path

Currently the browser only ever talks to `reception`; submissions are proxied through `PUT /api/submit` to gate's `PUT /submit`. A direct browser → gate path (CORS, auth, exposing gate to the host) is intentionally out of scope. See `REQUIREMENTS.md` *Networking and host exposure*.

## Complex-valued signals for `fourier_transform`

The `fourier_transform` job currently accepts only real-valued samples in `signal` (list of plain YAML numbers). A future iteration should add support for complex input (list of `"a+bj"` strings, parsed the same way as `complex_exponent`'s `shift` field).

Most of the machinery is already in place: workhorse uses `np.fft.fft` (full two-sided spectrum), `np.fft.fftshift`, and `/N` normalization — all of which generalize unchanged to complex input. The diff is concentrated in input handling:

* allow complex elements in the YAML schema and validator (mirror `complex_exponent`'s `shift` field syntax: bare YAML number = real part with imaginary 0, quoted `"a+bj"` string = full complex);
* parse `signal` into a complex-typed NumPy array when any element is complex;
* relax the existing rule "elements must be finite real numbers" to "elements must be finite (real or complex)";
* the 3D plot continues to work as-is — the conjugate-symmetry property no longer holds for complex input, so the helix loses its mirror structure across `f = 0`, but the underlying `(f, Re(X(f)), Im(X(f)))` parameterization is unchanged.
