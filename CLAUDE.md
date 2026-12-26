# mastishk — Claude Code Instructions

> **Core rule**: this file is **preferences, process, and procedures** — durable rules that change rarely. Volatile
> state (current version, module counts, port progress, test counts, consumers) lives in
> [`docs/development/state.md`](docs/development/state.md). Do not inline state here.

## Project Identity

**mastishk** (Sanskrit: मस्तिष्क — brain) — Computational neuroscience engine: neurotransmitter dynamics, neural
circuits, sleep architecture, HPA axis, default mode network, chronobiology

- **Type**: Flat library (Cyrius), ported from the Rust crate 1.3.0; the port ships as 2.0.0
- **License**: GPL-3.0-only
- **Language**: Cyrius. The toolchain is pinned in `cyrius.cyml` `[package].cyrius`
- **Version**: `VERSION` at the project root is the source of truth. Don't inline the number here
- **Functional spec**: mastishk 1.3.0 (tag `1.3.0`). It said *what* to port, and the port is done. Its values (every
  const, Default literal, preset and name) are frozen in `scripts/oracle/spec_values.py` (2.0.1). Nothing reads,
  compiles or runs its Rust: not `rust-old/`, which the maintainer deletes, and not the tag
- **Reference**: accuracy (ADR 001). Every golden value is the spec's formula evaluated in binary64 with correctly
  rounded primitives (MPFR), in the source's operation order. It is never any implementation's printed bits, and no
  Rust is run anywhere
- **Precision**: f64 everywhere: state, parameters, `dt` and outputs (D1, ADR 005). Rust's f32 behaviour is measured
  (class F), not reproduced
- **Plan of record**: [`docs/development/mastishk-port-plan.md`](docs/development/mastishk-port-plan.md), with the
  ADRs in [`docs/adr/`](docs/adr/)
