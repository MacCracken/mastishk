# 001 — Port to Cyrius as 2.0.0: Rust 1.3.0 is the functional spec, accuracy is the reference

**Status**: Accepted
**Date**: 2026-12-02 (the maintainer accepted the port plan's decisions D1–D14: "Accept all")

## Context

AGNOS libraries are moving from Rust to Cyrius. mastishk's upstream, rasayan, is already a Cyrius library (2.0.1).
mastishk 1.3.0 has just been through a full P(-1) audit (1.2.0), ten accuracy follow-ups (1.2.1) and the deferred
API items (1.3.0), so the code to be ported is already the corrected one.

The sibling ports began by running the frozen Rust crate as an oracle, then removed it partway through:

- rasayan, [ADR 0005](../../../rasayan/docs/adr/0005-accuracy-is-the-reference.md);
- pramana, [ADR 010](../../../pramana/docs/decisions/010-python-proof-rust-tooling-removed.md).

Both had the same reasons. The port exists to leave Rust, and "what Rust printed" is not the right answer wherever
glibc misrounds.

mastishk is also f32 throughout. Modelling 1.3.0's f32 arithmetic showed that it is not tick-rate independent at
frame rates. At 60 fps, allostatic load accumulates up to 54% too fast below 0.5 and stops at 0.5, and a 30-day decay
never decays (port plan §3.2).

## Decision

mastishk 2.0.0 is a Cyrius library, and **everything ports**: every module, the `logging` and `biochemistry`
features, JSON for every serde type, `Debug`, every test, every benchmark and the example. The plan of record is
[`docs/development/mastishk-port-plan.md`](../development/mastishk-port-plan.md).

- **Rust 1.3.0 is the functional spec.** It moves to `rust-old/` as tagged (`989d71b`) and is read as text only. It
  says which functions, constants, defaults, errors, check orders, events and tests exist. It is never compiled, run,
  linked or edited, and the maintainer deletes it after 2.0.
- **Accuracy is the reference.** A golden value is the spec's formula, in the source's operation order, evaluated in
  binary64 with correctly rounded primitives (MPFR).
- **No Rust in the tooling, from the start.** Generators, models, ledgers and probe references are Python (stdlib,
  plus MPFR through ctypes). No `Cargo.lock` is tracked and no Rust toolchain is pinned.
- **Functional parity is gated three ways**, without running Rust:
  - surface parity: every public item has a counterpart or an ADR 002 row;
  - the Rust test ledger: 325 of 325 tests;
  - the published reference scenarios (plan §6.2).
- **The decisions D1–D14 (plan §0.2) are accepted as written.** In short:
  - **D1:** f64 everywhere. ADR 005 records the widening, and Rust's f32 path is measured as class F, not gated.
  - **D2:** the golden corpus is generated, never committed; its digests are.
  - **D3:** two implementations plus the tests.
  - **D4:** the `msk_` prefix.
  - **D5:** `[lib]` and `[lib.biochemistry]` on rasayan 2.0.1.
  - **D6:** hand-written JSON codecs, byte-identical to serde_json, that read 1.x documents.
  - **D7:** `MSK_ERR_*` codes.
  - **D8:** freelist-owned buffers and no allocation in a steady-state tick.
  - **D9:** std's `BinaryHeap` transcribed for the spike queue.
  - **D10:** sakshi with level-gated spans.
  - **D11:** `Debug` carried.
  - **D12:** the `f32::EPSILON` guard values kept.
  - **D13:** one f64 spiking clock.
  - **D14:** Rust 1.3.x users wait for the maintainer's call on a 1.3.1.
- **Parity classes**: A exact, B arithmetic, C transcendental (0 ulp against MPFR), D iterative (none planned),
  T trajectory, and F, measured functional parity with Rust's f32 path. A class is never widened to make a row pass.
- **The spec is frozen.** Where 1.3.0 is wrong, the port does it right, and an ADR 002 row records the divergence.
  There is no Rust 2.0.

## As built (2.0.1): the oracle stops reading the spec's text

The reference was always accuracy, never the language: the spec said *what* to port, and the port is done. 2.0.1
froze every value the generators read from the Rust text (each const and Default literal, the presets, the enum
variants and field names, the serde defaults, MastishkError's formats, the tracing targets) into
`scripts/oracle/spec_values.py`, and removed the readers. Nothing in the repository reads, compiles or runs Rust: not
`rust-old/`, and not the tag `1.3.0`. The two bookkeeping scripts that compared the port with the Rust text
(`surface_parity.py`, `rust_test_ledger.py`) retired with it, and so did the two M0 probes that parsed it (p2, p6).
Their records stay. The golden corpus and the generated files are the same, byte for byte, apart from the line that
names their source. `rust-old/` is the maintainer's to delete (audit T7; decision D3 as revised by the maintainer).

## Consequences

- **Positive**
  - The project can verify itself with Cyrius, Python and MPFR only.
  - The reference is the right answer, not one implementation's bits.
  - The 60 fps stall in the slow processes is fixed by construction.
  - The library matches its upstream and siblings in precision, conventions and tooling.
- **Negative**
  - The Python model and the port are two readings of the same Rust text, so a shared misreading would pass. The
    ported Rust tests and the reference scenarios are the guard against it.
  - The 2.0 API changes type from f32 to f64, and consumers migrate.
  - Correctly rounded `exp` makes ticks several times slower than Rust's `expf` path. This is measured, not gated.
- **Neutral**
  - bhava stays on crates.io mastishk 1.3.x until it ports. (Since 2026-12-08 bhava's Cyrius port consumes 2.0.x
    under its `neuroscience` feature; bhava 2.x on crates.io keeps `mastishk = "1"`, so 1.3.x is never yanked.)
  - The roadmap's "Road to v2.0" feature list moves behind the port release.
  - ADRs 002–005 are written at M0 step 2.

## Alternatives considered

- **A Rust oracle, retired later** (rasayan and pramana as they began). Rejected: both projects removed it, and it
  defines correct as what Rust printed.
- **Bit-faithful f32** (pravash, selah). Rejected: it keeps the 60 fps stall and the Cyrius f32 operator traps.
- **Fix 1.3.x in Rust first, then freeze** (kimiya, bijli). Rejected: it delays the port for a Rust release, and the
  port fixes the same defects.
