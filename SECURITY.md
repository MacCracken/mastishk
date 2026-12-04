# Security Policy

## Scope

Mastishk is a pure computational neuroscience library for Cyrius: neurotransmitter dynamics, receptors and
pharmacology, neural circuits and spiking networks, sleep architecture, HPA axis modeling and chronobiology. The
library performs no I/O beyond reading the `MASTISHK_LOG` environment variable and writing log events through
sakshi. It opens no files or sockets.

## Attack Surface

| Area | Risk | Mitigation |
|------|------|------------|
| Floating-point arithmetic | NaN/Inf propagation from extreme inputs | A non-finite `dt` is refused (`MSK_ERR_NON_FINITE_TIME_DELTA`) and a negative one too, the state untouched; NaN doses treated as 0; levels clamped to 0.0..=1.0; divisions guarded; Rust's NaN semantics kept for min, max and clamp |
| JSON readers | Crafted documents: out-of-range values, deep nesting, invalid UTF-8 | serde's derive rules on bayan's value tree; each type's validation where Rust's constructor validates; nesting capped at 128 levels; invalid UTF-8 and raw control bytes refused; a refusal is `MSK_ERR_DESERIALIZE` with the output untouched. Fuzzed (`tests/mastishk.fcyr`) |
| Memory | Refused allocations, use after drop | A refused allocation is `MSK_ERR_OUT_OF_MEMORY` with the state unchanged, never an abort; a steady-state tick allocates nothing; `_drop` empties a value, so a second drop does nothing. A struct assignment of a type that owns buffers shares them: copy with `msk_<type>_clone` |
| Circuit simulation | Large population/synapse counts | Bounded by consumer input; growth through the allocator, refusable; out-of-range synapse indices skipped, never indexed |
| Spiking simulation | Huge `dt_ms`, hand-edited networks | Integer sub-step counts (no float-stall hang); a tick reserves its buffers before it changes anything; a synapse whose neuron index is out of range is skipped, never indexed |
| Sleep/circadian/brain tick | Extreme `dt` values | Exact exponential updates; stage transitions bounded per tick; `MskBrainState` sub-steps capped at `MSK_BRAIN_MAX_SUBSTEPS` |
| Logging | A hostile `MASTISHK_LOG` | Parsed against a fixed grammar; anything else is refused with one warning, and the default applies. Events are built on the stack, never allocating |
| Threads | One record stepped from two threads | A record is plain memory with no lock: stepping or reading one record from two threads at once is a data race, where Rust's `&mut` made it a compile error. Separate records may run on separate threads; the freelist that owns their buffers takes a lock. Two process-wide words are written at run time: the freelist Allocator's vtable, built on first use (every writer stores the same words), and a diagnostic count of non-finite values written to JSON. sakshi's log level is the process's |
| Dependencies | Supply chain compromise | The stdlib and rasayan are pinned by tag and locked (`cyrius.lock`, `cyrius deps --locked` in the gates), `cyrius audit`; rasayan is optional (`[lib.biochemistry]`). The Rust 1.x line kept cargo-deny and cargo-audit (`rust-old/`) |

## Supported Versions

| Version | Supported |
|---------|-----------|
| 2.0.x (Cyrius) | Yes |
| 1.3.x (Rust) | Frozen; a 1.3.1 is the maintainer's call (ADR 001, D14) |
| < 1.3 | No |

## Reporting

- Contact: **security@agnos.dev**
- Do not open public issues for security vulnerabilities
- 48-hour acknowledgement SLA
- 90-day coordinated disclosure

## Design Principles

- No aborts in library code: no `panic`, `unwrap`, `assert_fatal` or aborting arithmetic in `src/`; every error is an
  `MSK_ERR_*` code in a value-form `Result`
- No allocation in a steady-state tick; owned buffers are released with `_drop`
- No I/O in the library beyond reading `MASTISHK_LOG` and writing log events
- Correctly rounded transcendentals, with the same bits on every target
- Minimal dependency surface: the Cyrius stdlib, and rasayan for `[lib.biochemistry]` only
