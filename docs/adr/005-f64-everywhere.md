# 005 — f64 everywhere

**Status**: Accepted
**Date**: 2026-12-02; corrected 2026-12-08 (2.0.2): class F's model was never built, and P6 is retired. The text
below says what exists.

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
- **Rust's f32 behaviour is not reproduced: class F.** The plan (port plan §3.1, §6) was a `gen.py --f32` mode that
  models 1.3.0's f32 path. For each row family it would report the largest relative difference from the f64
  reference, and every discrete flip: a spike count, a sleep transition or a threshold crossing.
  - **It was not built** (corrected at 2.0.2). `gen.py` takes `--write`, `--check` and `--digests` only. The corpus
    has no class F row, and none is gated.
  - **What exists:** probe P6's per-statement measurement below (M0 part 3b), whose tables are kept but which no
    longer runs (it read the Rust text; 2.0.1 retired it). `scripts/oracle/mpfr_ref.py` also keeps the binary32
    primitives a model would need: `expf`, `logf`, `cosf` and `powf`, MPFR at 24 bits.
  - **Building the model** is the maintainer's call (roadmap, 2.0.x). It would stand on `spec_values.py`, which
    freezes 1.3.0's constants, defaults and f32 types, so it would need no Rust text (ADR 001).
  - Meanwhile bhava's ADR 009 row 24 plans its own f32 model of mastishk 1.3.0 for its class F boundary.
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
  - Rust's results are not reproduced bit for bit. Class F was to make the size of each difference visible; P6's
    tables below are the only measurement (see the Decision).
- **Neutral**
  - bhava 2.x on crates.io (Rust) depends on `mastishk = "1"` and keeps the stall. secureyeoman resolves mastishk
    through bhava 2.0.0's `neuroscience` feature, so 1.3.x stays installable: a deprecation notice, never a yank.
  - bhava's Cyrius port (3.0, in progress) consumes this port: it pins 2.0.x under its `neuroscience` feature and reads
    MskBrainMoodEffect's f64 fields, narrowing where bhava 2.1.0 does (bhava ADR 009 row 24).
  - No Rust 1.3.1 ships: the Rust code is frozen and never re-released (CLAUDE.md), which closes D14's question.
    Probe P6 below gives the stall's scope: the 17 statements that stall or bias at 60 fps, the PK clock and the
    circadian clock among them.

## Probe P6 (M0 part 3b, 2026-12-02): every dt-driven process

`scripts/probes/p6_f32_stall.py` modelled every dt-driven update statement of the spec twice, in the source's operation
order: as 1.3.0's f32 (every operation rounded to binary32, `expf` / `logf` correctly rounded binary32) and exactly
(binary64, MPFR). It did this at `dt` 1/60, 1/30, 0.1 and 1 s. It parsed the spec's Rust text, so 2.0.1 retired it
with the other readers of that text (CHANGELOG 2.0.1, Removed; ADR 001). This section is its last output: it is not
re-run, and nothing in the gates measures f32 since.
- **Coverage:** 123 statements, measured as 166 processes (receptor availability over 11 parameter sets and three
  occupancy regimes, the 12 transmitter levels). It proves its own list complete: every `exp` site, every line of dt
  arithmetic and every smoothing-factor use (179 lines) is claimed by a process or one of 15 stated exclusions.
- **Self-check:** it reproduced the table above exactly before measuring anything else. It ran in the probe gate
  until 2.0.1.
- **What counts:** a stall is a state that freezes, or a dead band over at least 1% of its range.

| Per update statement | 60 fps | 30 fps | 10 Hz | 1 Hz |
|---|---|---|---|---|
| stall | 9 | 7 | 6 | 1 |
| bias ≥ 1%, no stall | 8 | 9 | 6 | 5 |
| within 0.1% | 97 | 101 | 106 | 113 |

Everything with a time constant up to about half an hour stays within 0.42% at every `dt`. The slow processes fail:

| Process | τ | 60 fps | Wrong from |
|---|---|---|---|
| receptor availability (all 19 subtypes, every regime) | 2–14 d | **stalls**: 45–100% of its range frozen; at 1 Hz, dead bands of 0.01–0.08 and biases of −28% to +66% | every rate |
| allostatic accumulation | 1.0 in 10 d | **stops at 0.5** (1.0 at 30 fps, 2.0 at 10 Hz), so `is_chronic` can never become true at 60 fps; +3% at 1 Hz | every rate |
| allostatic recovery | 30 d | **stops above 0.125**; +24% at 1 Hz | every rate |
| sensitization | 4 d | **frozen over its whole range**; +55% at 30 fps | every rate |
| the PK clock (`time_since_admin`) | — | **stops at 2¹⁹ s (6.07 d)**, at 12.1 d at 30 fps and 24.3 d at 10 Hz. Drugs that outlast it are never cleared: fluoxetine's plasma level freezes at 0.449 | 0.1 s |
| adenosine, Process S rise | 18.2 h | **stops 0.12 short** of its target | 0.1 s |
| sleep debt, awake | 1 h per 8 h | **stops at 16 h**; +65% at 30 fps | every rate |
| sleep debt, asleep | 1 h per 4 h | +65% | every rate |
| the circadian clock (`phase_hours`) | 24 h | **18% slow from 16 to 24 h: a simulated day lasts 25.4 h** | 0.1 s |
| microglial activation | 12 h | −23% | 0.1 s |
| gut-driven microglia | 40 h | +29%, stops short | 0.1 s |

"Every rate" means the process is wrong at 1 s too. Sub-stepping caps a brain step at 1 s, so these are wrong at every
brain tick rate, not only at frame rates.

Two round trips drift in f32 rather than stalling: pharmacology's `clearance_rate *= mult`, undone by `/= mult` on
the next tick, and the 5-HT synthesis modulation. Each drifts by up to about 2e-4 relative over 20,000 ticks. They are
a class-F watch item.

The full matrix was the probe's output (with `--all`, every row); it was not kept beyond the summary here and in
port-parity.md's Probe 6. The port (f64) has none of these: at 2⁻⁵³ resolution, the per-tick increments of the slowest
processes are ~10⁸ times larger than half an ulp of their state.

No discrete flip is listed. P6 measured rates and stalls, not flips, and no class F row was built (see the
Decision), so none has been measured.

## Alternatives considered

- **Bit-faithful f32**, as pravash and selah did for GPU data and file formats. Rejected: it keeps the stall, needs
  correctly rounded binary32 primitives, and puts the f32 operator trap on nearly every line.
- **f32 storage with f64 compute, rounded once per store** (soorat rule b). Rejected: rounding at the store keeps the
  stall.
