# mastishk — Current State

> Refreshed every milestone part. `CLAUDE.md` is preferences/process/procedures (durable); this file is **state**
> (volatile).

## Version

**1.3.0** in `VERSION`, which stays at 1.3.0 until the port's release milestone (M8) sets 2.0.0. The Rust crate 1.3.0
(tag `1.3.0`, `989d71b`) is the last Rust release, and the functional spec for the port.

## Port progress

The plan of record is [`mastishk-port-plan.md`](mastishk-port-plan.md), with decisions D1–D14 accepted 2026-12-02
(ADR 001).

| Milestone | Status |
|---|---|
| M0 part 1: steps 0–3 (freeze checks, scaffold, repairs, ADRs, manifest) | done 2026-12-02 |
| M0 part 2: steps 4–7 (math check, reference tooling, data generation, parity harness) | next |
| M0 part 3: steps 8–10 (three-target baselines, probes P1–P11, upstream drafts) | — |
| M1–M8 | — |

**M0 part 1, 2026-12-02:**
- **Step 0:** 1.3.0 is tagged, and the benchmark record at that code is in `rust-old/bench-history.csv` (17 rows,
  2026-12-01T19:53:58Z). Two items are open for the maintainer: publishing 1.3.0 to crates.io if not yet done (bhava
  depends on `mastishk = "1"`), and checking crates.io reverse dependencies. The check was not run from here because it
  would send the crate name to an outside service; it is
  `curl -s https://crates.io/api/v1/crates/mastishk/reverse_dependencies`.
- **Step 1:**
  - `cyrius port .` moved the crate into `rust-old/`, with its sources, tests, benches, example, manifest, `Makefile`,
    `deny.toml`, `codecov.yml`, `bench-history.csv`, `benchmarks.md` and the 3.9 GB `target/`, which is ignored.
  - Moved by hand into `rust-old/`: the Rust CI and release workflows (`rust-old/.github/workflows/`),
    `scripts/bench-history.sh`, `scripts/version-bump.sh`, `docs/architecture/overview.md` and `docs/guides/usage.md`.
  - `rust-old/Cargo.lock` stays ignored.
- **Step 2:** the scaffold overwrote what cyrius issue `2026-11-08-cyrius-port-clobbers-project-docs-and-omits-bench`
  describes, plus `docs/adr/README.md` and `template.md`. The repairs:
  - restored from the pre-scaffold backup: `roadmap.md` and the ADR index and template;
  - `CLAUDE.md` rewritten as this repo's process with the Cyrius rule translations;
  - the scaffold's Cyrius CI and release workflows kept; they gain `test --bounds`, `deps --locked`, `audit` and the
    reference checks with `scripts/gates.sh` at M0 part 3;
  - the six scaffold stubs documented, so `cyrius audit` passes;
  - ADRs 002–005 written.
- **Step 3:** `cyrius.cyml` has `version = "${file:VERSION}"`, `bench` in `[test] stdlib`, `math` in `[deps]`, and an
  optional `[deps.rasayan]` (tag 2.0.1) behind `[features] biochemistry`, which is not resolved without the feature.
  `[lib]` and `[lib.biochemistry]` are added when the first module lands.
- **Checks:**
  - `cyrius deps` locks 28 stdlib leaves;
  - `cyrius build`, `cyrius test` (2 of 2) and `cyrius bench` run;
  - `cyrius audit` is clean: fmt, lint, docs, tests and bench.

## Toolchain

- **Cyrius pin**: `6.7.18` (in `cyrius.cyml [package].cyrius`)
- **Reference tooling**: Python 3 (stdlib) plus MPFR (`libmpfr.so.6`) through ctypes, from M0 part 2. No Rust.

## Source

- **Rust spec:** 10,850 lines at `rust-old/`, of which 4,628 are library code; frozen and read as text.
- **Cyrius port:** the scaffold only (`src/main.cyr` and the test, bench and fuzz stubs).

## Tests

The smoke suite has 2 assertions. The Rust test ledger stands at 0 of 325 (289 unit, 36 integration).

## Dependencies

- **stdlib** (`[deps]`): string, fmt, alloc, vec, str, syscalls, io, args, math.
- **test stdlib**: assert, bench.
- **optional**: rasayan 2.0.1 (`biochemistry`).

## Consumers

bhava 2.0.0 (Rust) uses crates.io mastishk 1.x through its `neuroscience` feature. No Cyrius consumer yet.

## Next

M0 part 2: the math check (step 4), the Python reference tooling in `scripts/oracle/` (step 5), data generation
(step 6) and the parity harness (step 7).