- **Standards**: [First-Party Standards](https://github.com/MacCracken/agnosticos/blob/main/docs/development/applications/first-party-standards.md) · [First-Party Documentation](https://github.com/MacCracken/agnosticos/blob/main/docs/development/applications/first-party-documentation.md)

## Consumers

bhava (emotion/personality), bodh (psychology/cognition), kiran (game engine), joshua (agent characters), agnosai
(agent orchestration). bhava's Cyrius port is the first consumer of mastishk's Cyrius port (its `neuroscience` feature).
bhava 2.x on crates.io stays on the Rust crate 1.x, and secureyeoman resolves it through bhava, so crates.io's 1.3.x
may carry a deprecation notice but is never yanked. The current list and pins are in `state.md`.

## Quick Start

```sh
cyrius deps --features biochemistry           # resolve dependencies (vendors lib/), the optional rasayan too
cyrius build src/main.cyr build/mastishk      # compile
python3 -I -B scripts/oracle/gen.py --write . # write the golden corpus (never committed) before cyrius test
cyrius test                                   # run tests/*.tcyr (tests/parity.tcyr replays the golden corpus)
cyrius bench                                  # run benchmarks
cyrius distlib --all                          # dist/mastishk.cyr ([lib]) and dist/mastishk-biochemistry.cyr
```

The reference tooling (Python only; MPFR through ctypes; `scripts/oracle/README.md`):

```sh
python3 -I -B scripts/oracle/gen.py --write .     # write tests/golden/ (never committed) and the generated files
python3 -I -B scripts/oracle/gen.py --check .     # regenerate in memory: digests and generated files agree
python3 -I -B scripts/oracle/mpfr_ref.py --check .   # every class-C row against MPFR
python3 -I -B scripts/oracle/rounding_cases.py --check  # tests/rounding_data.cyr is what MPFR gives
python3 -I -B scripts/oracle/cr_verify.py --quick    # ganita's exp, ln, pow and cos against MPFR on three targets
python3 -I -B scripts/oracle/logging_xcheck.py .  # MASTISHK_LOG's forms against Rust's filter (rasayan's rows)
python3 -I -B scripts/oracle/json_xcheck.py .     # the JSON model against serde_json (rasayan's and pravash's rows)
python3 -I -B scripts/oracle/debug_xcheck.py .    # the Debug models against rustc (pravash's recordings)
python3 -I -B scripts/vendor_str_debug.py . --check  # src/str_debug_data.cyr against pravash's tag 2.0.1
python3 -I -B scripts/upstream_ledger.py --check  # every UPSTREAM(Ln) stand-in against the port plan's §10 ledger
bash scripts/hygiene.sh                           # fmt, lint and doc per file; both bundles' lint and vet
bash scripts/static_data.sh                       # mastishk's own static data (ELF, aarch64, PE) against its budget
python3 -I -B scripts/doc_examples.py .           # every ```cyrius block in the README and docs builds and runs
```

Generated files are never edited by hand: `src/constants.cyr`, `src/<module>_data.cyr`, `tests/parity_const.cyr` and
`docs/examples/basic.expected` (gen.py), `tests/rounding_data.cyr` (rounding_cases.py), and `src/str_debug_data.cyr`
(vendor_str_debug.py).

## Development Process

### P(-1): Scaffold Hardening (before any new features)

0. Read the roadmap, the port plan, the CHANGELOG and the open issues — know what was intended before auditing what
   was built
1. Test + benchmark sweep of existing code
2. Cleanliness check (below)
3. Get baseline benchmarks
4. Internal deep review — gaps, optimizations, security, logging/errors, docs
5. External research — domain completeness, missing capabilities, best practices, world-class accuracy
6. Cleanliness check — must be clean after review
7. Additional tests/benchmarks from findings
8. Post-review benchmarks — prove the wins
9. Repeat if heavy

### Cleanliness check

```sh
cyrius fmt --check <files>
cyrius lint <files>             # brain and pharmacology parse only in their bundle: lint dist/mastishk.cyr
cyrius vet dist/mastishk.cyr    # and dist/mastishk-biochemistry.cyr; src/main.cyr links no module
cyrius doc --check <files>      # every public fn documented
cyrius build src/main.cyr build/mastishk   # the scaffold binary
cyrius test                     # must be warning-free, not just passing
cyrius test --bounds
cyrius bench
cyrius coverage --exec          # target ≥ 80 % (it counts functions)
cyrius distlib --all && cyrius distlib --check
bash scripts/static_data.sh     # the static data a consumer pays for, against the budget (state.md)
cyrius deps --locked
cyrius audit                    # never pipe it through tail: you would read tail's exit status
```

`bash scripts/gates.sh` (from M0 step 8) runs all of the above. It also runs the reference-side checks and the parity
corpus on three targets (x86_64 ELF, PE, aarch64), one at a time, with logs in `build/gates/`. The fmt, lint, doc and
vet lines are `bash scripts/hygiene.sh`, which CI runs too.

`cyrius test` must be **warning-free**. The f64 type diagnostics are warnings, not errors, and each one is a bug:
- *integer arithmetic with an f64 right operand*
- *f64 arithmetic with a non-f64 right operand*
- *an integer stored into an f64 slot*
- *comparison mixes f64 and integer*
- *a truth test of a float tests its bits*
- *`%` on an f64 is the integer remainder of its bits*

### Work Loop / Working Loop (continuous)

1. Work phase — one module at a time, in the order the port plan gives
2. Cleanliness check
3. Test + benchmark additions: golden parity rows, single-step rows, trajectories (class T), reference scenarios,
   JSON and Debug rows, the Rust tests ported, benches
4. Run benchmarks, recorded against the Rust record (`docs/benchmarks-rust-v-cyrius.md`)
5. Internal review — performance, memory (no allocation in a steady-state tick), security, throughput, correctness,
   and the API against 1.3.0's surface (ADR 002 records every difference)
6. Cleanliness check — must be clean after audit
7. Deeper tests/benchmarks from audit observations
8. Run benchmarks again — prove the wins
9. If audit heavy → return to step 5
10. Documentation — CHANGELOG, `state.md`, roadmap, the port plan's tracking table
11. Version check — `VERSION` and `cyrius.cyml` (`${file:VERSION}`) in sync
12. Return to step 1

### Task Sizing

- **Low/Medium effort**: Batch freely — multiple items per work loop cycle
- **Large effort**: Small bites only — break into sub-tasks, verify each before moving to the next. Never batch large items together
- **If unsure**: Treat it as large. Smaller bites are always safer than overcommitting
- Each verified milestone part ends with a summary and a request to commit before the next part starts

### Refactoring

- Refactor when the code tells you to — duplication, unclear boundaries, performance bottlenecks
- Never refactor speculatively. Wait for the third instance before extracting an abstraction
- Refactoring is part of the work loop, not a separate phase. If a review (step 5) reveals structural issues, refactor before moving to step 6
- Every refactor must pass the same cleanliness + benchmark gates as new code

## Key Principles

### Porting and reference

- **Everything ports.** Every Rust module, feature, test, benchmark and example gets a Cyrius counterpart, and nothing
  is dropped or deferred. If something seems to have none, grep `lib/` and the Cyrius docs first, then show the
  evidence and ask.
- **Cyrius-native, not Rust-shaped.** Rust is the functional spec, not the design. Port each capability the way a
  Cyrius library builds it, using stdlib and sibling idioms rather than Rust's mechanics, and record the Cyrius form in
  an ADR.
- **The Rust code is frozen.** 1.3.0 is never edited and never re-released. Where its behaviour is wrong, the port
  does it right, and an ADR 002 row records the difference.
- **Accuracy is the reference** (ADR 001).
  - The correctness bar is the accurate value of the source's algorithm (binary64, correctly rounded primitives),
    within the tolerance class the port plan (§6) assigns.
  - Two implementations must agree on every row: the Python model (`scripts/oracle/gen.py`, written from the Rust
    text before the Cyrius module) and the Cyrius port.
  - **No Rust in the tooling**: no cargo step, no Rust crate, no Rust binary.
- **Transcribe stateful and iterative code exactly**: same operation order, iteration caps and termination tests as the
  source. This covers:
  - every `tick()`;
  - `BrainState`'s sub-stepping;
  - the Izhikevich 0.5 ms sub-steps and the LIF refractory split;
  - the sleep transition loop;
  - the absorption Newton solve;
  - std's `BinaryHeap` algorithm for the spike queue.

  Single-step rows and trajectories (class T) check them. An algebraically equal rewrite is not a transcription.
- **Rust NaN semantics are load-bearing.** `f64::max(NaN, x)` is `x`, and `clamp` lets a NaN through. The port's
  `_msk_min` / `_msk_max` / `_msk_clamp` and the stdlib's `f64_min` / `f64_max` / `f64_clamp` (since cyrius 6.7.21) both
  do that; `src/` uses its own because they are inlined. Never write one as a bare comparison.
- **Stdlib-first.** Use the Cyrius stdlib (math, sakshi, log, bayan, freelist, …) and rasayan for everything they
  provide. Where they fall short, use a local stand-in marked `UPSTREAM(Ln)` with a ledger row, and file the gap
  upstream with the numbers that show it (port plan §10).
- **Accuracy over glibc parity.** Transcendentals are correctly rounded and give the same bits on every target. Never
  pick a primitive because it matches glibc's bits.

### Benchmarks and tests

- **Never skip benchmarks.** Numbers don't lie, and the benchmark record is the proof. Speed is measured, not gated.
- **Tests + benchmarks are the way.** The coverage target is 80%+ (`cyrius coverage --exec`).
- **Own the stack.** If an AGNOS library wraps an external capability, depend on the AGNOS library.
- **No magic.** Every operation is measurable, auditable, traceable.

### Cyrius forms of the Rust rules

- **Enums are append-only**, with explicit values that are never renumbered; this is the Cyrius form of
  `#[non_exhaustive]`. Variant names are global, so they carry the `MSK_` prefix. Property functions `match` with an
  `_ =>` arm.
- **`#must_use` on all pure functions**, plus `#pure` where it applies.
- **`#inline` on hot paths** where a benchmark shows it helps.
- **`str_builder` into caller buffers over temporaries** (Rust's "`write!` over `format!`").
- **Borrow pointers over copies** (Rust's "Cow over clone"). Stepped state is passed as `p: *T` and called with `&x`,
  because a by-value struct over 8 B is a copy. Types that own buffers (`BrainState`, `Circuit`, `SpikingNetwork`,
  `PharmacologyState`, `DrugProfile`) are copied with `msk_<type>_clone`, never by struct assignment.
- **Column tables and sorted arrays over `hashmap`.** Never iterate a `hashmap`: its seed is random per process.
- **Profiles for optional stacks.** `[lib]` holds the science, logging and the bhava bridge. `[lib.biochemistry]`
  adds rasayan.

### Logging, errors and memory

- **Events where Rust emits them.** Each `tracing` event becomes a level-gated helper (`_msk_trace` / `_msk_debug` /
  `_msk_warn`) that tests `sakshi_get_level()` before formatting any field. Never use a raw `sakshi_span_enter`: it has
  no level check (`sakshi_span_enter_at` has one).
- **No aborts in library code.** `src/` never uses `+?`, `-?` or `*?` (they exit the process), `assert_fatal`,
  `panic`, `unwrap` or `result_unwrap`. Errors return a value-form `Result` with an `MSK_ERR_*` code.
- **Results through out-pointers.**
  - A wide result fills the caller's `out: *T`, and the function returns a value-form `Result`. Never return a freshly
    allocated record in the payload.
  - Growable data lives in freelist-owned buffers with reserved capacity.
  - No `vec_push` in `src/`: it aborts the process when an allocation fails.
- **No allocation in a steady-state `tick`.** The global heap never frees, so per-tick storage is the caller's, the
  stack's, or a buffer reserved in advance (D8).

### f64 hygiene

- Bind every builtin or call result to a `: f64` local before using it in an operator or comparison.
- The left operand decides the operator's type. Write `0.0 - x` / `x * 2.0`, never `0 - x` / `2 * x`.
- Wherever Rust writes a negation `-x`, write unary minus on a typed `f64` (or `f64_neg(x)`), never `0.0 - x`. For
  x = +0, Rust's `-x` is −0 but `0.0 - x` is +0, and a zero's sign shows in class A rows and in JSON.
- Pass f64 literals as `3.0`, never `3`, because an integer keeps its bits in an f64 slot.
- Never put hex in a `const`: it is an integer. Write f64 bit patterns as `var x: f64 = 0x…`.
- No exponent notation in literals; it is a compile error at the pin. Generated files write decimals positionally.
- **Never test an f64 for truth** (`if (x)`, `!x`): it tests the raw bits, so −0.0 is true, and the compiler warns.
  Compare explicitly.
- **Never use `%` on f64 values.** It takes the integer remainder of the bit patterns, and the compiler warns. Use the
  stdlib's `f64_fmod` or `f64_rem_euclid`.
- **Never use `f32`** (D1). If a boundary ever needs one, convert explicitly with `f32_from` / `f32_to`.

### Language and library rules

- Never `alloc_reset` in the library: it frees the caller's blocks too.
- Never keep a pointer to a heap block in a global: the caller may reset the allocator it came from. Keep the value.
- Attributes belong to functions. `#must_use` or `#inline` before a `var` or `const` is dropped with a warning.
- A `Result` carries no struct: write a wide result through an out-pointer.
- A `str_builder` is laid out by `str_builder_new` or, on the stack, by `_msk_sb_on`, whose three-word header only the
  `_msk_sb_*` writers may take. Never pass one to a `str_builder_*` function.

### Generated data, names and build

- **Constants and tables are generated, never typed by hand.** They come from `scripts/oracle/spec_values.py`, 1.3.0's
  values frozen at 2.0.1: every `const`, every `Default` literal and the drug presets. `gen.py` writes them, and
  `--check` proves them current. A change edits the value there.
- **Names.** Public names carry a written `msk_` prefix: `msk_*` fns, `Msk*` structs, and `MSK_*` constants, enum
  members and error codes. Private helpers use `_msk_` (D4).
- Build with `cyrius build`, not raw `cat file | cc5`; the manifest auto-resolves deps.
- Source files only need project includes; the stdlib auto-resolves from `cyrius.cyml`.
- `var buf[N]` = N **bytes**, not N entries.
- `p + n` on a typed pointer steps `n · sizeof(T)`, not n bytes.

## DO NOT

- **Do not commit or push** — the user handles all git operations (commit, push, tag); this includes `git add`,
  `git mv` and anything else that stages
- **NEVER use `gh` CLI** — use `curl` to GitHub API only
- **Do not let anything read Rust** — no script, gate or CI step reads, compiles or runs Rust source: not `rust-old/`,
  not the tag `1.3.0` (2.0.1). The oracle's reference is accuracy, not the language. `rust-old/` is the maintainer's
  to delete; no Rust fixes, no Rust releases
- **Do not add Rust to the tooling** — no cargo step, crate or binary in `scripts/` or the gates (ADR 001)
- **Do not drop or defer Rust functionality** — everything ports
- Do not modify `lib/` files (vendored stdlib / dep snapshots)
- Do not hardcode toolchain versions in CI YAML — `cyrius = "X.Y.Z"` in `cyrius.cyml` is the source of truth
- Do not widen a parity tolerance class to make a row pass
- Do not add unnecessary dependencies — keep it lean
- Do not abort or panic in library code
- Do not skip benchmarks before claiming performance improvements
- Do not skip tests before claiming changes work
- Do not commit `build/`, `tests/golden/` (generated; its digests are committed) or `rust-old/target/`

## Documentation Structure

```
Root files (required):
  README.md          — quick start, features, dependency stack, consumers, license
  CHANGELOG.md       — per-version changes (Added/Changed/Fixed/Removed)
  CLAUDE.md          — this file (development process, principles, DO NOTs)
  CONTRIBUTING.md    — fork, branch, cleanliness check, PR workflow
  SECURITY.md        — supported versions, scope, reporting
  CODE_OF_CONDUCT.md — Contributor Covenant
  LICENSE            — GPL-3.0-only

docs/:
  development/mastishk-port-plan.md — the port plan of record
  development/state.md              — live state
  development/roadmap.md            — the port, then the releases after it
  development/port-parity.md        — measured parity baselines and probe results (M0 steps 8–9)
  benchmarks-rust-v-cyrius.md       — Rust vs Cyrius benchmark record
  adr/NNN-title.md                  — architectural decision records (template.md)
  architecture/                     — module map, data flow, non-obvious constraints
  guides/                           — task-oriented how-tos
  examples/                         — runnable Cyrius examples (M8)
rust-old/                           — the Rust 1.3.0 crate: read by nothing since 2.0.1, the maintainer's to delete
```

## CHANGELOG Format

Follow [Keep a Changelog](https://keepachangelog.com/):

```markdown
# Changelog

## [Unreleased]
### Added — new features
### Changed — changes to existing features
### Fixed — bug fixes
### Removed — removed features
### Performance — benchmark-proven improvements (include numbers)

## [X.Y.Z] - YYYY-MM-DD
### Added
- **module_name** — what was added and why
```

Rules:
- Every PR/commit that changes behavior gets a CHANGELOG entry
- Performance claims MUST include benchmark numbers
- Breaking changes get a **Breaking** section with migration guide
- Group by module when multiple changes in one release
