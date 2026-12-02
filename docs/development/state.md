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
| M0 part 2: steps 4–7 (math check, reference tooling, data generation, parity harness) | done 2026-12-02 |
| M0 part 3a: `scripts/gates.sh`, `cr_verify.py`, probes P1–P4 and P10 | done 2026-12-02 |
| M0 part 3b: probes P6, P7, P8, P9 and P11, the upstream drafts | done 2026-12-02 |
| **M0** | **done 2026-12-02** |
| M1 Foundation | next |
| M2–M8 | — |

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

**M0 part 2, 2026-12-02** (in bites 2a–2c):
- **Step 4, the math check:** `scripts/probes/p0_math.cyr`. Its 108 lines shared with rasayan's probe are
  byte-identical on this toolchain, plus mastishk's two findings: `as u64` (ADR 002 row 15) and the silent f64 `%`.
  Details in `port-parity.md` §0.
- **Step 5, the reference tooling** (`scripts/oracle/`, Python and MPFR only):
  - `golden.py`;
  - `mpfr_ref.py`: `exp`, `log`, `pow` and `cos` in binary64, plus binary32 for class F;
  - `rustsrc.py`, the spec's readers;
  - `gen.py`, with `--write`, `--check` and `--digests`;
  - `digests.txt`. `tests/golden/` is ignored.
- **Step 6, data generation:**
  - `src/constants.cyr` holds 54 consts from 53 items, with the coverage of all 54 `const` / `static` items proved;
  - `tests/parity_const.cyr` is generated beside it;
  - each module's `Default` literals now come with that module (plan §5 step 6, amended).
- **Step 7, the parity harness:**
  - `tests/parity.tcyr` runs on rasayan's `parity_core.cyr` and `ulp.cyr`;
  - kimiya 2.0.1's correctly rounded `exp`, `ln`, `pow` and `cos` are vendored as `src/crmath*.cyr`
    (`scripts/vendor_crmath.py`, 45 functions and 39 tables);
  - `src/mathx.cyr` holds the Rust-semantics helpers and an exact `fmod` from hisab 3.5.0;
  - `[lib]` holds those four files; `dist/mastishk.cyr` is 3,512 lines.
- **Corpus:** 5,876 rows (constants 53; math 5,823: A 2,551, B 592, C 2,680), **all ok** on x86_64 ELF, `--bounds`,
  PE and aarch64, with identical per-function lines apart from the builtins' target-dependent shadow lines
  (`port-parity.md` §2a). `cyrius audit` is clean.
- **CI** now installs MPFR, regenerates the corpus, checks the digests, the vendored primitives and the bundle, and
  runs `cyrius test` and `test --bounds`.

**M0 part 3a, 2026-12-02:**
- **`scripts/gates.sh`**: every gate, one target at a time, logs in `build/gates/`. The first full run took 126 s
  and every step exited 0:
  - the reference checks and the quick MPFR sweep on three targets;
  - the build with no warnings, and the bundle;
  - parity with one summary line across ELF, `--bounds`, PE and aarch64;
  - bench, fuzz, per-file fmt/lint/doc, vet, the lock, audit and the probes.

  Coverage and the two ledgers skip until M1, and the example until M8.
- **`scripts/oracle/cr_verify.py`**: rasayan's sweep, with kimiya's `cos` families. The full run covered 5.16 million
  arguments with 0 mismatches against MPFR, the accurate path forced on about 403,000, and the same bits and flags on
  all three targets (`port-parity.md` §2b).
- **Probes** (`scripts/probes/run.sh`; `port-parity.md` §3):
  - **P1**: sub-step counts, 40,619 cases;
  - **P4**: the absorption Newton solve, 100,018 cases with bits and iteration counts;
  - P1 and P4 are identical to their Python references on ELF, aarch64 and PE;
  - **P3**: the spike heap; five traces, up to 10⁶ operations, identical to Rust's algorithm, model included;
  - **P2**: BrainState is 2,736 bytes in 38 struct types. Every claim holds: the field-store-of-call issue
    reproduces and the workaround is right, the ledger index helper works, and a deep clone is needed for buffers.
    Struct assignment is 72× faster than `memcpy`;
  - **P10**: rasayan's 8 diagnostics, and `%` on f64 has none.

