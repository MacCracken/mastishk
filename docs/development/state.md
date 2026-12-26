# mastishk — Current State

> Refreshed every milestone part. `CLAUDE.md` is preferences/process/procedures (durable); this file is **state**
> (volatile).

## Version

**2.1.0** in `VERSION`: the move to cyrius 6.7.24 and rasayan 2.1.0, with the stdlib's functions in place of the
copies mastishk carried, and JSON read closer to serde_json ("2.1.0 progress" below). No public name or signature
changed. The release attaches the two bundles (`mastishk-2.1.0.cyr`, `mastishk-biochemistry-2.1.0.cyr`) beside the
tarball, in `SHA256SUMS`. `cyrius.cyml` reads the version through `${file:VERSION}`, and both bundles carry it.
**2.0.2**, the static-data patch for bhava's re-pin ("2.0.2 progress" below), is tag `2.0.2` at `a64482f`.
**2.0.1**, the P(-1) audit's release ([`audit-2.0.1.md`](audit-2.0.1.md)), is tag `2.0.1` at `2f7aea2`.
**2.0.0** was released 2026-12-05 UTC: tag `2.0.0` at `5ec6041`. The Rust crate 1.3.0 (tag `1.3.0`, `989d71b`) is
the last Rust release, and was the functional spec for the port.

## Port progress

The plan of record is [`mastishk-port-plan.md`](mastishk-port-plan.md), with decisions D1–D14 accepted 2026-12-02
(ADR 001).

