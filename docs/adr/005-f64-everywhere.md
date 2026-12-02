# 005 — f64 everywhere

**Status**: Accepted
**Date**: 2026-12-02

## Context

mastishk 1.3.0 keeps its state, parameters and `dt` in f32. f64 appears only in the bridge outputs, biochemistry's
rasayan calls and, since 1.3.0, a private spiking clock added because f32 time drifted.

**f32 is not tick-rate independent at frame rates.** At small `dt`, the slow processes' per-tick increments fall
below half a binary32 ulp of the state, so an update rounds to nothing, or to a whole ulp. This was modelled
2026-12-02 in Python: every `+ − × ÷` rounded to binary32, and `exp` rounded to binary32 (port plan §3.2). At 60 fps:

| Process | f32 (1.3.0) | Exact |
|---|---|---|
| Allostatic load at +0.5 cortisol excess, from 0.1 | +2.24e-5 per 1,000 ticks (16% fast) | +1.93e-5 |
| … from 0.3 | +2.98e-5 per 1,000 ticks (54% fast) | +1.93e-5 |
| … from 0.5 or above | 0: it stops | +1.93e-5 |
| A 4-day decay factor | 1 − 5.96e-8 (24% fast) | 1 − 4.82e-8 |
| A 30-day decay factor | 1: it never decays | 1 − 6.43e-9 |

1.2.0's `test_outputs_independent_of_tick_rate` missed this. It compares 30 simulated minutes at `dt` 0.1 s against 1,
60 and 600 s, so it never steps below 0.1 s or runs long enough for the day-scale processes.

**Cyrius's f32 has traps** (port plan §1.2):
- an f32 left operand reads its right operand's low 32 bits, so `x * 2.0` is 0, with only a warning;
- an f32 assigned or passed as f64 copies its bits silently;
- functions cannot return f32, and there are no f32 constants;
- ganita's f32 transcendentals widen to f64 functions that are not correctly rounded.

The Cyrius science libraries (rasayan, pramana, kimiya) are all f64, and soorat's precision policy keeps science
inputs f64.

## Decision

**f64 everywhere**: state, parameters, `dt`, intermediate values and outputs (D1).

- **The reference** is the 1.3.0 formula evaluated in binary64 with correctly rounded primitives (ADR 001, ADR 003).
  The port compares against it at 0 ulp in classes B, C and T.
- **Rust's f32 behaviour is measured, not reproduced: class F.** `gen.py --f32` models 1.3.0's f32 path. For each row
  family it reports the largest relative difference from the f64 reference, and every discrete flip: a spike count, a
  sleep transition or a threshold crossing. Every flip is explained in this ADR's table below. None of it is gated.
- **The f32 constants** keep 1.3.0's behaviour. The four `f32::EPSILON` guards keep the value 2⁻²³, and π becomes
  f64 π (D12, ADR 002 row 6).
- **The spiking clock** becomes a single public f64 `time_ms` (D13, ADR 002 row 5).
- **JSON**: 1.x documents read their f32 text as the nearest f64 of the text (ADR 002 row 11, ADR 004).

## Consequences

- **Positive**
  - The stall in the table above, and its cousins, are fixed by construction, for every `dt` down to the spiking
    network's 0.5 ms.
  - Long runs (allostatic load, tolerance, receptor regulation, Process S over days) accumulate about 1e-16 relative
    error per step instead of about 6e-8.
  - It avoids the f32 traps entirely.
  - It matches the bridge's f64 outputs and rasayan's f64 API, so `biochemistry`'s widenings vanish.
- **Negative**
  - The 2.0 API changes type, and consumers migrate (bhava's `neuroscience` module).
  - State takes twice the memory. It is measured at M5 and M6; the largest state is a spiking network,
    which grows with its neurons and synapses.
  - Rust's results are not reproduced bit for bit; class F makes the size of each difference visible instead.
- **Neutral**
  - bhava stays on Rust 1.3.x until it ports, and keeps the stall. Whether to ship a Rust 1.3.1 that widens only the
    slow accumulators is the maintainer's call (D14).

## Probe P6 (M0 part 3): every slow accumulator and decay

Each slow accumulator and decay in the library is measured at `dt` 1/60, 1/30, 0.1 and 1 s. The table is appended
here when the probe runs. Any discrete flip class F finds is also explained here.

## Alternatives considered

- **Bit-faithful f32**, as pravash and selah did for GPU data and file formats. Rejected: it keeps the stall, needs
  correctly rounded binary32 primitives, and puts the f32 operator trap on nearly every line.
- **f32 storage with f64 compute, rounded once per store** (soorat rule b). Rejected: rounding at the store keeps the
  stall.