**M0 part 3b, 2026-12-02:**
- **P6** (Python only), the f32 stall table, in ADR 005:
  - 123 dt-driven statements, as 166 processes, with the list proved complete against the spec;
  - at 60 fps, 9 statements stall and 8 bias by at least 1%; 6 are wrong even at 1 s, and so at every tick rate;
  - new findings: the PK clock stops at 6.07 d at 60 fps, so a long-lived drug is never cleared; the circadian clock
    runs 18% slow from 16 to 24 h; receptor availability freezes over most of its range.
- **P7:** a raw sakshi span costs +170–210 ns on a ~360 ns tick even when filtered out; a gated span costs +3–13 ns.
  D10 holds.
- **P8:**
  - `src/fmtf.cyr` is vendored from impetus (`scripts/vendor_fmtf.py`), identical to ushma's copy;
  - it writes serde_json's f64 text and Rust's Display text byte for byte on 22,241 doubles;
  - bayan reads 12,444 1.x f32 texts to the nearest f64, as numbers and through a document's tree;
  - the result is identical on three targets.
- **P9:**
  - `cyrius deps --features biochemistry` locks rasayan 2.0.1 (`f04fea2`) and vendors `lib/rasayan.cyr`;
  - no name collides (1,442 against 167);
  - the eight bridges give identical bits on three targets;
  - the project now resolves with the feature everywhere: CLAUDE.md, CI and the gates.
- **P11:** correctly rounded `exp` costs 51 ns and `pow` 146 ns. The transcribed HPA tick runs at about 340 ns against
  Rust's 29.2 ns, so the plan's estimate is revised to 3–12×. The bit-identical exp cache and hand-inlined helpers are
  the remedies, measured at their milestones.
- **`[deps]`** gained `sakshi`, `log` and `bayan`.
- **P5** moved to M5 and M6.
- **Upstream:** three addenda are drafted in `docs/development/issues/` (field-store-of-call, `memcpy`, sakshi's
  ungated spans), for the maintainer to file.
- **Gates:** `scripts/gates.sh` exits 0 in 220 s, with all eleven probes in its gate.

## Toolchain

- **Cyrius pin**: `6.7.18` (in `cyrius.cyml [package].cyrius`)
- **Reference tooling**: Python 3 (stdlib) plus MPFR 4.2.2 (`libmpfr.so.6`) through ctypes. No Rust.

## Source

- **Rust spec:** 10,850 lines at `rust-old/`, of which 4,628 are library code; frozen and read as text.
- **Cyrius port:** the foundation only. `src/constants.cyr` is generated, `src/crmath*.cyr` is vendored from
  kimiya, and `src/mathx.cyr` holds the helpers. No spec module is ported yet.

## Tests

- **Parity corpus:** 5,876 golden rows, all ok on three targets.
- **Smoke suite:** 2 assertions.
- **Rust test ledger:** 0 of 325 (289 unit, 36 integration).

## Dependencies

- **stdlib** (`[deps]`): string, fmt, alloc, vec, str, syscalls, io, args, math, sakshi, log, bayan.
- **test stdlib**: assert, bench, overflow.
- **optional**: rasayan 2.0.1 (`biochemistry`), commit-pinned at `f04fea2`; resolve with
  `cyrius deps --features biochemistry`.

## Consumers

bhava 2.0.0 (Rust) uses crates.io mastishk 1.x through its `neuroscience` feature. No Cyrius consumer yet.

## Next

M1, Foundation (port plan §7):
- `src/error.cyr`, with the `MSK_ERR_*` codes and `validate_dt`;
- the logging helpers on sakshi, with `MASTISHK_LOG`;
- `src/json.cyr`'s writers and readers on `fmtf.cyr` and bayan;
- the `msk_` surface-parity and Rust-test-ledger scripts.

**P5**, the 10⁶-tick soaks, runs at M5b and M6.