This section and the progress sections after it are dated records: each keeps the files, the versions and the counts of
its time. The current ones start at [Static data](#static-data).

| Milestone | Status |
|---|---|
| M0 part 1: steps 0–3 (freeze checks, scaffold, repairs, ADRs, manifest) | done 2026-12-02 |
| M0 part 2: steps 4–7 (math check, reference tooling, data generation, parity harness) | done 2026-12-02 |
| M0 part 3a: `scripts/gates.sh`, `cr_verify.py`, probes P1–P4 and P10 | done 2026-12-02 |
| M0 part 3b: probes P6, P7, P8, P9 and P11, the upstream drafts | done 2026-12-02 |
| **M0** | **done 2026-12-02** |
| M1 part 1: error, its rows and tests, surface parity, the Rust-test ledger | done 2026-12-02 |
| M1 part 2: logging, `MASTISHK_LOG`, fuzz, the M1 benches | done 2026-12-02 |
| M1 part 3a: `src/json.cyr`, its rows, `json_xcheck.py` | done 2026-12-02 |
| M1 part 3b: Debug's primitives, rustc's str escape set | done 2026-12-02 |
| **M1** | **done 2026-12-02** |
| M2a part 1: neurotransmitter | done 2026-12-02 |
| M2a part 2: receptor's enums, ReceptorState, ReceptorOccupancies | done 2026-12-02 |
| M2a part 3: ReceptorMap | done 2026-12-02 |
| **M2a** | **done 2026-12-02** |
| M2b part 1: Hill, DrugMechanism, the bindings, Absorption, the transmitter maps | done 2026-12-02 |
| M2b part 2: DrugProfile and its presets, ActiveDrug, the absorption cache | done 2026-12-02 |
| M2b part 3a: the effect ledger, PharmacologyState's tick | done 2026-12-02 |
| M2b part 3b: PharmacologyState's serde (the 1.1 migration) and Debug | done 2026-12-02 |
| **M2b** | **done 2026-12-02** |
| M3 part 1: hpa | done 2026-12-02 |
| M3 part 2: chronobiology | done 2026-12-02 |
| M3 part 3: sleep | done 2026-12-02 |
| M3 part 4: inflammation, gut_brain, autonomic | done 2026-12-02 |
| **M3** | **done 2026-12-02** |
| M4 part 1: regions (PFC, amygdala, hippocampus, basal ganglia, cerebellum) | done 2026-12-02 |
| M4 part 2: regions (reward circuit, locus coeruleus, raphe, ACC, insula) | done 2026-12-02 |
| M4 part 3: dmn, eeg | done 2026-12-02 |
| M4 part 4: circuit | done 2026-12-02 |
| **M4** | **done 2026-12-02** |
| M5a: spiking neurons and rules | done 2026-12-03 |
| M5b part 1: the spike heap and the network's tick | done 2026-12-03 |
| M5b part 2: the network's serde and Debug, P5's soak | done 2026-12-03 |
| **M5** | **done 2026-12-03** |
| M6 part 1: coupling | done 2026-12-03 |
| M6 part 2: brain's leaf types | done 2026-12-03 |
| M6 part 3a: BrainState's struct, Default, Clone and small methods | done 2026-12-03 |
| M6 part 3b: BrainState's tick | done 2026-12-03 |
| M6 part 3c: BrainState's serde and Debug | done 2026-12-03 |
| M6 part 3d: the reference sessions, P5's BrainState half | done 2026-12-04 |
| **M6** | **done 2026-12-04** (its last test, which calls the bridge, ported with M7 part 1) |
| M7 part 1: bridge | done 2026-12-04 |
| M7 part 2: biochemistry, `[lib.biochemistry]` | done 2026-12-04 |
| **M7** | **done 2026-12-04**: every Rust module ported, 325 of 325 tests |
| M8 part 1: the example, the nested fields' addresses | done 2026-12-04 |
| M8 part 2: the migration guide, the user docs, `scripts/doc_examples.py` | done 2026-12-04 |
| M8 part 3: the release benchmark record, `VERSION` 2.0.0, CI, the 2.0.0 CHANGELOG | done 2026-12-04 |
| **M8** | **done 2026-12-04**: 2.0.0, the port complete |

**M0 part 1, 2026-12-02:**
- **Step 0:** 1.3.0 is tagged, and the benchmark record at that code is in `rust-old/bench-history.csv` (17 rows,
  2026-12-01T19:53:58Z). Two items are open for the maintainer: publishing 1.3.0 to crates.io if not yet done (bhava
  depends on `mastishk = "1"`), and checking crates.io reverse dependencies. (Closed 2026-12-08: 1.3.0 is published.
  bhava's Rust lock pins crates.io mastishk 1.3.0, checksum `7863ff78…`.) The check was not run from here because it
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

**M1 part 1, 2026-12-02:**
- **`src/error.cyr`:**
  - the `MSK_ERR_*` codes, in `MastishkError`'s variant order, plus three Cyrius-only codes;
  - `msk_error_name` and `msk_error_message`;
  - `_msk_validate_dt`;
  - thiserror's Display of every variant through four `msk_error_display_*` writers. Each writes into a caller's
    buffer, never grows it, and returns the whole length (ADR 002 row 2);
  - Rust's `{:?}` of a str (`_msk_debug_str`), which M2b's and M4's Debug writers reuse. A text is read as
    `from_utf8_lossy` reads it (ADR 002 row 16).
- **`src/ucd.cyr`** held the Grapheme_Extend ranges the stdlib lacks (`UPSTREAM(L3)`). Part 3b replaced it with rustc's
  own escape set (`src/str_debug_data.cyr`), after pravash's recording showed the rule wrong on 6 code points.
- **Rows:** error has 656, all ok. **Rust tests:** error.rs's 3 and tests/integration.rs's 4 error-Display tests.
- **Bookkeeping:** `scripts/surface_parity.py` (error: 9 of 9) and `scripts/rust_test_ledger.py`
  (`docs/development/rust-test-ledger.md`) run in the gates.
- **Gates:** `scripts/gates.sh` exits 0 in 122 s. All 6,532 rows are ok on ELF, `--bounds`, PE and aarch64, with one parity summary across them. Surface parity and the Rust-test ledger run in the gates and pass. `cyrius audit` caught an undocumented `main` in `tests/error.tcyr` on the first run, fixed

**M1 part 2, 2026-12-02:**
- **`src/logging.cyr`:**
  - `msk_log_init` and `msk_log_init_with_level` read `MASTISHK_LOG` (rasayan's grammar, mastishk's name; ADR 002
    row 8);
  - the event helpers for 1.3.0's 39 `trace!` and 25 `debug!` sites. A site tests its level first, 5 ns filtered
    out, and builds its event on the stack.
- **Rows:** logging has 196, all ok. `logging_xcheck.py` compares the forms with Rust's own filter through rasayan
  2.0.1's frozen measurement: 98 read and identical, 37 refused with Rust's level anyway, 61 refused where Rust's
  differs (port-parity §4.2).
- **Tests:** `tests/logging.tcyr`, 108 assertions; logging.rs has no Rust test.
- **Fuzz:** `tests/mastishk.fcyr` runs 50,000 inputs through `MASTISHK_LOG` and the text writers.
- **Benches:** `tests/mastishk.bcyr` covers the dt check, event sites, the env reader and the text writers.
- **Performance:** `_msk_debug_str` made one category lookup a char (7.96 → 6.20 µs for 12 chars); part 3b's table
  took it to 0.59 µs.
- **Fixed:** `surface_parity.py` would have missed 14 of pharmacology's 48 public items, because it cut at an inner
  `#[cfg(test)]`.
- **Gates:** `scripts/gates.sh` exits 0 in 144 s. All 6,728 rows are ok on ELF, `--bounds`, PE and aarch64, with one parity summary across them. The logging cross-check, fuzz, benches, surface parity (error 9 of 9, logging 2 of 2) and the ledger all pass

**M1 part 3a, 2026-12-02:**
- **`src/json.cyr`:** rasayan's helpers with mastishk's names, plus a bool and a Vec length.
  - The writers produce serde_json's text and never abort: each reserves first, and a refused reserve returns -1.
  - The readers apply serde's derive rules on bayan's tree, an f64 correctly rounded (a 1.x f32 text reads as the
    nearest f64 of the text).
- **Rows:** json has 20,429, all ok, 16 accepted under ADR 004 (bayan's filed gaps). `json_xcheck.py` runs the model
  over rasayan's 19,943 rows of serde_json's own output: 0 differences.
- **Tests:** `tests/json.tcyr`, 80 assertions. The readers join the fuzz harness, and three benches join the bench
  file (an f64's text 3.35 µs, a TransmitterState written 2.15 µs and read 3.18 µs).
- **Gates:** `scripts/gates.sh` exits 0 in 143 s. 27,141 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, with one parity summary across them; both cross-checks, fuzz, benches, surface parity and the ledger pass

**M1 part 3b, 2026-12-02:**
- **`src/debug.cyr`:** Rust's `{:?}` of an f64 and the `{:?}` / `{:#?}` layout of core's DebugStruct, DebugTuple and
  DebugList, with an Option, an f64 list and an all-f64 struct helper. The writers take the allocator and reserve
  first, as the JSON writers do.
- **Checked against rustc:** `debug_xcheck.py` runs the models over pravash's recordings of rustc (6,871 doubles, 44
  struct rows in both forms): 0 differences.
- **Fixed:** the same recordings showed part 1's string escape rule wrong on 6 code points, so `src/str_debug_data.cyr`
  now vendors rustc's own escape set from pravash. It replaces `src/ucd.cyr`, its extract and ledger row L3, and the
  issue draft is withdrawn. `{:?}` of 12 non-ASCII-heavy chars: 6.20 → 0.59 µs.
- **Rows:** debug has 9,544, all ok (error now 660). **Tests:** `tests/debug.tcyr`, 32 assertions.
- **Gates:** every check of `scripts/gates.sh` passes (185 s): 36,689 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64 with one parity summary; the three cross-checks, both vendor checks, fuzz, benches, surface parity and the ledger

**M1 done 2026-12-02.**

**M2a part 1, 2026-12-02:**
- **`src/neurotransmitter.cyr`:** TransmitterState and NeurotransmitterProfile, every method, the Default (generated:
  `src/neurotransmitter_data.cyr`), the serde codecs with 1.x's missing fields defaulted, the Debug writers and the
  three events. `_MSK_GUARD_EPSILON` (2⁻²³, D12) joins `src/mathx.cyr` with the first guard.
- **Rows:** 2,094, all ok (1,445 class C at 0 ulp, 644 A, 5 trajectories T). The harness now gates every class C
  row; its bound table had covered only the four primitives.
- **Tests:** `tests/neurotransmitter.tcyr`, 28 assertions: the 12 Rust unit tests, 2 integration tests and the events.
  Surface parity: neurotransmitter 19 of 19. Ledger: 21 of 325.
- **Bench:** `neurotransmitter_tick_all` 938 ns against Rust's 67.07 ns (14.0×), recorded in
  `docs/benchmarks-rust-v-cyrius.md`; the `exp` cache is its named remedy.
- **Gates:** `scripts/gates.sh` exits 0 in 216 s: 38,783 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them. `mpfr_ref.py --check` now counts a module's class C rows (1,450), which `gen.py --check` re-derives, and still re-checks the 2,680 primitive rows against MPFR

**M2a part 2, 2026-12-02:**
- **`src/receptor.cyr`:** TransporterType and ReceptorSubtype (append-only `MSK_` members, names, serde, Debug),
  ReceptorState (`new`, `tick`, and the private `tick_with_ema_alpha`, `relax`, `time_to_reach`,
  `occupancy_ema_alpha`, `is_quiescent`), ReceptorOccupancies (Default, `get`, `add`, `net_of`), and each type's
  codecs and Debug. `src/receptor_data.cyr` is generated: the name lists, as tables of a literal's bytes, because a
  19-name literal passes lint's 120 columns and Cyrius has no literal concatenation.
- **Helpers:** `_msk_jr_unit` and `_msk_name_at` in `src/json.cyr`, `_MSK_INF` in `src/mathx.cyr`.
  `json_xcheck.py` adds pravash's 20 recordings of serde_json reading unit enums (0 differences).
- **Rows:** 7,050, all ok (6,626 class C at 0 ulp, 417 A, 7 trajectories T).
- **Tests:** `tests/receptor.tcyr`, 82 assertions: 14 of receptor.rs's 19 tests (the other 5 need ReceptorMap) and
  the port's own checks. Surface parity (receptor not yet PORTED): 42 of 51, the 9 missing are ReceptorMap's.
  Ledger: 35 of 325.
- **Benches:** one receptor's tick, 162 ns steady and 185 ns across its baseline. Rust benches only the whole map
  (part 3's twin).
- **Gates:** `scripts/gates.sh` exits 0 in 233 s: 45,833 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free. The first run caught `dist/mastishk.cyr` stale (receptor joined `[lib]`); `cyrius distlib --all` regenerated it.

**M2a part 3, 2026-12-02:**
- **`src/receptor.cyr`:** ReceptorMap: the Default (generated from its literal and its ten serde default functions,
  checked to be the same functions), `get` / `get_mut` returning a `*MskReceptorState` (0 outside the enum),
  `is_quiescent`, `tick_all` with one EMA factor for all 19 and the quiescent fast path, the codecs (a 1.x save without
  the ten later receptors reads with their defaults; sequences of 9 to 19) and Debug.
- **Rows:** 583 more, all ok (396 class C at 0 ulp, 184 A, 3 trajectories T); receptor has 7,633.
- **Tests:** `tests/receptor.tcyr`, 110 assertions: receptor.rs's 19 tests and the port's checks. receptor joins surface
  parity's and the ledger's PORTED lists: 51 of 51 public items; ledger 40 of 325, all 33 of M2a's due tests ported.
- **Bench:** the `receptor_map_tick_occupied` twin, 774 ns against Rust's 64.00 ns (12.1×; median of three runs,
  719–786 ns), just over the plan's revised 3–12×. One shared `exp` and one per occupied receptor (five) are about 300
  ns of it at P11's ~51 ns each.
- **Gates:** `scripts/gates.sh` exits 0 in 316 s: 46,416 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (67 of 68). The first run failed lint and audit on one 121-column comment line in the fuzz harness, rewrapped.

**M2b part 1, 2026-12-02:**
- **Split:** M2b is three parts. Part 1 is the pure core; part 2 the owned types (DrugProfile with its presets,
  ActiveDrug, the absorption cache as a fixed table); part 3 PharmacologyState (the ledger, `tick`, withdrawal, the
  1.1 migration, the two bench twins).
- **`src/pharmacology.cyr`:** `msk_hill_equation`; DrugMechanism; ReceptorBinding and TransporterBinding with codecs
  and Debug; the private `_MskAbsorption` (a tagged struct for Rust's data-carrying enum: new,
  relative_concentration, Debug) and `_msk_solve_rate_ratio_n` (probe P4's transcription, its iteration count out);
  the private transmitter maps as generated tables (`src/pharmacology_data.cyr`) and `_msk_mean_availability`.
  `_MSK_LN_2` joins `src/mathx.cyr`: `f32::consts::LN_2` becomes the f64 constant (D1, ADR 002 row 6).
- **A Rust semantic pinned:** std's float `Sum` folds from −0.0 (core's `float_iter_sum_identity` test), so
  `mean_availability`'s sum does too; only an all-(−0.0) sum shows it.
- **Rows:** 3,634, all ok (3,396 class C at 0 ulp, 238 A).
- **Tests:** `tests/pharmacology.tcyr`, 46 assertions: 7 of pharmacology.rs's 31 tests and the port's checks.
  Surface parity with pharmacology counted: 19 of 48, the rest parts 2 and 3. Ledger: 47 of 325.
- **Benches:** `msk_hill_equation` 150 ns (one `pow`), a cold absorption solve 543 ns, a Bateman concentration 103 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 242 s: 50,050 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (84 of 85).

**M2b part 2, 2026-12-02:**
- **`src/owned.cyr`** (new, in `[lib]` after debug): `msk_freelist_alloc()` wraps lib/freelist.cyr in lib/alloc.cyr's
  Allocator vtable; growable buffers are (pointer, length, capacity) words with reserve, push, free and clone
  helpers. An owned struct records its `owner` Allocator. `freelist` joins `[deps]` (45 locked).
- **`src/pharmacology.cyr`:** DrugProfile (new / new_a, the two adders, accessors, drop, deep clone, the six presets
  from generated constants), ActiveDrug (new as a move, the PK step, `is_negligible`, the occupancies, drop, clone),
  the absorption cache as a fixed 1,544-byte block, and both types' codecs and Debug.
- **Rows:** 1,279 more, all ok (1,095 class C at 0 ulp, 175 A, 9 T); pharmacology has 4,913.
- **Tests:** `tests/pharmacology.tcyr`, 80 assertions: 12 of pharmacology.rs's 31 tests and tests/integration.rs's
  `test_serde_drug_profile`. Surface parity with pharmacology counted: 37 of 48 (the rest PharmacologyState's, and
  two private `impl Default`s part 3 maps). Ledger: 53 of 325.
- **Benches:** a warm cache lookup 75 ns, a drug's PK step 112 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 245 s: 51,329 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 97% (113 of 116).

**M2b part 3a, 2026-12-02:**
- **Split:** part 3 is two bites: 3a the state's behaviour, 3b its serde (with the 1.1 `clearance_snapshot` read) and
  Debug, and the two tests that need them.
- **`src/pharmacology.cyr`:** `_MskDrugEffects` (both ledgers: a flag, 12 offsets, 12 multipliers, consecutive
  fields), `_MskClearanceSnapshot` (the 1.1 snapshot with a presence flag), and MskPharmacologyState (`default` /
  `default_a`, `administer`, `gaba_pam_multiplier`, `remove_effects`, `tick`, `drop`, `clone`), with the DEBUG and
  TRACE events. The cache block is allocated with the state; `administer` reserves the drug buffer; `tick`
  allocates nothing (a test counts both the owner's and the heap's allocations over a thousand ticks).
- **Rows:** 38 scenario rows (class T), all ok; pharmacology has 4,951.
- **Tests:** `tests/pharmacology.tcyr`, 126 assertions: 29 of pharmacology.rs's 31 tests and
  `test_serde_drug_profile`. Surface parity with pharmacology counted: 45 of 48 (the rest is 3b's serde and Debug;
  the two private `impl Default`s are mapped). Ledger: 70 of 325.
- **Benches:** the two twins, `pharmacology_tick_3drugs` 4,419 ns (16.3×) and `pharmacology_tick_idle` 219 ns
  (10.5×). Hand-inlining the quiescence check and `#inline` on the ledger helpers took them from 4,911 and 318 ns,
  and `receptor_map_tick_occupied` from 774 to 688 ns, every row unchanged.
- **Gates:** `scripts/gates.sh` exits 0 in 281 s: 51,367 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (122 of 124).

**M2b part 3b, 2026-12-02:**
- **`src/pharmacology.cyr`:** PharmacologyState's codecs (`to_json` / `_a`, `from_json` / `_a`: the serde attributes
  read from the source, a 1.1 save's `clearance_snapshot` kept for the first removal and never written back) and
  Debug (every field by its Rust name), with AppliedDrugEffects' and the snapshot's codecs and Debug.
- **Rows:** 36 more (5 written, 5 Debug, 26 read: 2.0's documents, a 1.1 save, a null or short snapshot, a short or
  defaulted ledger, the sequence form of 1 to 6, unknown members, serde's refusals), all ok; pharmacology has 4,987.
- **Tests:** `tests/pharmacology.tcyr`, 136 assertions: all 31 of pharmacology.rs's tests and
  `test_serde_drug_profile`. pharmacology joins the PORTED lists: surface parity 48 of 48, ledger 72 of 325 with
  every due test ported. **M2b is done.**
- **Fuzz:** 339 of 50,000 inputs read as a PharmacologyState.
- **Gates:** `scripts/gates.sh` exits 0 in 257 s: 51,403 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (127 of 129). Before it: one run failed lint and audit on four long lines (rewrapped), and two runs caught a Wine-truncated PE log under load (load average 4–5): once `tests/json.tcyr` printed nothing and once the parity replay stopped after its math module, each exiting 0. The gates' summary checks exist for exactly this (gates.sh's header); the PE step then passed 5 of 5 full runs and 24 of 24 single-file runs on its own, and in the run above.

**M3 part 1, 2026-12-02:**
- **`src/hpa.cyr`:** HpaKinetics (Default, `scale_load_timescales` in place, `msk_hpa_kinetics_eq` for its derived
  PartialEq) and HpaState (Default, `stress`, `tick`, `is_stressed`, `is_chronic`), the private `per_second`, `rate`,
  `decay` and load rates, codecs (HpaKinetics' container `#[serde(default)]`; 1.x saves without `sensitization` and
  `kinetics`) and Debug, the two events. `src/hpa_data.cyr` is generated: field names and both Defaults.
- **Rows:** hpa has 1,878, all ok: `decay` and `tick` class C at 0 ulp, 670 class B, 155 class A, 27 scenarios
  (class T): every Rust test's run, the 66 min half-life, ten days to chronic and thirty to recover, the acute peak,
  dt-independence of a stressor's first ten minutes. The model checks every Rust test's assertion at f64.
- **Tests:** `tests/hpa.tcyr`, 94 assertions: hpa.rs's 17 tests and tests/integration.rs's two HPA tests. hpa joins
  the PORTED lists: surface parity 16 of 16 (which now checks a public struct's PartialEq), ledger 91 of 325 with
  every due test ported.
- **Fuzz:** 6,428 of 50,000 inputs read as an HPA type (any object, or a short number array, is a whole HpaKinetics).
- **Bench:** the `hpa_tick` twin is 329 ns, 11.3× Rust's 29.17 ns (re-measured quiet at the start of part 2; part 1's
  612 ns was taken at a load average of ~18). `#inline` on the three helpers changed nothing and was not kept.
- **Gates:** `scripts/gates.sh` exits 0 in 504 s (at that load): 53,281 rows ok and 16 accepted on ELF, `--bounds`,
  PE and aarch64, one parity summary across them, warning-free; function coverage 98% (145 of 147).

**M3 part 2, 2026-12-02:**
- **`src/chronobiology.cyr`:** CircadianState (Default: its literal, then the rhythms; `tick`, `signal_wake`,
  `set_photoperiod`, `serotonin_photoperiod_modifier`, `set_light`, `alertness`), the private `update_rhythms` and
  waveforms (`wrap_24` on the exact `rem_euclid`, `wrapped_offset`, `smooth_ramp` on `_MSK_PI`, the melatonin, light,
  cortisol and temperature curves), codecs (1.x saves without the two `default = "…"` fields) and Debug, the four
  events. `src/chronobiology_data.cyr` is generated.
- **Rows:** chronobiology has 6,281, all ok: the waveforms over 24 h at 1 min (class C at 0 ulp), `wrap_24`'s edges
  and the Rust test's grid, the Rust tests' extremes (the CAR +62.6% at 36 min, the temperature nadir 04:30 and peak
  18:00, the melatonin peak 03:00) and 13 scenarios (class T). The model checks every Rust test's assertion at f64.
- **Tests:** `tests/chronobiology.tcyr`, 62 assertions: chronobiology.rs's 16 tests and tests/integration.rs's
  CircadianState round trip (its photoperiod test needs BrainState: M6). chronobiology joins the PORTED lists:
  surface parity 11 of 11, ledger 108 of 325 with every due test ported.
- **Fuzz:** 296 of 50,000 inputs read as a CircadianState. **Benches:** a CircadianState tick at 1 min by day and by
  night, and the cortisol curve (no Rust twin): 353 ns at 08:00, 306 ns at 02:00 in the dark, the curve alone 173 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 292 s: 59,562 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (157 of 159); surface parity chronobiology 11 of 11, the ledger 108 of 325 with every due test ported.

**M3 part 3, 2026-12-02:**
- **`src/sleep.cyr`:** SleepStage (a unit enum: name, codecs, Debug) and SleepState (Default, `sleep_pressure`,
  `is_asleep`, `recovery_multiplier`, `consolidation_rate`, `tick_adenosine`, `fall_asleep`, `wake_up`,
  `tick_stage_transitions`), the private `next_transition`, `nrem3_duration` and `rem_duration`, the transition loop
  transcribed with its 64-transition cap (`_msk_sleep_state_transitions` returns the count the rows check), codecs
  (1.x saves without `post_nrem3`; the cycle count a u32) and Debug, the four events. The u32 cycle count wraps at
  2³² as Rust's release build does (ADR 002 row 17); a stage value that is no variant is defined (row 9).
  `src/sleep_data.cyr` is generated: both name lists, the Default, and the two per-stage maps' arms.
- **Refactor:** `_msk_dbg_unit_field` and `_msk_dbg_f64_run` moved from pharmacology.cyr to debug.cyr at their third
  user.
- **Rows:** sleep has 2,271, all ok: `tick_adenosine` class C at 0 ulp, every threshold at its value and one ulp
  either side, the 64-transition cap ±1 ulp, 31 scenarios (class T): the Rust tests' runs, full nights from 1 s to 8 h
  steps with transition counts and stage tallies, multi-day schedules. The model checks every Rust test's assertion
  at f64 (a 0.62 night: N2 55.4%, N3 18.3%, REM 25.0%, five cycles).
- **Tests:** `tests/sleep.tcyr`, 111 assertions: sleep.rs's 21 tests and tests/integration.rs's two SleepState tests,
  the cap, a stage value that is no variant, the u32 wrap, the readers, a refused allocation, the four events. sleep
  joins the PORTED lists: surface parity 22 of 22, ledger 131 of 325 with every due test ported.
- **Fuzz:** 569 of 50,000 inputs read as a SleepState (each with a variant stage, a u32 count and a 0 / 1 flag).
- **Benches** (no Rust twin), medians of seven runs at load ~3 (the `hpa_tick` control at 332–340 ns): `tick_adenosine`
  awake at 1 min 81 ns, a 1-minute night step 118 ns, one 7.5 h step through 18 transitions 571 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 284 s: 61,833 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (177 of 179); surface parity sleep 22 of 22, the ledger 131 of 325 with every due test ported. (An earlier run lost `tests/json.tcyr`'s output under wine at load ~4, the truncation §5 step 8 warns of; the target passed alone twice, then the whole run.)

**M3 part 4, 2026-12-02** (closes M3):
- **`src/inflammation.cyr`, `src/gut_brain.cyr`, `src/autonomic.cyr`:** InflammationState (Default, `infect`, `tick`
  with four `exp`s, `tryptophan_depletion`), GutBrainState (Default, `tick`, the two modifiers), AutonomicState
  (Default, `tick`, `balance` with the 2⁻²³ guard, ADR 002 row 6); codecs (every field required) and Debug for each,
  the four events. Each `src/<module>_data.cyr` is generated. `gen.py` models the three as one plain-state pattern.
- **Rows:** 2,322, all ok (inflammation 868, gut_brain 720, autonomic 734): each tick class C at 0 ulp, the guard
  ±1 ulp, 32 scenarios (class T) with the Rust tests' runs (the cytokine peak at 2.7 h, sickness at 8.15 h). The
  model checks every Rust test's assertion at f64. Observation (port-parity §4.15): 1.3.0's inflammation cascade is
  not `dt`-independent at long steps (+11% sickness at 6 h in 1 h steps); the port transcribes it.
- **Tests:** `tests/inflammation.tcyr` 44 assertions, `tests/gut_brain.tcyr` 25, `tests/autonomic.tcyr` 24: the 13
  Rust tests. The three join the PORTED lists: surface parity 9, 8 and 7 of theirs, ledger 144 of 325 with every due
  test ported.
- **Fuzz:** 1,339 of 50,000 inputs read as one of the three states.
- **Benches** (no Rust twins; medians of three at load ~3, the `hpa_tick` control at 337–342 ns): the inflammation
  tick at 1 min 248 ns, the gut-brain tick 127 ns, the autonomic tick 90 ns (both at 60 fps).
- **Gates:** `scripts/gates.sh` exits 0 in 325 s: 64,155 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (203 of 205); surface parity inflammation 9 of 9, gut_brain 8 of 8, autonomic 7 of 7, the ledger 144 of 325 with every due test ported.

**M4 part 1, 2026-12-02:**
- **Split:** M4 is four parts. `regions.rs` is two: part 1 the PFC, amygdala, hippocampus, basal ganglia and
  cerebellum (26 of its 30 tests); part 2 the reward circuit, locus coeruleus (`tick_toward`), raphe (the
  autoreceptor tick) and the ACC and insula (its 4 other tests). Part 3 is dmn and eeg; part 4 circuit.
- **`src/regions.cyr`:** the five states with every method (each `tick` through `_msk_region_relax`, in source
  order), codecs (every field required) and Debug, the twelve events. `src/regions_data.cyr` is generated: five name
  lists and five Defaults. `gen.py`'s plain-state helpers key by type now (one module, several states); the parity
  harness drives every plain state through one dispatcher.
- **Rows:** regions has 6,965, all ok: every tick class C at 0 ulp, every action and reading, the cerebellum's 0.2
  branch and `is_habitual`'s 0.6 at ±1 ulp, 31 scenarios (class T). The model checks the 26 tests' assertions at f64.
- **Tests:** `tests/regions.tcyr`, 85 assertions: the 26 Rust tests. regions joins the PORTED lists at part 2; a
  trial run of surface parity finds part 1's 54 of its 99 items. Ledger 170 of 325 with every due test ported.
- **Fuzz:** 469 of 50,000 inputs read as a region state.
- **Benches** (no Rust twins; medians of three at load ~3.5, the `hpa_tick` control at 341–347 ns): the PFC tick
  252 ns, the amygdala tick 239 ns, the cerebellum tick 210 ns, each at 60 fps.
- **Gates:** `scripts/gates.sh` exits 0 in 325 s: 71,120 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (261 of 263); surface parity 0 missing (regions scheduled until part 2), the ledger 170 of 325 with every due test ported.

**M4 part 2, 2026-12-02:**
- **`src/regions.cyr`:** RewardCircuitState, LocusCoeruleusState (`tick_toward`, `tick` toward the waking constant),
  RapheState (`tick_with_autoreceptor`, `tick` at availability 1.0), AccState (one step factor shared by conflict and
  effort, as in Rust) and InsulaState (`update_from_body`, `dt` unchecked as in Rust), with codecs, Debug and the
  nine events. regions.rs is complete; it joins the PORTED lists: surface parity 99 of 99.
- **Model and harness:** a plain state may have no one-argument tick (the raphe's takes the serotonin level), and its
  multi-argument functions get rows and a scenario op of their own. A name collision (the reward circuit's `rc_tick`
  over receptor's) was caught by `--write` and renamed (`rwd_*`); no `def` is duplicated now.
- **Rows:** regions has 16,233, all ok (9,268 new: C 6,980, B 2,012, A 251, T 25).
- **Tests:** `tests/regions.tcyr`, 130 assertions: all 30 of regions.rs's tests. Ledger 174 of 325 with every due test
  ported.
- **Fuzz:** 1,371 reads of 50,000 inputs by the ten region readers.
- **Benches** (no Rust twins; medians of three at load ~3.3, the `hpa_tick` control at 338–343 ns): the LC tick
  130 ns, the raphe's `tick_with_autoreceptor` 73 ns, each at 60 fps.
- **Gates:** `scripts/gates.sh` exits 0 in 308 s: 80,388 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (311 of 313); surface parity regions 99 of 99, the ledger 174 of 325 with every due test ported. Two earlier runs at a load of 4–7 lost suites' output under wine (receptor, error, hpa and the smoke suite, none changed here: the truncation §5 step 8 warns of); wine passed alone three times, then the whole run passed in a quiet window. The first run also caught a duplicate local in the new benches.

**M4 part 3, 2026-12-02:**
- **`src/dmn.cyr`:** DmnState with every method (`tick` fades only a nonzero depth, so −0.0 stays and NaN fades;
  `update_rumination` spirals only for negative valence with the DMN above 0.5), codecs, Debug, three events.
- **`src/eeg.cyr`:** EegBand (a unit enum: name, codecs, Debug) and EegState (`tick_toward` a target, `dominant_band`
  by std's `max_by`: ties and NaN comparisons take the later band, `total_power`), codecs, Debug, one event.
  `src/dmn_data.cyr` and `src/eeg_data.cyr` are generated.
- **Rows:** 2,606, all ok (dmn 2,000, eeg 606), each branch point on both sides. The model checks the 13 tests'
  assertions at f64.
- **Tests:** `tests/dmn.tcyr` 32 assertions, `tests/eeg.tcyr` 19: dmn.rs's 9, eeg.rs's 4 and the integration DmnState
  round trip. dmn and eeg join the PORTED lists: surface parity 11 of 11 and 17 of 17, ledger 188 of 325 with every
  due test ported.
- **Fuzz:** 3,733 reads of 50,000 inputs by the twelve region, DMN and EEG readers.
- **Benches** (no Rust twins; medians of three at load ~5.5, the `hpa_tick` control at 344–390 ns; each read the
  same in all three runs, and within 2 ns at load 7): a DMN step at 1 s 96 ns, an EEG `tick_toward` at 60 fps 89 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 304 s: 82,994 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (338 of 340); surface parity dmn 11 of 11 and eeg 17 of 17, the ledger 188 of 325 with every due test ported.

**M4 part 4, 2026-12-02** (closes M4):
- **`src/circuit.cyr`:** NeuralPopulation (owning its UTF-8 name; `new`, `tick`, the crate-private `tick_unchecked`,
  `activation`, `drop`, `clone`), Synapse, and Circuit (`new` / `default`, `add_population` by move, `add_synapse` with
  InvalidCircuit and its reason, `tick`, `tick_with_gain`, `apply_hebbian`, `push_synapse` for the public vector,
  `drop`, `clone`), codecs and Debug for all three, the five events. `propagate` is transcribed; past 32 populations
  a scratch buffer that grows only with the population count stands in for Rust's per-tick heap vector (ADR 002 row
  18). `src/circuit_data.cyr` is generated.
- **Performance (ledger L4):** the stdlib's `memcpy` / `memset` are byte loops; `_msk_copy` / `_msk_zero` (word
  loops, `src/owned.cyr`) replace them in the buffer helpers, the circuit and pharmacology: a five-population clone
  and drop 1,854 → 678 ns, `circuit_tick_4pop_5syn` 2.43 → 1.23 µs, `pharmacology_tick_3drugs` 4.37–4.41 →
  4.07–4.09 µs, every row unchanged. The upstream issue's mastishk addendum is drafted.
- **Rows:** circuit has 2,811, all ok (C 2,640 at 0 ulp, A 125, B 24, T 22). The model checks the 16 tests'
  assertions at f64. A harness bug of mine (typed-pointer offsets scaled by the struct size) failed rows on the first
  run; the library was right.
- **Tests:** `tests/circuit.tcyr`, 66 assertions: circuit.rs's 16 and the integration Circuit round trip. circuit
  joins the PORTED lists: surface parity 22 of 22, ledger 205 of 325 with every due test ported.
- **Fuzz:** 428 reads of 50,000 inputs by the three circuit readers (every accepted circuit dropped again).
- **Benches** (medians of three at load ~4.3, the `hpa_tick` control at 345–348 ns): `circuit_tick_4pop_5syn` 1,207 ns against Rust's 95.22 ns (12.7×), `circuit_tick_32pop_64syn_inplace` 3,120 ns against 166.16 ns (18.8×);
  `pharmacology_tick_3drugs` now 4,067 ns (15.0×).
- **Gates:** `scripts/gates.sh` exits 0 in 326 s: 85,805 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (372 of 374); surface parity circuit 22 of 22, the ledger 205 of 325 with every due test ported. An earlier run at load ~4 lost five unchanged suites' output under wine (the known truncation) and caught a bench helper that had displaced `main`'s doc comment; wine passed alone, and the final run passed whole.

**M5a, 2026-12-03:**
- **`src/spiking.cyr`, part 1:**
  - IzhikevichNeuron: the four presets, and `tick` with its 0.5 ms Euler sub-steps transcribed (the fast path, the
    saturating whole-step count, the remainder);
  - LifNeuron: `default_params`, and the exact `tick` with the τ floor and the refractory split;
  - SpikingNeuron as a tagged struct (ADR 002 row 10, as built);
  - SpikingSynapse, StdpRule's Default, and BcmRule (`update_threshold`, `weight_change`);
  - codecs and Debug for all six types.

  `src/spiking_data.cyr` (names, presets, Defaults) is generated.
- **Rows:** spiking has 5,069, all ok (C 3,176 at 0 ulp, B 1,736, A 119, T 38). The model checks the 13 tests'
  assertions at f64; the Cyrius suite asserts the same counts (16 spikes, 87 under refractoriness, 20,000,000
  steps). The harness's three largest static buffers moved to the heap, below the compiler's static-data limit.
- **Tests:** `tests/spiking.tcyr`, 48 assertions: the neurons' and rules' 13 Rust tests, the tagged neuron, round trips,
  refused allocations. The ledger reads 218 of 325. spiking joins the PORTED lists at M5b, which completes the module.
- **Fuzz:** 1,601 reads of 50,000 inputs by the six spiking readers.
- **Benches** (medians of three quiet runs, the `hpa_tick` control at 330–331 ns; no Rust twins): an Izhikevich tick
  at 0.5 ms 36 ns, at 16 ms 732 ns, a LIF tick at 0.5 ms 59 ns. The same runs re-measured six twins recorded under
  load, each lower (`neurotransmitter_tick_all` 774 ns, 11.5×; `circuit_tick_32pop_64syn_inplace` 2,983 ns, 18.0×).
  The benchmark record now holds the quiet figures.
- **Gates:** `scripts/gates.sh` exits 0 in 351 s: 90,874 rows ok and 16 accepted on four targets, one parity summary,
  warning-free; function coverage 99% (417 of 419). The run before it lost the PE probes P1 and P4 to wine at load
  ~6; both were identical to the reference alone.

**M5b part 1, 2026-12-03:**
- **`src/spike_heap.cyr`:** std's BinaryHeap push and pop transcribed on SpikeEvent's order (D9, UPSTREAM ledger
  L5), on an owned buffer.
- **SpikingNetwork in `src/spiking.cyr`:** everything but its serde and Debug.
  - `new` / `default`, `add_neuron`, `add_synapse`, the input clamps with Rust's refusal texts, `spikes_in_flight`,
    `last_spikes`, `clone`, `drop`;
  - `tick` transcribed: delivery at `now + 1e-9` in heap order, the neuron steps, queueing at `now + max(delay, 0)`,
    STDP on arrival time, the f64 clock (D13), the TRACE event;
  - Rust's public vectors and rule as pushes, accessors and `set_stdp` (ADR 002 row 19). A tick reserves first, so
    a refusal leaves the network unchanged.
  - STDP's exact shortcut took its pass from 6.14 to 2.96 µs; three clock-still scenarios guard the fallback.
- **Rows:** 55 more (spiking 5,124): the reasons, and 36 networks run as class T, full state and spike-index digest.
  The model checks the 17 network and integration tests' assertions at f64.
- **Tests:** `tests/spiking.tcyr`, 114 assertions (66 new): the network's 16 tests without serde and the integration
  test's network and rules, plus clone and drop, 8,000 steady ticks on a refusing allocator, refusals, events. The
  M5a figure of 96 assertions was the run total, which counts each one twice; the suite had 48. The ledger reads 237
  of 325.
- **Fuzz:** set_inputs and set_input, 3,504 accepted of 50,000 inputs.
- **Benches** (medians of three, the `hpa_tick` control at 332–342 ns): `spiking_network_100n_300syn_tick_0_5ms`
  5,402 ns against Rust's 350.39 ns (15.4×), `spiking_network_100n_active_tick_0_5ms` 8,993 ns against 850.04 ns
  (10.6×).
- **Gates:** `scripts/gates.sh` exits 0 in 356 s: 90,929 rows ok and 16 accepted on four targets, one parity summary,
  warning-free; function coverage 99% (436 of 438). The run before it lost the PE probe P8 to wine at load ~6; it was
  identical to the reference alone.

**M5b part 2, 2026-12-03 (M5 done):**
- **SpikingNetwork's serde and Debug in `src/spiking.cyr`**, which completes `spiking.rs`:
  - the writer: 1.3.0's keys in its order, `spiked` skipped, the heap's backing array, the one f64 clock under both
    `clock_ms` and `time_ms` (a 1.x reader resumes at the full clock);
  - the reader: serde's derive (required vectors and `time_ms`; `external`, `in_flight`, `clock_ms` defaulted;
    `stdp` none when absent or `null`; the 10-entry sequence form), the heap rebuilt by pushes, and the clock by
    1.3.0's own resync, `clock_ms` when its f32 equals `time_ms`'s, else `time_ms`. This refines D13's
    "`clock_ms` wins when present" (ADR 002 row 5; plan D13 amended);
  - Debug: every field, `spiked` included, SpikeEvents, the clock under both names.
- **Rows:** 86 more (spiking 5,210: C 3,176, B 1,736, A 156, T 142): nine networks' JSON and Debug, nine mid-run
  reloads (Rust's serde tests among them; the model asserts a reload changes nothing), 59 documents read and ticked.
  The plain "`clock_ms` wins" rule fails 5 of them.
- **Tests:** `tests/spiking.tcyr`, 142 assertions (28 new): the three serde tests, the clock through serde, refused
  allocations. spiking.rs 32 of 32; the ledger reads 240 of 325.
- **P5, the network half:** `scripts/probes/p5_soak.cyr`, in the gates on ELF. 10⁶ ticks of Rust's active network on
  a refusing allocator after a 10⁴-tick warm-up: every tick Ok, 0 allocations attempted, 0 bytes of heap growth,
  capacities unchanged; 1,100,678 spikes, 9.1 µs a tick.
- **Fuzz:** the network reader, 389 of 50,000 inputs read, checked and ticked.
- **Surface parity:** spiking 53 of 53 (SpikingNeuron MAPPED to the tagged struct, ADR 002 row 10); 0 missing.
- **Benches** (no Rust twins; medians of three, `hpa_tick` at 331–337 ns): the active network written as JSON
  1.967 ms, read back 1.487 ms. The tick twins are unchanged.
- **Gates:** `scripts/gates.sh` exits 0 in 368 s on its first run: 91,015 rows ok and 16 accepted on four targets, one
  parity summary, warning-free; function coverage 99% (441 of 443); P5 zero growth; surface parity 0 missing.

**M6 part 1, 2026-12-03 (coupling):**
- **`src/coupling.cyr`:** the three parameter structs (CouplingParams nesting the other two; `max_step_seconds` read
  as 1.0 when absent) with Defaults, codecs and Debug; the sleep stage's targets through an out-pointer (ADR 002 row
  20; a stage outside the enum gets five 0.0, row 9); the fifteen couplings in the source's operation order, each
  with its TRACE event. Data generated: `src/coupling_data.cyr`.
- **Rows:** 15,555 (C 12,899, B 2,532, A 106, T 18), all ok: each function over its inputs' edges, sampled
  deterministically from its product of edge values (at most 2,000 per function), the Rust tests' loops and longer
  runs, the arousal coupling through circuit op streams, and the structs' codecs. The model checks the 20 tests'
  assertions at f64.
- **Tests:** `tests/coupling.tcyr`, 51 assertions (54 since part 2, with the integration CouplingParams round trip):
  the 20 Rust tests, plus a stage outside the enum, refusals leaving
  every state unchanged, the sleep coupling moving five words only, round trips, refused writers, events. The ledger
  reads 260 of 325.
- **Fuzz:** the three parameter readers, 1,028 of 50,000 inputs read.
- **Surface parity:** coupling 30 of 30; 0 missing.
- **Benches** (medians of three, `hpa_tick` at 336–340 ns): `composite_arousal` 46 ns against Rust's 2.98 ns (15.4×),
  `composite_stress` 17 ns against 1.13 ns (15.0×), both call overhead on a few flops; the five region couplings at
  dt 1 s 655 ns (no twin).
- **Gates:** `scripts/gates.sh` exits 0 in 369 s on its first run: 106,570 rows ok and 16 accepted on four targets,
  one parity summary, warning-free; function coverage 99% (473 of 476); P5 zero growth; surface parity 0 missing.

**M6 part 2, 2026-12-03 (brain's leaf types):**
- **`src/brain.cyr`:** AppliedModulation (private fields in Rust, ordinary ones here: ADR 002 row 21;
  `serotonin_baseline_offset` defaults to 0.0), SexHormoneState, InteroceptiveState, AgeProfile, TdLearner and
  OpponentProcess, with Defaults, every method in the source's operation order (TdLearner's TRACE event included),
  codecs and Debug; and the private `scale_odds` and `lc_resting_tonic` (a stage outside the enum gets 0.0, row 9).
  Data generated: `src/brain_data.cyr`.
- **Rows:** 3,798 (C 1,921, B 1,590, A 272, T 15), all ok: each method over its inputs' edges, runs, the six types'
  codecs and 136 documents, `scale_odds` over 300 pairs, `lc_resting_tonic` over every stage and five outside values.
- **Tests:** `tests/brain.tcyr`, 61 assertions: `test_scale_odds` and the five integration leaf-type tests, plus the
  Defaults, each method's limits, round trips (a save without `serotonin_baseline_offset`), Debug, refused writers,
  the TD event.
- **Ledger fix:** `scripts/rust_test_ledger.py` now counts spiking and coupling as ported, which made
  `test_serde_coupling_params` due; it is ported in `tests/coupling.tcyr`. The ledger reads 267 of 325.
- **Fuzz:** the six readers, 975 of 50,000 inputs read.
- **Surface parity:** the six types carry their names; brain stays scheduled until BrainState (counted now: 41 of 51,
  the 10 missing all BrainState's). 0 missing.
- **Benches** (no Rust twins; medians of three, `hpa_tick` at 336–358 ns): `update_from_autonomic` at dt 1 s 114 ns,
  the opponent process's `tick` 122 ns (two `exp` calls each), `pfc_maturation` 61 ns (one).
- **Gates:** `scripts/gates.sh` exits 0 in 402 s on its first run: 110,368 rows ok and 16 accepted on four targets,
  one parity summary, warning-free; function coverage 99% (519 of 522); P5 zero growth; surface parity 0 missing.

**M6 part 3a, 2026-12-03 (BrainState's struct and small methods):**
- **`src/brain.cyr`:** MskBrainState, Rust's 28 fields as nested states by value (2,760 bytes, each offset checked at
  compile time); `msk_brain_state_<field>(p)` for a field's address (ADR 002 row 22); the derived Default, a deep
  Clone and drop (D8), Default and Clone refusing with their destination untouched; `wake_up`, `fall_asleep`,
  `administer_drug`, `arousal`, `stress`.
- **Rows:** 57 more (brain 3,855: C 1,921, B 1,646, A 273, T 15), all ok: the Default whole, and 56 states built by
  the small methods and word sets, each with its arousal and stress.
- **Tests:** `tests/brain.tcyr`, 84 assertions (23 new): the three BrainState tests that need no tick, the layout,
  Clone, drop, refusals, and the sleep methods' guards. The ledger reads 270 of 325.
- **Surface parity:** BrainState carries its name; brain counted now has 47 of 51 (missing `tick`, serde, Debug).
- **Benches** (no Rust twins; medians of three, `hpa_tick` at 337–342 ns): a BrainState's clone and drop 3.31 µs,
  with two drugs 3.96 µs.
- **Gates:** `scripts/gates.sh` exits 0 in 390 s: 110,425 rows ok and 16 accepted on four targets, one parity
  summary, warning-free; function coverage 99% (556 of 559, after the accessors' fix; the first run passed at
  95%); P5 zero growth; surface parity 0 missing.

**M6 part 3b, 2026-12-03 (BrainState's tick):**
- **`src/brain.cyr`:** `msk_brain_state_tick`, the step in the source's causal order (24 stages), the modulation
  ledger removed and reapplied, sub-stepping by `max_step_seconds` capped at 1,209,600; the EEG's stage targets
  generated, an outside stage's all 0.0 (ADR 002 row 9).
- **Rows:** 217 more (brain 4,072: C 1,921, B 1,646, A 273, T 232), all ok at 0 ulp: single ticks over 20 states × 9
  dts, the sub-step split at its boundaries, the Rust tests' runs of up to an hour, and dt-independence over 600 s.
- **Tests:** `tests/brain.tcyr`, 160 assertions (76 new): brain.rs's 16 tick tests and the integration file's 11
  BrainState tests, refusals leaving every word unchanged, the TRACE events. The ledger reads 297 of 325.
- **Fixed:** eleven suites (sleep onward) ran `main` twice; each now exits after one run.
- **Tooling:** the model's step went from 3.9 ms to 200 µs (a cached field list, the transmitters' `exp` memoized);
  `gen.py --write` takes 17 s instead of 60.
- **Surface parity:** brain counted now has 48 of 51 (missing its serde and Debug).
- **Benches** (medians of three, `hpa_tick` at 335–339 ns): `brain_state_tick` 9.94 µs against Rust's 534 ns
  (18.6×), `_with_drugs` 12.66 µs (16.1×), `_inplace` 6.42 µs (14.0×), `_with_drugs_inplace` 8.71 µs (13.4×),
  `_60s_substepped` 390 µs (14.4×).
- **Gates:** `scripts/gates.sh` exits 0 in 428 s on its first run: 110,642 rows ok and 16 accepted on four targets,
  one parity summary, warning-free; function coverage 99% (557 of 560); P5 zero growth; surface parity 0 missing.
  gen.py's two runs dropped 31 → 17 s each; the longer brain suite added 45 s under aarch64's emulation.

**M6 part 3c, 2026-12-03 (BrainState's serde and Debug):**
- **`src/brain.cyr`:** `msk_brain_state_to_json(_a)`, `from_json(_a)` (seven required fields, 21 defaulted, the
  sequence form of 7 to 28) and `debug`, composing each field's own codec through one field table; Circuit and
  CouplingParams gained depth-taking Debug writers.
- **Rows:** 72 more (brain 4,144: C 1,921, B 1,646, A 339, T 238), all ok: 7 states' JSON and Debug, 52 documents
  (20 refused), 6 runs reloaded mid-run.
- **Tests:** `tests/brain.tcyr`, 179 assertions (19 new): brain.rs's three serde tests and the integration round
  trip, the text round trip, Debug's nesting, refusals. The ledger reads 301 of 325.
- **Fuzz:** BrainState's reader, 377 of 50,000 inputs read and ticked.
- **Surface parity:** brain ported, 51 of 51; 0 missing.
- **Benches** (no Rust twins; medians of three, `hpa_tick` at 339–341 ns): the drugged brain written as JSON
  347 µs, read back 353 µs (8,160 bytes, 356 numbers).
- **Gates:** `scripts/gates.sh` exits 0 in 461 s on its first run: 110,714 rows ok and 16 accepted on four targets,
  one parity summary, warning-free; function coverage 99% (562 of 565); P5 zero growth; surface parity 0 missing.

**M6 part 3d, 2026-12-04 (the reference sessions, P5):**
- **Rows:** 6 sessions (brain 4,150: C 1,921, B 1,646, A 339, T 244), all ok at 0 ulp over ~167,000 steps, each a
  22-value digest at every snapshot and the whole brain at its end: a day and night at the defaults (86,400 sub-steps,
  hourly), stress and recovery over six days, an infection, the 21-day SSRI course, amphetamine and its washout, and
  dt-independence at 16 ms. gen.py takes 48 s.
- **P5, BrainState's half:** the bench brain with three drugs, 10⁶ ticks of 16 ms on a refusing allocator after a
  10⁴-tick warm-up: 0 allocations attempted, 0 bytes of heap growth, the drugs active throughout; gated.
- **Gates:** `scripts/gates.sh` exits 0 in 516 s: 110,720 rows ok and 16 accepted on four targets, one parity
  summary, warning-free; function coverage 99% (562 of 565); P5 zero growth in both halves; surface parity 0
  missing. A first run at a load rising to 8 lost `tests/debug.tcyr`'s output under wine (unchanged here; the known
  truncation); wine then passed alone twice, and the rerun in a quiet window passed whole. gen.py takes 48 s a run.

**M7 part 1, 2026-12-04 (bridge):**
- **`src/bridge.cyr`:** the 30 single-state bhava functions, `MskBrainMoodEffect` (28 f64s) with codecs and Debug,
  `msk_brain_mood_modifiers(state, out)` (ADR 002 row 23). Data generated: `src/bridge_data.cyr`.
- **Rows:** bridge 792 (B 715, A 74, T 3), all ok: each function over its state's edges, brain_mood_modifiers over 10
  brain states, bhava's call shape as three sessions, BrainMoodEffect's codecs and 48 documents.
- **Tests:** `tests/bridge.tcyr`, 29 assertions (bridge.rs's 15 and the integration test); `tests/brain.tcyr` 181 with
  `test_outputs_independent_of_tick_rate`. brain and bridge are marked ported; the ledger reads 318 of 325.
- **Fuzz:** BrainMoodEffect's reader; the seven brain and bridge readers read 1,084 of 50,000 inputs.
- **Surface parity:** bridge 35 of 35; 0 missing.
- **Benches** (median of three, `hpa_tick` at 335–341 ns): `brain_mood_modifiers` 221 ns against Rust's 18.13 ns
  (12.2×), call overhead on clamps and readings.
- **Gates:** `scripts/gates.sh` exits 0 in 542 s on its first run: 111,512 rows ok and 16 accepted on four targets,
  one parity summary, warning-free; function coverage 99% (598 of 601); P5 zero growth in both halves; surface
  parity 0 missing; the ledger 318 of 325 with brain and bridge ported.

**M7 part 2, 2026-12-04 (biochemistry):**
- **`src/biochemistry.cyr`** in `[lib.biochemistry]` (`dist/mastishk-biochemistry.cyr`, its consumer including
  rasayan 2.0.1's bundle first): PrecursorState and BiochemFlux with codecs and Debug, `msk_compute_biochem_flux`
  through an out-pointer, its flux in f64 (ADR 002 row 24), `apply_biochem_flux`, the kinetic wrappers. Data
  generated: `src/biochemistry_data.cyr`.
- **Rows:** biochemistry 1,258 (B 1,164, A 94), all ok, in a second harness, `tests/parity_biochemistry.tcyr`: with
  rasayan in the main one, its static data passed the compiler's 128 KiB advisory. The gates compare each target's
  set of summaries. gen.py models rasayan's eight bridges from `lib/rasayan.cyr`'s text.
- **Tests:** `tests/biochemistry.tcyr`, 20 assertions. **The ledger reads 325 of 325.**
- **Fuzz:** `tests/biochemistry.fcyr`, the two readers (5,571 and 6,250 reads of 50,000). **Benches:**
  `tests/biochemistry.bcyr`, four (no Rust twins).
- **Surface parity:** biochemistry 13 of 13; no module scheduled; 0 missing.
- **Benches** (no Rust twins; median of three, `hpa_tick` at 335–336 ns): `compute_biochem_flux` 149 ns,
  `apply_biochem_flux` 86 ns, `cortisol_kinetic` 48 ns, `melatonin_kinetic` 33 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 536 s on its first run: 111,512 rows ok and 16 accepted, and biochemistry's
  1,258 ok, on four targets, one set of two summaries across them, warning-free; function coverage 99% (613 of 616);
  P5 zero growth in both halves; surface parity 0 missing; the ledger 325 of 325.

**M8 part 1, 2026-12-04 (the example):**
- **`docs/examples/basic.cyr`**, the port of `examples/basic.rs`, on `dist/mastishk.cyr` as a consumer includes it;
  `docs/examples/basic.expected` generated by gen.py from the Rust text on the f64 model, every printed value clear
  of a rounding midpoint, so the stdlib's `fmt_float_buf` prints the exact rounding. The gates build and run it on
  ELF, PE and aarch64: identical on all three.
- **The nested fields' addresses** (ADR 002 row 25): 17 accessors (the profile's twelve transmitters, HpaState's
  kinetics, CouplingParams' two parameter structs, ActiveDrug's profile, PharmacologyState's receptors); ReceptorMap's
  receptors through `get_mut`. Porting the example found the gap. Surface parity checks the rule: 36 more items, 0
  missing. Tests: 10 assertions in four suites.
- **Issue draft:** `fmt_float_buf` prints the other digit next to a midpoint (0.15 at 1 decimal → `0.2`); an addendum
  to cyrius's open issue (`docs/development/issues/`).
- **Benches:** none new. No tick changed; the accessors are address arithmetic that no tick calls.
- **Gates:** `scripts/gates.sh` exits 0 in 555 s (its second run; the first caught four suites' `main` doc comments
  displaced by the new tests, which `cyrius audit` reports): the parity corpus unchanged on four targets, the
  example identical on three, warning-free; function coverage 99% (630 of 633); P5 zero growth in both halves;
  surface parity 0 missing; the ledger 325 of 325.

**M8 part 2, 2026-12-04 (the migration guide and the user docs):**
- **`docs/guides/migration-2.0.md`**: 1.3.0's API mapped onto 2.0's. Every ADR 002 row (1–25) has its section, with
  D1, D4 and D5, and Cyrius code beside the Rust it replaces.
- **Ported from `rust-old/docs/`:** `docs/guides/usage.md` (1.3.0's usage guide, every Rust block in Cyrius, plus
  logging and memory ownership) and `docs/architecture/overview.md` (2.0's module map, the tick order against
  `src/brain.cyr`, how the port is checked).
- **Rewritten for 2.0:** `README.md` (quick start, profiles, the verification record: surface parity 593 of 593
  public items), `docs/guides/getting-started.md`, `CONTRIBUTING.md` and `SECURITY.md`. SECURITY's attack surface now
  covers the JSON readers, memory and threads, and its supported versions read 2.0.x.
- **`LICENSE`**: the GPL-3.0 text. The repository had none, not even at 1.3.0, though both manifests declare
  GPL-3.0-only.
- **`scripts/doc_examples.py`** (pravash's checker, with mastishk's two bundles): 22 code blocks in 6 docs, each
  formatted, lint-clean, built warning-free against `dist/` and run to exit 0, one of them on `[lib.biochemistry]`.
  A negative control (an undefined name, an f64 warning, a nonzero exit, misformatting) fails all four. Gates step 3c.
  Writing the docs found two wrong claims before they shipped: that each bridge field had a brain-level function
  (the 30 functions take one subsystem's state), and that five types own buffers (seven do).
- **Benches:** none new. No library code changed.
- **Gates:** `scripts/gates.sh` exits 0 in 930 s (a load that rose to 14 partway through, from another
  process; part 1 took 555 s): the parity corpus unchanged on ELF, `--bounds`, PE and aarch64 (111,512 ok and 16
  accepted; 1,258 ok), the example identical on three targets, step 3c's 22 docs blocks built and run (57.7 s),
  warning-free; function coverage 99% (630 of 633); fuzz ok; P5 zero growth in both halves; surface parity 0
  missing; the ledger 325 of 325; `cyrius audit` clean.

**M8 part 3, 2026-12-04 (the release):**
- **The release benchmark record** (`docs/benchmarks-rust-v-cyrius.md`): all 17 twins in one build and one window,
  five `cyrius bench` runs at a load of 2.25–2.91. Medians from 10.0× (`pharmacology_tick_idle`, 209 ns) to 18.6×
  (`brain_state_tick`, 9.92 µs) Rust's time; six inside the plan's revised 3–12×. Every twin is within 2.3% of the
  figure recorded at its milestone. Five runs, not three: three twins each had one disturbed run, and after three the
  idle twin's median was 275 ns (its other four runs are 206–209 ns).
- **`VERSION` 2.0.0**, read by `cyrius.cyml` and carried in both bundles' version line. The CHANGELOG's 2.0.0 section
  summarizes the port and lists its breaking changes, with the migration guide.
- **CI** (`ci.yml`) now runs every gate one x86_64 runner can: on top of the corpus, the build and the tests, the
  benches, fuzz, coverage at 80 %, vet, audit, surface parity, the Rust-test ledger, the example against
  `basic.expected` and the docs' code. PE, aarch64 and the sibling cross-checks stay in `scripts/gates.sh`.
  `release.yml` resolves with `--locked --features biochemistry`, as CI does.
- **Found for after the release:** gen.py and two probe scripts read the Rust text from `rust-old/`. Deleting it first
  would fail CI. The tag `1.3.0` holds the same `src/` and `examples/`, byte for byte (see "Next").
- **Issue draft:** an addendum to cyrius's open `#inline` issue, from four twins that are almost all calls.
- **Gates:** `scripts/gates.sh` exits 0 in 616 s (load 2.16 at the start): the parity corpus unchanged on ELF,
  `--bounds`, PE and aarch64 (111,512 ok and 16 accepted; 1,258 ok), warning-free; the example identical on three
  targets; 22 docs blocks built and run; function coverage 99% (630 of 633); fuzz ok; P5 zero growth in both halves;
  surface parity 0 missing; the ledger 325 of 325; `cyrius audit` clean.

## 2.0.1 progress

The P(-1) audit's ledger is [`audit-2.0.1.md`](audit-2.0.1.md), and its repair plan has six parts.

| Part | Status |
|---|---|
| 1: the audit, the roadmap by release line | done 2026-12-04 |
| 2: memory and contracts (S1–S6) | done 2026-12-05 |
| 3: the text layer and logging (J1–J8, L1, L2, T8) | done 2026-12-05 |
| 4: the modules (M1–M6) | done 2026-12-05 |
| 5: tooling (T1–T6, T9, T10) | done 2026-12-05 |
| 6: the tooling stops reading Rust (T7) | done 2026-12-05 |
| 7: post-review benchmarks; `VERSION` 2.0.1; the release | done 2026-12-05 (the tag is yours) |

**Part 1, 2026-12-04 (the audit):**
- **Sweep and baseline:** the 2.0.0 commit, unchanged since. Its M8 part 3 gates are the sweep, and its release
  benchmark record is the baseline. CI and the release workflow passed on GitHub.
- **Review:** four independent reads of `src/` with probe programs (kept in `build/audit/`), and the tooling, CI and
  docs by hand. Extra fuzzing: 1,000,000 inputs per harness under `--poison=ab --bounds`, which passed.
- **Findings:** 31, and no wrong value on any path the corpus covers. Two memory bugs (S1, the aliased push; S2,
  emptied values) and one contract bug (S4, half a brain step on a refusal). Two gates that check less than they
  claim (T1, lint; T2, build and vet).
- **Decisions D1–D6** are recorded with their recommendations. Part 2 needs D1.
- **The roadmap** is reorganized by release line; plan §12 points at it.

**Part 2, 2026-12-05 (memory and contracts):**
- **Repairs:** S1–S6, on D1 as built (the audit records two details). A same-buffer push reads its argument at the
  argument's new address. An emptied value clones to an empty value on the freelist, and grows on the freelist.
  Administering an emptied profile is refused. The in-place constructors copy their argument first. The brain tick
  reserves the circuit's scratch before step 0. The presets build into a temporary.
- **Proof:** 40 new assertions in four suites, all of which die with SIGSEGV on 2.0.0's source. Every suite and the
  corpus pass in poison mode. No golden row changed. The gates pass, and every twin is within −5.9% to +0.5% of
  its release figure (three runs; no speed claim).
- **Found on the way:** T9, the gates' `cyrius audit` step can hide its cause (part 5).

**Part 3, 2026-12-05 (the text layer and logging):**
- **Repairs:** an arena too small for a document is OutOfMemory, and a read writes none of bayan's globals (J1, J3).
  `MASTISHK_LOG` is read once per process (J2). Null logging texts are refused (J6). A refused push logs nothing (L1,
  three sites). Refusal reasons are built only at DEBUG (L2). The three unread readers are tested (T8).
- **D6:** the stdlib exposes no Linux initial-stack `envp`, so SECURITY.md documents the environment cache.
- **Recorded:** ADR 002 row 8 (J4); the usage guide's arena example (J5); ADR 004's seventh mapped row and the
  addendum to cyrius's open exponent issue (J7, kept documented with no stand-in: the maintainer's decision); integers
  below −2⁶³ (J8).
- **Proof:** 45 new assertions in seven suites. The public-API ones fail on part 2's source, and the null texts fault
  there. Poison mode passes. No golden row changed.

**Part 4, 2026-12-05 (the behaviour modules):**
- **Repairs (D2):** the melatonin light factor's limit where l² overflows (M1: four golden rows, NaN → 0.1, ADR 002
  row 26); an inactive drug-effect ledger holding an effect is refused (M2: one golden row, ADR 002 row 27).
- **Recorded:** NaN inputs as in Rust (M3, with a 2.1.x roadmap item); the skipped out-of-enum binding (M4, ADR 002
  row 9); `#pure` on thirteen functions (M5); eight corrected doc statements (M6).
- **Proof:** 16 new assertions in two suites, the light group failing on part 3's source; poison mode passes.

**Part 5, 2026-12-05 (tooling):**
- **Repairs:** `scripts/hygiene.sh` (fmt, lint and doc on 95 files; both bundles linted and vetted), run by the gates
  and CI (T1, T2, T3, T9). CI counts warnings. `vendor_fmtf.py --check` is gated (T4). Missing tools fail, and the
  fuzz uses `--poison=ab` (T5). `scripts/upstream_ledger.py` checks the §10 ledger (T6). The audit step shows its own
  lines (T9). A probe's generated include is written first (T10, found here).
- **D4:** the release attaches the two bundles in place of the scaffold binary; `src/main.cyr` says what it is.
- **Proof:** each new check failed on a planted defect in a copy of the tree, and the gates pass with all of them.

**Part 6, 2026-12-05 (the tooling stops reading Rust):**
- **Repairs (T7, D3 as revised by the maintainer):** 1.3.0's values are frozen in `scripts/oracle/spec_values.py`,
  and `gen.py` reads them instead of the Rust text, its output identical but for the source line. `rustsrc.py` keeps
  only the text-form models, as `textform.py`. `surface_parity.py`, `rust_test_ledger.py` and probes p2 and p6
  retire.
- **Proof:** the full gates pass in a copy of the tree with no `rust-old/` and no `.git`.

**Part 7, 2026-12-05 (the release):**
- **Benchmarks:** five quiet runs (load 1.27–2.11), every twin 0.9–5.9% under 2.0.0, the shift the window's (no
  speed claim): 9.8× to 18.1× Rust's, recorded in `docs/benchmarks-rust-v-cyrius.md`.
- **Release:** `VERSION` 2.0.1, the CHANGELOG's `[2.0.1]` section, the consumers' `tag = "2.0.1"`, the bundles
  restamped, and the final gates.

## 2.0.2 progress

A patch for bhava's re-pin (2026-12-08). Siblings repair at the source, and bhava re-pins them all (bhava's
`docs/development/dependency-watch.md`, "Sibling repairs"). One part, with no API change and no golden row changed.

- **Re-vendored kimiya 2.0.2** (tag `2.0.2`, `a4e70e2`): its six tables as `const` string literals, each line byte for
  byte as kimiya writes it (46,792 B); a signaling NaN argument quieted. `scripts/vendor_crmath.py` gathers the data
  file's `const` items and checks each table's line against kimiya's.
- **The Debug escape table as a `const` literal** (14,560 B), in kimiya's form, byte-identical to sharira 2.1.2's
  `_SHAR_STR_DEBUG_ESC` (compared against sharira's working tree). Its words are pravash 2.0.1's, as before.
- **The static-data budget:** `scripts/static_data.sh`, in the gates and CI.
- **Docs:** bhava as the first Cyrius consumer; ADR 005's class F text; the `exp` cache's constraint (roadmap,
  audit D5); the roadmap's status line.
- **Ledger L2:** ganita archived the request as resolved in ganita 1.3.0 (an opt-in correctly rounded tier) on
  2026-12-07, so the ledger check failed; L2 points at the archived request and stays open until the toolchain pin's
  stdlib carries the tier (6.7.18's is ganita 1.2.15).
- **Proof:** a probe built against 2.0.1's bundle and 2.0.2's hashes the same on x86_64 ELF, aarch64 and PE, apart
  from the 216 NaN results of calls whose argument was a signaling NaN (now quiet). The gates pass on x86_64 ELF, PE and aarch64:
  - every step at exit 0;
  - the corpus is 111,512 ok plus 16 accepted, and biochemistry 1,258 ok;
  - each target's test log is line for line 2.0.1's.
- **Benchmarks:** no change. An A/B of the 2.0.1 and 2.0.2 code gave a median of −0.8% over 67 benches, with the
  twins from −2.9% to +1.1% (`docs/benchmarks-rust-v-cyrius.md`, "At 2.0.2"). Table reads compile to the same
  instructions. The literal tables are not 8-byte aligned, and padding them measured within noise.

## 2.1.0 progress

The move from cyrius 6.7.18 to 6.7.24, and from rasayan 2.0.1 to 2.1.0 (2026-12-24). Details are in the CHANGELOG, and
the checks in [`port-parity.md`](port-parity.md) §5.

- **The stdlib in place of mastishk's copies:** ganita's correctly rounded `exp`, `ln`, `pow` and `cos`,
  `lib/float_text.cyr`'s f64 text, `lib/math.cyr`'s `f64_rem_euclid`, and `memcpy` / `memset`. `src/crmath.cyr`,
  `src/crmath_data.cyr`, `src/fmtf.cyr` and the two scripts that vendored them are gone. The minimum, the maximum and
  the clamp stay mastishk's, inlined, and so is the receptor quiescence check, which two loops had written out.
- **JSON** on bayan 1.11.7: 14 of the 16 reader rows accepted under ADR 004 are plain matches now.
- **Upstream:** the plan's ledger (§10) has no open row, and every issue in [`issues/`](issues/) is closed.
- **Tests:** `tests/rounding.tcyr` is new, and the suites hold 1,906 assertions (1,720 at 2.0.2). The corpus gained
  62 reader rows. No golden value changed. The gates and CI run `tests/logging.tcyr` with `MASTISHK_LOG` set as well.

## Static data

mastishk's own static data (`scripts/static_data.sh`): the static data a program gains by including
`dist/mastishk.cyr`, over the empty program with the same stdlib leaves (ELF's `.data` and `.bss`; PE's `.rdata` less
the string pool `CYRIUS_STATS=1` reports). cycc prints `warning: large static data` past 131,072 B in a whole program.
A default build keeps every global, so this is what each consumer pays whatever it calls; `CYRIUS_DCE=1` drops the
globals that no reachable code uses.

| Target | 2.0.1 | 2.0.2 | 2.1.0 | Budget |
|---|---|---|---|---|
| x86_64 ELF | 67,528 B | 6,152 B | 5,832 B | 6,400 B |
| aarch64 | 67,264 B | 5,912 B | 5,600 B | 6,144 B |
| x86_64 PE | 67,528 B | 6,152 B | 5,818 B | 6,400 B |

The stdlib leaves alone hold 71,728 B on ELF (18,080 B at 2.0.2): 53,152 B of it is ganita's tables, which a program
that uses ganita already has. The Debug escape set is a `const` string literal (14,560 B), stored once per program
however many identical copies link, and is not counted. kimiya's tables, 46,792 B of such literals, left with
`src/crmath_data.cyr`. A raise of the
budget needs a CHANGELOG line saying why, and what it costs a consumer.

## Toolchain

- **Cyrius pin**: `6.7.24` (in `cyrius.cyml [package].cyrius`). A consumer needs 6.7.23 or later: the bundles use `lib/float_text.cyr`.
- **Reference tooling**: Python 3 (stdlib) plus MPFR 4.2.2 (`libmpfr.so.6`) through ctypes. No Rust.

## Source

- **Rust spec:** mastishk 1.3.0 (10,850 lines, 4,628 of them library code), at `rust-old/` until you delete it.
  Nothing reads it: its values are in `scripts/oracle/spec_values.py` (2.0.1).
- **Cyrius port:** every module of 1.3.0, on the foundation files.
  - `src/constants.cyr` is generated;
  - `src/str_debug_data.cyr` is vendored from pravash 2.0.1 (its table as a `const` string literal since 2.0.2);
  - `src/mathx.cyr` holds the helpers;
  - the ported spec modules are `src/error.cyr`, `src/logging.cyr`, `src/neurotransmitter.cyr`,
    `src/receptor.cyr`, `src/pharmacology.cyr`, `src/hpa.cyr`, `src/chronobiology.cyr`, `src/sleep.cyr`,
    `src/inflammation.cyr`, `src/gut_brain.cyr`, `src/autonomic.cyr`, `src/regions.cyr`, `src/dmn.cyr`,
    `src/eeg.cyr`, `src/circuit.cyr`, `src/spiking.cyr`, `src/coupling.cyr`, `src/brain.cyr` and `src/bridge.cyr`
    in `[lib]`, and `src/biochemistry.cyr` in `[lib.biochemistry]` (their data generated),
    with `src/spike_heap.cyr` (std's BinaryHeap);
    `src/owned.cyr` holds the owned types' memory; `src/json.cyr` and `src/debug.cyr` hold the codecs' and Debug writers'
    helpers.
  - the example is `docs/examples/basic.cyr`, its output `docs/examples/basic.expected` (generated).
  - the user docs: `README.md`, `docs/guides/` (getting started, usage, migration from 1.3.0) and
    `docs/architecture/overview.md`; `scripts/doc_examples.py` builds and runs every code block in them.

## Tests

- **Parity corpus:** 112,848 golden rows (constants 53, math 5,823, error 660, logging 196, json 20,436, debug
  9,544, neurotransmitter 2,098, receptor 7,637, pharmacology 4,995, hpa 1,881, chronobiology 6,281, sleep 2,274,
  inflammation 868, gut_brain 720, autonomic 734, regions 16,233, dmn 2,000, eeg 606, circuit 2,820, spiking
  5,226, coupling 15,558, brain 4,155, bridge 792, biochemistry 1,258): 112,846 ok and 2 accepted (ADR 004) on
  three targets, biochemistry's in `tests/parity_biochemistry.tcyr`.
- **Suites:** `tests/error.tcyr` 80 assertions, `tests/logging.tcyr` 133, `tests/json.tcyr` 167, `tests/debug.tcyr`
  32, `tests/neurotransmitter.tcyr` 36, `tests/receptor.tcyr` 110, `tests/pharmacology.tcyr` 177, `tests/hpa.tcyr`
  96, `tests/chronobiology.tcyr` 67, `tests/sleep.tcyr` 111, `tests/inflammation.tcyr` 44, `tests/gut_brain.tcyr`
  25, `tests/autonomic.tcyr` 24, `tests/regions.tcyr` 130, `tests/dmn.tcyr` 32, `tests/eeg.tcyr` 19,
  `tests/circuit.tcyr` 80, `tests/spiking.tcyr` 154, `tests/coupling.tcyr` 59, `tests/brain.tcyr` 187,
  `tests/bridge.tcyr` 29, `tests/biochemistry.tcyr` 20, `tests/rounding.tcyr` 92; the smoke suite 2.
- **Rust test ledger:** 325 of 325 (289 unit, 36 integration). None is due unported.
- **Fuzz:** 50,000 inputs (`MASTISHK_LOG`, the text writers, the JSON readers, the profile's, receptor's, the
  bindings', the drugs', PharmacologyState's, the HPA types', CircadianState's, the sleep types' and the three M3
  part 4 states', the region states', DmnState's, the EEG types', the circuit types' and the spiking types'
  codecs, SpikingNetwork's reader, each accepted network then ticked, its set_inputs and set_input, the three
  coupling parameter structs' readers, brain's six leaf-type readers and BrainState's, each brain read then
  ticked; and, in `tests/biochemistry.fcyr`, PrecursorState's and BiochemFlux's). **Benches:** 67 in `tests/mastishk.bcyr` and 4 in
  `tests/biochemistry.bcyr`, seventeen Rust twins. **Probes:** P5's two soaks (the network, BrainState) are gated.

## Dependencies

- **stdlib** (`[deps]`): string, fmt, alloc, vec, str, syscalls, io, args, math, ganita, result, sakshi, log, bayan,
  float_text, freelist. The bundles' sidecars (`dist/*.deps`) list the thirteen they need, which a consumer's
  `cyrius deps` vendors.
- **test stdlib**: assert, bench, overflow.
- **optional**: rasayan 2.1.0 (`biochemistry`), commit-pinned at `231a1e0`; resolve with
  `cyrius deps --features biochemistry`.

## Consumers

- **bhava's Cyrius port** (3.1.3): pins mastishk 2.0.2 (`cyrius.lock`, commit `a64482f`) and cyrius 6.7.18, under its
  optional `neuroscience` feature, `modules = ["dist/mastishk.cyr"]`. To re-pin 2.1.0 it needs cyrius 6.7.23 or later.
  Its bridge reads MskBrainMoodEffect's 28 fields; its tests, benches and doc examples call `msk_brain_state_default`
  and `msk_brain_mood_modifiers`.
- **bhava 2.x on crates.io** (Rust) uses crates.io mastishk 1.3.0 (`mastishk = "1"`) through `neuroscience`, and
  secureyeoman resolves it through bhava 2.0.0. So 1.3.x may carry a deprecation notice but is never yanked.
- **kiran 1.1.0** (Rust) has the Rust crate as an optional dependency (`mastishk = "1.3"`, its `behavior` feature).
- bodh, joshua and agnosai consume neither yet.

## Next

The release workflow checks `VERSION` and `cyrius.cyml` against the tag, runs CI, and attaches the tarball and both
bundles. After 2.1.0, the roadmap's next lines:
- **retiring the port's scaffolding:** you delete `rust-old/` (nothing reads it), and the crates.io deprecation notice
  for 1.3.x (never a yank);
- **2.1.x performance:** the `exp` cache (audit D5) and call overhead;
- **2.2.x:** the modelling items, one minor later than 2.0.2's roadmap had them.

**For the maintainer:**
- **Decisions:** all of 2.0.1's are taken (D1–D4, D6; D3 as revised: nothing reads Rust). D5, the `exp` cache, stays on
  the performance line (2.1.x), as a per-step memo, never a static global table (2.0.2).
- **The class F model** (`gen.py --f32`, roadmap 2.1.x): ADR 005 planned it and it was never built. Build it, or
  leave class F to bhava's own model (its ADR 009 row 24): yours to decide.
- **`rust-old/` can go.** Nothing reads it since 2.0.1 part 6: the gates pass without it. Deleting it is yours, any
  time.
- **`mastishk-biochemistry-2.0.1.cyr`** in the repository root is 2.0.1's release bundle, committed with 2.0.1. Nothing
  reads it; deleting it is yours.
- **crates.io:** the deprecation notice for 1.3.x. A notice only: bhava 2.x on crates.io needs 1.x installable.

Also open:
- The `exp` cache (audit D5). A 16 ms BrainState step makes 79 correctly rounded `exp` calls with 31 distinct arguments
  (60 of the calls share 12), and at a fixed dt nearly every argument repeats from step to step; the calls are about
  3.6 µs of the in-place tick's 6.4 µs (13.9× Rust's at the release). Four other `exp`-bound twins are past 12× too, at
  the release: `circuit_tick_4pop_5syn` 12.2×, `pharmacology_tick_3drugs` 14.7×,
  `spiking_network_100n_300syn_tick_0_5ms` 15.4× and `circuit_tick_32pop_64syn_inplace` 18.3×. The circuit's tick makes
  32 `exp` calls, of which 31 share one argument; the spiking network's 40 LIF neurons share one argument a tick
  (~1.7 µs of their 40 calls). Its constraint (2.0.2): not a static global table, which every consumer would pay for
  in static data (a 64 KB memo would put bhava's core plus `neuroscience` back over cycc's advisory) and which would be
  mutable state shared across callers. A per-step memo, on the stack or in caller-owned scratch, or in MskBrainState's
  owned memory.

**P5**: both halves run in the gates (the network since M5b part 2, BrainState since M6 part 3d).
