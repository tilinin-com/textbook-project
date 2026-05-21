# Open questions blocking implementation

Sections A–D are resolved and merged into `REQUIREMENTS.md`. Remaining open questions below.

---

## E. Validation specifics for `complex_exponent`

15. **Field requiredness.** Confirm all complex_exponent fields (`type`, `name`, `magnitude`, `shift`, `frequency`, `phase`, `t_min`, `t_max`, `t_step`) are required except `max_processing_time`? *(Default: yes.)*

16. **Numeric constraints.**
    - `magnitude`: any real (including 0 and negative)?
    - `frequency`: strictly `> 0`, or `≥ 0`?
    - `phase`: any real?
    - *(Defaults: magnitude any real; frequency strictly > 0; phase any real.)*

17. **`shift` parsing.** Must it be a quoted string parseable by `complex()` only, or also accept a plain YAML number? *(Default: string-only.)*

18. **`t_max` inclusion at FP boundary.** Use `numpy.arange(t_min, t_max + 0.5*t_step, t_step)` so `t_max` is always included up to FP tolerance? *(Default: yes.)*

---

## F. Frontend UX

19. **Popup behavior on "view result" click.**
    - One popup at a time, or stacking?
    - Closed by: Esc / click-outside / explicit close button / all of the above?
    - Modal (overlay covers page) or floating div?
    - Approximate size for the Plotly canvas (e.g. 800×600)?
    - *(Defaults: one at a time; Esc + click-outside + explicit `×` close; modal with semi-transparent backdrop; 800×600 plot.)*

20. **Submission date format in the listing table.** *(Default: ISO 8601 UTC, e.g. `2026-05-21T00:55:12Z`.)*

21. **XMLHttpRequest vs. fetch.** Spec says `XMLHttpRequest` literally. Use it as written, or use `fetch` and update the doc? *(Default: stick to XHR.)*

---

## G. Docker compose

22. **Default replica counts.** *(Default: all `1`, plus a README example showing `docker compose up --scale workhorse=3`.)*

23. **Restart policies.** *(Default: `restart: unless-stopped` on the long-lived services; `restart: "no"` on migrator.)*

24. **Built-in load balancer (nginx/haproxy) in front of gate/hall?** *(Default: out of scope; demo via `docker compose --scale` only.)*

---

## H. Cross-cutting / out of scope (confirm)

25. **Tests.** *(Default: skip.)*

26. **Logging format.** *(Default: `logging.basicConfig(level=INFO)` plain text per service.)*

27. **Top-level `README.md`.** *(Default: yes, brief.)*

28. **`future.md`.** *(Default: leave untouched.)*
