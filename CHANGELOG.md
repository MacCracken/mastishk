# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.1.0] - 2026-12-24

The toolchain moves from cyrius 6.7.18 to 6.7.24 and the optional rasayan from 2.0.1 to 2.1.0. mastishk stops carrying
what the stdlib lacked: the correctly rounded `exp`, `ln`, `pow` and `cos`, the f64 printer for serde_json's and Rust's
text, the exact remainder and the word-at-a-time copies are the stdlib's now. No public name, signature or error code
changes, and every golden row keeps its bits. It is a minor release because some documents that were refused are now
read, and a few that were read are now refused (below).

A project that builds mastishk 2.1.0 needs cyrius 6.7.23 or later, for the stdlib's `float_text`; `cyrius deps` vendors
the stdlib leaves the bundle needs. With `[lib.biochemistry]`, declare rasayan 2.1.0.

### Changed

- **json** (ADR 004): the `msk_<type>_from_json` readers read closer to serde_json, on bayan 1.11.7. Read now, and
  refused by 2.0.2:
  - an integer past the i64 range in an f64 field, which takes the nearest double, or in a member the type does not have;
  - an integer from 2⁶³ to 2⁶⁴ − 1 in a `usize` field: a synapse's two ends, the last spikes, a spike in flight;
  - a repeated key in a member the type does not have, or that member itself given twice. A field given twice is still
    refused, as serde refuses it;
  - nesting to 512 levels (128 before). Each level costs up to about 1 KiB of the calling thread's stack.
- **json**, the other way. Refused now, and read by 2.0.2:
  - the integer `-0` in an integer field, which was 0. serde_json refuses it too. In an f64 field it is −0.0, as in
    serde_json; it was +0.0;
  - **a string or a nested key that is not UTF-8 inside a member the type does not have.** serde_json reads past it, and
    so did 2.0.2; bayan refuses the document;
  - a number of about 100 KB or more that is past the largest double and has an exponent of seven or more digits. 2.0.2
    read some of these as another number (next).
- **json**: an f64 whose exponent has seven or more digits after its leading zeros is read as the number it is. 2.0.2
  kept the first six of them, which could change the answer only when the number's text was about 100 KB or longer
  (cyrius 6.7.20 fixed the parse):
  - past the largest double it is refused, as serde_json refuses it. 2.0.2 read `0.`, 100,000 zeros and `1e1000000` as
    0.1;
  - below the smallest it is 0.0. 2.0.2 read `1`, 100,000 zeros and `e-1000000` as 1.0;
  - between them, which takes a text of about 1 MB, it is its value. 2.0.2 read `0.`, 1,000,000 zeros and `1e1000001` as
    0.0, and refused `1`, 1,000,000 zeros and `e-1000000`; both are 1.0.
- The correctly rounded functions are ganita's (`ganita_f64_exp_cr`, `_ln_cr`, `_pow_cr`, `_cos_cr`; ADR 003), the f64
  text is `lib/float_text.cyr`'s, the exact remainder is `f64_rem_euclid`, and the copies are `memcpy` / `memset`. The
  minimum, the maximum and the clamp stay mastishk's, now inlined: a tick clamps nearly every value it writes. The
  receptors' at-rest check, which two loops had written out, is one inlined function.
- **rasayan 2.1.0** in `[lib.biochemistry]`: the eight bridges give the same values.
- **Static data.** mastishk's own share falls from 6,152 B to 5,832 B on x86_64 ELF. The stdlib leaves it needs hold
  71,728 B, where they held 18,080 B: ganita keeps its tables, 53,152 B, as initialised globals, and 2.0.2 kept
  kimiya's as string literals. A build with `CYRIUS_DCE=1` drops the globals that no reachable code uses.
  `scripts/static_data.sh` counts both of the sections cyrius has split a program's globals into since 6.7.21.

### Added

- `tests/rounding.tcyr`: `exp`, `ln`, `pow` and `cos` at 60 arguments that are hard to round or sit at a branch's edge,
  against MPFR (`scripts/oracle/rounding_cases.py` writes the table and checks it, in the gates and CI).
  `scripts/oracle/cr_verify.py` sweeps ganita's functions now: 5,161,242 arguments on each of x86_64 ELF, aarch64 and
  PE, no mismatch.
- 62 golden rows for the JSON rules above (112,848 in all), and tests for each of them, for a spike index past 2⁶³ and
  for a second `msk_log_init`. The suites hold 1,906 assertions (1,720 in 2.0.2).
- Tests of the memory a document's tree takes: six documents that are dear for their size, and one that is refused, stay
  within the most `SECURITY.md` gives.
- The gates and CI run the logging suite with `MASTISHK_LOG` set as well. They never had, and without the variable the
  suite passes even when `msk_log_init` does not read it.

### Performance

None of the 67 benchmarks is slower, and the median one takes 0.70 of the time. Twelve alternating runs of each
release, medians, on a machine that other builds kept busy (load 12–16, 16 threads), so the times are about one and a
half times what a quiet machine gives and only the ratios count.

| Benchmark | 2.0.2 on 6.7.18 | 2.1.0 on 6.7.24 | |
|---|---:|---:|---:|
| `brain_state_tick_inplace` | 9,320 ns | 7,590 ns | 0.81× |
| `neurotransmitter_tick_all` | 1,186 ns | 788 ns | 0.66× |
| `hpa_tick` | 488 ns | 342 ns | 0.70× |
| `pharmacology_tick_3drugs` | 6,326 ns | 3,764 ns | 0.59× |
| `brain_mood_modifiers` | 296 ns | 240 ns | 0.81× |
| a brain document read | 507 µs | 288 µs | 0.57× |
| a brain document written | 517 µs | 199 µs | 0.39× |
| an f64's serde_json text | 6,770 ns | 1,540 ns | 0.23× |

Most of it is the toolchain: 2.0.2's own sources built with 6.7.24 are within 3 % of 2.1.0 at the median. This release's
own part is the text of an f64, which takes 0.4 of the time on the stdlib's printer, and what writes one. All 17 Rust
twins and the second comparison are in `docs/benchmarks-rust-v-cyrius.md`.

### Fixed

- **logging**: a second `msk_log_init` could read freed memory. The first kept the address of the text `getenv` had
  copied onto the default allocator, which `alloc_reset`, or the end of an `alloc_push` scope the first call ran in,
  gives back to the caller. It keeps the level the text names now.
- **spiking**: two spikes that arrive at the same time are delivered in the order of their synapse indices as the
  unsigned numbers they are. An index past 2⁶³ sorted first; only a document or an unchecked push can hold one.
- **CI**: the toolchain installer is fetched to a file and then run. Piped into the shell, a failed fetch ran nothing
  and the step passed.

### Removed

- `src/crmath.cyr`, `src/crmath_data.cyr` and `src/fmtf.cyr` (2,111 lines), with `scripts/vendor_crmath.py` and
  `scripts/vendor_fmtf.py`, which wrote them. All were private, among them the count of non-finite values written as
  `null`, which nothing read.

### Docs

- Every issue mastishk had written up for cyrius and sakshi is fixed there. They are in
  `docs/development/issues/archived/`, each with what closed it, and the port plan's ledger of stand-ins (§10) has no
  open row.
- `SECURITY.md`: what the JSON readers refuse, and that reading `MASTISHK_LOG` opens no file on Linux any more.
- `SECURITY.md`: how much heap a read in the default form takes, which is what a limit on untrusted documents has to be
  sized by. It said 6 to 20 times the document. The most is 40 times, for nested empty arrays, which took 2.0.2 up to 88
  times.
- README and `docs/architecture/overview.md`: kiran takes the Rust crate 1.3 as an optional dependency. They said it
  used neither.
- The roadmap's planned minors move up by one, since this release is 2.1.0: the modelling items are 2.2, pharmacology
  2.3, and so on.

## [2.0.2] - 2026-12-08

mastishk 2.0.2 is a patch for bhava's re-pin. Its constant tables leave the static data a consumer's program counts,
so bhava's core plus `neuroscience` no longer crosses cycc's `large static data` advisory (131,072 B).
- **Static data:** mastishk's own share falls from 67,528 B to 6,152 B on x86_64 ELF and PE, and from 67,264 B to
  5,912 B on aarch64. A new gate step holds it to a budget.
- **Results:** no public name, signature or golden row changes. Every non-NaN result is bit-identical to 2.0.1's on
  x86_64 ELF, PE and aarch64. A signaling NaN argument to a primitive now gives a quiet NaN.
- **Docs:** bhava's Cyrius port is recorded as the first Cyrius consumer, and ADR 005 now says what exists of class F.

### Changed
- **crmath: re-vendored from kimiya 2.0.2** (tag `2.0.2`, `a4e70e2`). This follows kimiya's CHANGELOG 2.0.2,
  "Migration (vendors)", and its contract page `docs/architecture/001-vendored-mathx.md`.
  - kimiya's six tables that `src/crmath.cyr` reads are now `const` string literals: `_MSK_KM_CR_EXP_T`, `_EXP_ACC`,
    `_LN_T`, `_LN_ACC`, `_SC_T` and `_TWOPI`, 46,792 B. Each holds kimiya's little-endian 64-bit words, every byte a
    `\xHH` escape, on one line ending in `#skip-lint`. The 33 scalars stay `var`s.
  - `scripts/vendor_crmath.py` now gathers the data file's `const` items as well as its `var` items. It copies each
    table's line byte for byte and renames only the name, and it refuses a line that would differ in anything else.
    That way kimiya's copy, mastishk's and every other vendor's are identical literals, which the compiler stores once.
  - The vendored functions come back reading the tables without `&`. mastishk's own code reads no table, so nothing
    else changed (kimiya's Migration step 2: "mastishk: none").
  - Each table decodes to the 2.0.1 array's words, all 5,849 of them.
- **The Debug escape table is a `const` string literal** (`src/str_debug_data.cyr`, error).
  - `_MSK_STR_DEBUG_ESC` is 910 ranges, 1,820 words, 14,560 B. It was `var _MSK_STR_DEBUG_ESC: i64[1820]`. It is now
    `const _MSK_STR_DEBUG_ESC = "\x01\x00…";   #skip-lint`, in kimiya 2.0.2's form: little-endian words, every byte
    escaped with upper-case hex, one line.
  - `_msk_debug_escapes` reads `load64(_MSK_STR_DEBUG_ESC + 16 * mid)`, and `+ 8` for the range's end.
  - `scripts/vendor_str_debug.py` still takes the words from pravash 2.0.1 (tag `2.0.1`, `e3f614c`). It writes them in
    the new form and checks that the literal decodes back to pravash's words. `scripts/oracle/textform.py` reads the
    literal.
  - sharira 2.1.2 holds the same table as `_SHAR_STR_DEBUG_ESC`. Its literal is byte-identical to this one (compared
    on 2026-12-08 against sharira's 2.1.2 working tree), so a program that links both stores the bytes once.
- **Docs: bhava is a Cyrius consumer.**
  - bhava's Cyrius port pins mastishk 2.0.1 under its `neuroscience` feature and re-pins this release. Its bridge
    reads MskBrainMoodEffect's 28 fields. Its tests, benches and examples call `msk_brain_state_default` and
    `msk_brain_mood_modifiers`.
  - CLAUDE.md, the README, `docs/architecture/overview.md`, `state.md`, the port plan's inputs and ADR 001 said that no
    one consumes the Cyrius port. They now say otherwise.
  - The same pages, and ADR 005, now say: bhava 2.x on crates.io stays on `mastishk = "1"`, and secureyeoman resolves
    it through bhava 2.0.0. So crates.io's 1.3.x may carry a deprecation notice, but it is never yanked.
  - `state.md` closes its M0 item "publishing 1.3.0 to crates.io if not yet done": 1.3.0 is published.
  - The roadmap's status line read "Current: 2.0.0, Next: 2.0.1". The consumers' snippets now say `tag = "2.0.2"`.
- **Roadmap.**
  - The scaffolding retirement (deleting `rust-old/`, the 1.3.x notice) moves to 2.0.3, since this release took 2.0.2.
  - The planned `exp` cache (2.0.x performance, audit D5) now records a constraint: it is not a static global table.
    cycc counts every global, and dead-code elimination keeps them all, so a 64 KB memo would put every bhava
    neuroscience build back over the line. A process-wide mutable cache would also be state shared across callers.
    The memo lives per step, on the stack or in caller-owned scratch, or in MskBrainState's owned memory.

### Fixed
- **A signaling NaN argument gives a quiet NaN** (crmath, kimiya 2.0.2's fix).
  - exp, ln, pow and cos, each with its `_fast` and `_acc` path, returned a signaling NaN argument as it came. Each NaN
    branch now returns `x + x`, or `x + y` for pow. That quiets the NaN and keeps its sign and payload, as glibc does
    (IEEE 754-2019 §6.2).
  - `pow(sNaN, ±0)` and `pow(+1, sNaN)` give a quiet NaN, not 1.
  - A quiet NaN argument gives the bits it gave before.
  - Nothing here relied on the old behaviour:
    - gen.py's special values include one signaling NaN (`0x7FF0000000000001`), which reaches the exp, ln and cos
      rows. The parity harness counts any NaN as matching any NaN, so those rows pass unchanged.
    - No pow row has a signaling operand.
    - No test or workaround quieted a result.
- **The upstream ledger's L2 row pointed at a moved request** (port plan §10).
  - On 2026-12-07 ganita archived its correctly-rounded-tier issue as resolved in ganita 1.3.0, which ships an opt-in
    tier, `ganita_f64_<f>_cr`. `upstream_ledger.py --check` then failed the gates, since the request was no longer at
    its old path.
  - L2 now names `ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md`, and so
    do the `UPSTREAM(L2)` notes `vendor_crmath.py` writes.
  - L2 stays open. The 6.7.18 toolchain's stdlib carries ganita 1.2.15, which has no such tier, so the stand-in goes
    when the toolchain pin moves.
- **ADR 005 described a class F model that does not exist.**
  - It said "`gen.py --f32` models 1.3.0's f32 path", but `gen.py` takes only `--write`, `--check` and `--digests`, and
    the corpus has no class F row. It also gave run commands for `scripts/probes/p6_f32_stall.py`, which 2.0.1
    removed.
  - The ADR now says the model was planned and never built. P6's tables are its last output, and P6 does not run
    again: it read the Rust text. `mpfr_ref.py` keeps the binary32 primitives a model would use.
  - The port plan's class F lines say the same.
  - Whether to build the model is the maintainer's call. The roadmap's new "class F model" item says what it would
    cover. bhava's ADR 009 row 24 plans its own model meanwhile.

### Added
- **The static-data budget** (`scripts/static_data.sh`; a gates step and a CI step).
  - It builds a program that includes `dist/mastishk.cyr`, and the empty program with the same stdlib leaves (the
    bundle's `# Requires` block), for x86_64 ELF, aarch64 and PE (cross builds, not run). It reports the difference
    of their static data, which is mastishk's own: the `.bss` on ELF, and on PE `.rdata` less the string pool
    `CYRIUS_STATS=1` reports (bhava's P9 method).
  - It fails past a recorded budget: 6,400 B on x86_64 ELF and PE, and 6,144 B on aarch64. These are the 2.0.2
    figures plus room for a few scalar globals. It also fails if any build warns.
  - Before this, nothing measured the bundle's static data. mastishk's own harnesses hit the advisory twice
    (port-parity §4.21 and §4.30), and bhava's build was the first to cross it.
  - A planted 512 B table fails it, on all three targets.

| Static data (B) | 2.0.1 | 2.0.2 |
|---|---|---|
| mastishk's own, x86_64 ELF | 67,528 | 6,152 |
| mastishk's own, aarch64 | 67,264 | 5,912 |
| mastishk's own, PE | 67,528 | 6,152 |
| with its stdlib leaves, x86_64 ELF | 85,608 | 24,232 |
| the stdlib leaves alone, x86_64 ELF | 18,080 | 18,080 |

The saving, 61,376 B on ELF, is the seven tables (61,352 B) plus 24 B of alignment. bhava measured its core plus
`neuroscience` at 132,952 B on ELF with mastishk 2.0.1. With 2.0.2 and bhava's core unchanged, it would hold
71,576 B.

### Performance
- **No change.** An A/B of the 2.0.1 and 2.0.2 code ran four rotations. The median change over 67 benches was
  −0.8%, and the 17 twins ranged from −2.9% to +1.1%. Two `cyrius bench` sets in opposite orders gave +1.1% and
  +2.5%, and in each the build that ran at the higher load looked slower. The full table is in
  `docs/benchmarks-rust-v-cyrius.md`, "At 2.0.2".
- A table read compiles to the same instructions either way.
- The literal tables start at no particular alignment, so most 8-byte table loads are unaligned. Padding them to
  8 bytes in a scratch build measured within 0.4% of 2.0.2, which is noise.

### Verification
- **Bit-identical to 2.0.1.** One probe program was built against 2.0.1's `dist/mastishk.cyr` and again against
  2.0.2's, then run on x86_64 ELF, aarch64 (qemu) and PE (wine). It hashes:
  - exp, ln, pow and cos through every entry point: the root, `_fast` with its flag, and `_acc`. That is 120,000
    arguments each for exp, ln and cos, and 180,000 for pow, so 1,620,000 results in all.
    - For each function, 60,000 arguments are raw 64-bit patterns, with NaN, ±∞ and subnormals among them.
    - The rest come from the working ranges. pow's include integer exponents of negative bases.
  - `_msk_debug_escapes` over all 1,114,112 code points.
  - 300 brain ticks (dt 0.5, then 16), the 28 mood-modifier fields, and the brain's `{:#?}` text.

  Results:
  - The hash that treats every NaN as equal, and the raw-bit hash of every call without a signaling-NaN argument, are
    the same in both builds and on all three targets.
  - The only differences are the 216 NaN results of calls whose argument was a signaling NaN: 2.0.1 returned them
    signaling, 2.0.2 quiet.
- **The gates** (`scripts/gates.sh`) pass, with every step at exit 0.
  - `gen.py --check`: 46 files, 112,786 rows, 0 differences.
  - `cr_verify.py`: correctly rounded, the same bits on every target.
  - The corpus on x86_64 ELF, ELF `--bounds`, PE and aarch64: 111,512 rows ok plus 16 accepted, and biochemistry's
    1,258 ok. Each target gives one summary, with no warning.
  - Each target's test log is line for line the 2.0.1 gates' log, per-function parity lines included.
  - The example's output matches on three targets, and the 23 doc blocks build and run.
  - Coverage is 633 of 633 functions. Hygiene, the audit, the ledger and the probes are clean, and the new
    static-data step passes on all three targets.

## [2.0.1] - 2026-12-05

mastishk 2.0.1 is the P(-1) hardening release: an audit of 2.0.0 (`docs/development/audit-2.0.1.md`, 33 findings)
and its repairs. No name or signature changes; the few refusals and error codes that do change are listed below.
- **Memory:** a push of an element of its own buffer, and a clone or growth of an emptied value, no longer touch
  freed memory. A brain tick refused for memory leaves the brain unchanged.
- **The text layer:** an arena too small for a document answers `MSK_ERR_OUT_OF_MEMORY`, and a read writes none of
  bayan's globals. `MASTISHK_LOG` is read once. Refused pushes log nothing.
- **The modules:** five golden rows change on purpose. The melatonin light factor past l²'s overflow gives its limit
  instead of NaN (4 rows), and an inactive drug-effect ledger holding an effect is refused (1 row). ADR 002 rows 26
  and 27 record both.
- **Tooling:** the gates and CI check the library itself, through both bundles, and count warnings. Releases ship
  the two bundles.
- **No Rust anywhere:** 1.3.0's values are frozen in `scripts/oracle/spec_values.py`, and nothing reads, compiles or
  runs Rust. The gates pass without `rust-old/`.
- **Benchmarks:** unchanged; every twin is within 0.9–5.9% of 2.0.0, in a quieter window
  (`docs/benchmarks-rust-v-cyrius.md`).

### Added
- **The P(-1) audit for 2.0.1** (part 1) — `docs/development/audit-2.0.1.md`, the hardening pass's ledger. It comes
  from four independent reads of `src/`, each confirmed with probe programs, a hand review of the tooling, CI and
  docs, and 1,000,000 fuzz inputs per harness under `--poison=ab`. It holds 31 findings with their evidence, six
  decisions for the maintainer and a repair plan in six parts. The worst findings:
  - pushing an element of the same container reads freed memory, and faults above 4 KiB;
  - cloning an emptied (moved-from or dropped) value faults in four of the seven owned types;
  - a brain tick refused memory at its circuit step returns with half the step applied;
  - the gates' lint loop never lints `src/brain.cyr` or `src/pharmacology.cyr`;
  - the build and vet gates check none of the library, because `src/main.cyr` includes no module.

  No wrong value was found on any path the golden corpus covers.
- **The memory fixes' tests** (part 2): 40 assertions, from the audit's probes, in four suites.
  - pharmacology gains 19 (now 159), spiking 8 (now 150), circuit 7 (now 73) and brain 6 (now 187).
  - Every same-buffer push and move runs while its buffer moves past 4 KiB.
  - Each emptied type is cloned and grown.
  - A refused brain tick is compared with the brain before it, byte for byte.

  On 2.0.0's source all four suites die with SIGSEGV. Every suite and the parity corpus also pass in poison mode
  (`cyrius test -D CYRIUS_POISON`).
- **The text layer's tests** (part 3): 45 assertions in seven suites.
  - json gains 12 (now 92), logging 9 (117), neurotransmitter 6 (36), pharmacology 7 (166), circuit 7 (80), coupling
    3 (59) and spiking 1 (151).
  - A valid document on a 64-byte arena, through `_msk_jr_doc` and three public readers, one of them an owned type's.
  - bayan's process-wide error, unchanged across three reads.
  - The three readers no suite entered: TransmitterState's, ActiveDrug's and RegionCouplingParams' default forms.
  - Null and negative-length logging texts, and a hundred inits that allocate nothing.
  - Refused pushes that log nothing; refusals at INFO that emit nothing.

  On part 2's source, the J1 checks fail in three suites and the L1 checks in two. The null logging texts fault there.
- **The modules' tests** (part 4): 16 assertions in two suites, pharmacology 11 (now 177) and chronobiology 5 (67).
  - Five bindings outside their enums ticked 1,200 times beside a drug-free state: the transmitters stay identical,
    bit for bit.
  - An inactive ledger's edges: an offset refused; the identity with a −0.0 offset, and an active ledger, read.
  - Light at +inf and 1e300 lux ticked: melatonin at 10% of the dark curve.

  On part 3's source the light group fails 4 of its 5 checks, and a probe's inactive ledger with an offset reads.
- **`scripts/upstream_ledger.py`** (part 5, audit T6): pramana's checker, changed only in its paths. It ties every
  `UPSTREAM(Ln)` note in `src/` to an open row of the port plan's §10 ledger, and each row to its stand-in and its
  upstream request. The ledger now has the form the checker reads: a status column, each request as
  `<repo>:<path>`, and the retired L3 as a closed row.
- **An upstream addendum** (part 3, audit J7) to cyrius's open issue on `_f64_parse_n`'s exponent digits, which pramana
  and bodh already carry a stand-in for: mastishk is a third consumer (`docs/development/issues/`).

### Changed
- **Nothing reads Rust any more** (2.0.1 part 6, audit T7; decision D3 as revised by the maintainer). The port
  brought over functionality, and the oracle's reference was always accuracy, not the language.
  - Every value `gen.py` took from 1.3.0's text is frozen in `scripts/oracle/spec_values.py` (828 lines), which
    `gen.py` reads instead: each const with its doc comment, the Default literals, the drug presets, the enum
    variants and struct field names, the serde defaults, MastishkError's Display formats, the tracing targets and
    the example's expected output.
  - The readers are gone. `rustsrc.py` keeps only Rust's text forms of a value (serde_json's and Display's f64
    text, Debug's rendering) as `scripts/oracle/textform.py`.
  - The generated data files and golden files are identical, byte for byte, apart from the line naming their
    source. The golden digests change for that line alone.
  - CLAUDE.md's rules, ADR 001, the port plan, the README, the guides and the overview say so. `rust-old/` is the
    maintainer's to delete, and nothing depends on it.
- **The gates and CI check what they claim** (2.0.1 part 5, audit T1–T6, T9).
  - `scripts/hygiene.sh`, run by both, checks fmt, lint and doc on every source, test, bench, fuzz, probe and example
    file, then lints and vets both bundles. `cyrius lint` refuses `src/brain.cyr` and `src/pharmacology.cyr` alone;
    2.0.0's loop passed any refusal silently, so those two were never linted (T1). Such a module now passes only when a
    bundle lists it, since the bundle's lint covers it.
  - The build and vet of `src/main.cyr` checked no module, because the entry point is a scaffold that links none (T2).
    The bundles are vetted instead.
  - CI counts warning lines (`cyrius test` must be warning-free), and runs the hygiene script and the ledger check
    (T3). The count is one `awk`: its first form, a `grep` pipeline, exited 1 on a clean log, and the step's shell
    (`bash -e -o pipefail`) ended CI's first run there, after both test runs had passed.
  - The gates run `vendor_fmtf.py --check` where impetus is checked out (T4).
  - A missing tool of the repo's own now fails where it was a milestone SKIP (T5). Both fuzz runs use
    `--poison=ab`, which also catches overreads.
  - `cyrius audit`'s step prints its own fmt, lint and docs lines (T9). In part 2 its `tail` showed only benchmark
    names containing "error", and hid the cause.

  Each new check failed on a planted defect, and the 2.0.0 lint loop passed the one planted in `src/brain.cyr`.
- **The release ships the bundles** (decision D4). Each tag attaches `mastishk-<tag>.cyr` and
  `mastishk-biochemistry-<tag>.cyr` beside the source tarball, both in `SHA256SUMS`, as akshara ships its bundle.
  They replace `src/main.cyr`'s scaffold binary, which links no module. `src/main.cyr` stays the `[build]` entry,
  and its comment says what it is.
- **The roadmap, by release line** (2.0.1 part 1). Done items leave it, and the CHANGELOG keeps them: the port, and
  the 1.x accuracy follow-ups and API items that 1.2.1 and 1.3.0 shipped. Open work is organized as:
  - 2.0.1 (this audit) and 2.0.2 (retiring the port's scaffolding);
  - 2.0.x performance, upstream and consumers;
  - 2.1.x (modelling and API refinements);
  - 2.2.x–2.6.x (completeness, one theme per line: pharmacology, neuromodulators, regions, computational models, the
    remaining systems);
  - the unscheduled integration clients.

  The port plan's §12 points at it.

### Removed
- **`scripts/surface_parity.py` and `scripts/rust_test_ledger.py`** (2.0.1 part 6), the port's bookkeeping, which
  read the Rust text. Their records stay: 593 of 593 public items and 325 of 325 tests
  (`docs/development/rust-test-ledger.md`, now a frozen record). The gates and CI drop their steps.
- **Probes p2 (BrainState's layout) and p6 (the f32 stall table)**, which parsed the Rust text. Their results stay
  in port-parity §3 and ADR 005. `scripts/hygiene.sh` no longer generates p2's include (part 5's T10).

### Fixed
- **A push of an element of its own buffer read freed memory** (2.0.1 part 2, audit S1).
  - `_msk_buf_push` and `msk_spiking_network_add_neuron` reserved before reading their argument. Rust's
    `v.push(v[0].clone())` — `msk_drug_profile_add_binding(&p, msk_drug_profile_binding(&p, 0))`, or a network's own
    neuron or synapse — therefore read the freed block, and faulted once the block was past 4 KiB.
  - The argument is now read at its new address.
  - The circuit's and the pharmacology's moves (`add_population`, `administer`) empty a same-buffer source at its new
    address too.
- **Emptied values** (audit S2).
  - Cloning a dropped or moved-from DrugProfile, ActiveDrug, PharmacologyState or BrainState faulted, and so did
    growing any emptied owned value.
  - An emptied value is now the empty value, as Circuit, NeuralPopulation and SpikingNetwork already cloned it. It
    clones to an empty value on the freelist, and growing it records the freelist as its owner.
  - Administering an emptied profile again (in Rust, a use after a move) is refused with
    `MSK_ERR_INVALID_DRUG_PARAMETER`. 2.0.0 added a nameless drug instead.
- **In-place constructors** (audit S3). `msk_spiking_neuron_izhikevich` and `_lif` cleared `*out` before copying an
  argument that lay inside it, and `msk_active_drug_new` did the same with the drug's own profile. Each now copies
  its argument first.
- **A refused brain tick left half a step applied** (audit S4). A circuit past 32 populations grows its input scratch
  on the first tick after it grows. When that growth was refused, `msk_brain_state_tick` returned
  `MSK_ERR_OUT_OF_MEMORY` after steps 0–21 had run. It now reserves the scratch before its first step, so a refusal
  leaves the brain unchanged, byte for byte, sub-stepped ticks included.
- **The presets' `*out` on a refusal** (audit S5). Each of the six presets now builds into a temporary, so a refused
  allocation leaves `*out` untouched, as their docs say. 2.0.0 left it zeroed.
- **Docs** (audit S6): the circuit's and the pharmacology state's clone docs name the allocator each part is copied
  on. ADR 002 row 4 and the migration guide's memory section record the emptied-value rule and same-buffer pushes.
- **Tooling docs** (2.0.1 part 5, audit T4). CLAUDE.md lists `src/fmtf.cyr` among the vendored files with
  `vendor_fmtf.py`, adds the new checks, and vets the bundles where it vetted `src/main.cyr`. ADR 004 names fmtf's
  source, impetus, where it named rasayan. CONTRIBUTING's cleanliness check runs the hygiene script.
- **A probe's include on a fresh checkout** (found in part 5). `scripts/probes/p2_layout.cyr` includes the structs
  its generator writes to `build/probes/`, so on a fresh checkout, as on CI, lint could not parse it. 2.0.0's loop
  passed the refusal silently. `scripts/hygiene.sh` runs the generator first, as `scripts/probes/run.sh` does.
- **The melatonin light factor's NaN** (2.0.1 part 4, audit M1, decision D2). Past about 1.34·10¹⁵⁴ lux (or at
  +inf), 1 − 0.9·l² / (l² + 100²) was inf/inf = NaN, as in Rust, so melatonin and alertness stayed NaN until the light
  changed. The factor is now its limit, 1 − 0.9, wherever l² overflows: the value the finite path already gives from
  1e154. Four golden rows change on purpose (1e155, 1e300, f64::MAX and +inf: NaN → 0.09999999999999998). gen.py's
  model makes the same change, and ADR 002 row 26 records it.
- **A saved inactive drug-effect ledger holding an effect** (audit M2, D2). `PharmacologyState`'s reader took an
  `applied` ledger marked inactive whatever it held. Its next tick then subtracted an offset nothing had added: a
  glutamate baseline of 0.5 fell to 0 in three ticks of fluoxetine. Such a document is now refused with
  `MSK_ERR_DESERIALIZE`; neither Rust nor the port writes one. One golden row changes on purpose: an active ledger
  with its `active` key removed, read in 2.0.0, is a refusal. The model makes the same change, and ADR 002 row 27
  records it.
- **`#pure`** (audit M5) on thirteen functions that only read: the HPA kinetics' equality and two allostatic rates,
  four pharmacology helpers, and the six enum-name functions.
- **Docs** (audit M3, M4, M6).
  - M3: as in Rust, `stimulate(NaN)` and `fire_dopamine_burst(NaN)` leave the level NaN for good, and a NaN or +inf
    onset delay keeps a drug in the tick. Their docs say so, and the roadmap's 2.1.x line takes up a guard.
  - M4: ADR 002 row 9 records that the pharmacology tick skips a binding outside its enum.
  - M6: eight statements the code contradicted. They covered the HPA timescales, the Coincident absorption, the
    consolidation order, `pfc_maturation`'s peak, the insula's infinite dt, `_msk_clamp`'s bounds, the reader's
    `gaba_pam_cache`, and the architecture overview's step numbers, which now follow the source's 0–24.
  - The migration guide's edge cases list M1 and M2.
- **An arena too small for a document read as a malformed one** (2.0.1 part 3, audit J1).
  - Every reader answered `MSK_ERR_DESERIALIZE` when its allocator refused part of the value tree.
  - The parse is now `_msk_jr_doc`, which returns a Result: `Err(MSK_ERR_OUT_OF_MEMORY)` for a refused tree, and
    `Err(MSK_ERR_DESERIALIZE)` for anything else bayan refuses. Each of the 53 readers refuses with its code before it
    reads a field.
  - The parse is bayan's reentrant form, its state on the stack, so a read no longer writes bayan's two process-wide
    error slots (audit J3). The parity harness reads a mapped row's reason from its own bayan parse, and accepts the
    same 16 rows.
- **A repeated `msk_log_init` grew the heap** (audit J2). The stdlib's `getenv` returns a fresh heap copy on each
  call, 4 KiB on Windows, and the global heap never frees. `MASTISHK_LOG` is now read once per process. With
  `MASTISHK_LOG=info`, 1,000 inits grew the heap by 8,008 bytes on 2.0.0, and by 0 now.
- **A null C string faulted in logging** (audit J6). `msk_log_parse(0, n)` with n > 0 and a negative length are now
  refused (-1). A null default is a refused default (ERROR) in `msk_log_level_of` and `msk_log_init_with_level`.
- **A refused push was logged as done** (audit L1). The DEBUG events of `msk_circuit_add_population`,
  `msk_circuit_add_synapse` (found during the fix) and `msk_pharmacology_state_administer` came before the push.
  Rust logs first too, but its push aborts on a refusal. Each event now follows its push and reads the moved value,
  so a refusal logs nothing; a success logs the same text as before.
- **Refusal reasons were formatted at every level** (audit L2). The circuit's and the spiking network's
  `add_synapse`, `set_input` and `set_inputs` built their InvalidCircuit reason before the level test. Each reason is
  now built in its own frame, and only when DEBUG passes.
- **Docs** (audit J3, J4, J5, J7, J8).
  - SECURITY.md: the `/proc/self/environ` read and its cache, the JSON rows' UTF-8 and memory, and the threads row's
    process-wide values.
  - ADR 002 row 8: a second init replaces the level, where Rust's `try_init` keeps the first subscriber.
  - ADR 004: part 3's as-built notes, the integers below −2⁶³ (J8), and a seventh mapped row for the 7-digit exponent
    (J7), the one that reads a wrong value instead of refusing.
  - The usage guide: the default reader's heap growth (39 KB per restore of a 6.6 KB brain document), and the `_a`
    form on an arena, reset per read, which grows it by 0.
  - The migration guide: six rare inputs. Each `_a` reader's doc lists `MSK_ERR_OUT_OF_MEMORY`.

## [2.0.0] - 2026-12-04

mastishk 2.0.0 is a Cyrius library: the port of the Rust crate 1.3.0. The Rust crate stays frozen in `rust-old/` as
the functional spec, and on crates.io as 1.x for Rust consumers. Every module, feature, test, benchmark and example of
1.3.0 has a Cyrius counterpart, verified without running any Rust (ADR 001):
- **The golden corpus:** 112,786 rows, each function's accurate value (the spec's formula in binary64 with correctly
  rounded primitives, MPFR), pass on x86_64 ELF, Windows PE and aarch64. 16 JSON reader rows are accepted under
  ADR 004.
- **The Rust tests and surface:** 325 of 325 tests ported, and 593 of 593 public items mapped to their Cyrius names.
- **The example and the docs:** the example's output is identical on three targets, and every code block in the
  README and the guides builds and runs.
- **The benchmarks:** each of 1.3.0's 17 has a Cyrius twin. At the release the twins take 10.0 to 18.6 times as
  long as Rust's (`docs/benchmarks-rust-v-cyrius.md`). Most of the cost is correctly rounded f64 transcendentals
  where Rust calls its f32 libm, and calls that rustc inlines.

The plan of record is `docs/development/mastishk-port-plan.md`, and its decisions are ADRs 001–005.

### Breaking
- **A Cyrius library, not a Rust crate.** A consumer declares mastishk in `cyrius.cyml` and includes
  `dist/mastishk.cyr` (`[lib]`: every module and logging), or `dist/mastishk-biochemistry.cyr` after rasayan 2.0.1's
  bundle (`[lib.biochemistry]`). Rust consumers stay on 1.x.
- **The API's shape** (ADR 002, 25 rows):
  - `msk_` names (D4);
  - f64 everywhere (D1, ADR 005);
  - `MSK_ERR_*` codes in value-form `Result`s, and no aborts (D7);
  - out-pointers for wide results;
  - owned types with `_clone` and `_drop` (D8);
  - integer enums;
  - one f64 spiking clock (D13).
- **Results differ from 1.3.0's** where its f32 arithmetic stalled or drifted (ADR 005). At 60 fps, 17 update
  statements stall or drift by 1% or more: allostatic load stops at 0.5, receptor availability freezes, the PK clock
  stops at 6.07 days, and a simulated day lasts 25.4 h. In 2.0 each follows its formula at every `dt`.
- **Migration:** [`docs/guides/migration-2.0.md`](docs/guides/migration-2.0.md) maps every kind of Rust call onto
  its Cyrius counterpart. 1.x JSON documents load unchanged.

### Changed
- **The Rust crate moved to `rust-old/`** (M0 part 1). It is frozen at 1.3.0 as the functional spec, and read as text
  only. Its workflows, benchmark record and scripts, and its architecture and usage docs, moved with it.
- **The repository is a Cyrius project**: `cyrius.cyml` (toolchain 6.7.18, version from `VERSION`, optional rasayan
  2.0.1 behind `biochemistry`), a scaffold entry point with test, bench and fuzz stubs, and Cyrius CI and release
  workflows. `CLAUDE.md` now carries the Cyrius rules.
- **`[deps]`** gains `sakshi`, `log` and `bayan` (M0 part 3b). Dependencies resolve with
  `cyrius deps --features biochemistry`, which locks and vendors rasayan 2.0.1.
- **CI runs every gate a runner can** (M8 part 3). `ci.yml` ran the reference corpus, the build and the tests. It now
  also runs the benchmarks, the fuzz harness, coverage (at least 80 % of functions), vet and audit. It also checks the
  parity bookkeeping (surface and Rust-test ledger), the example's output against `basic.expected`, and the docs'
  code. The PE and aarch64 runs and the cross-checks against sibling checkouts stay in `scripts/gates.sh`.
  `release.yml`, which runs CI first, now resolves dependencies as CI does (`--locked --features biochemistry`).
### Added
- **docs/adr/** — ADR 001 (the port, with decisions D1–D14), 002 (API divergences), 003 (correct rounding),
  004 (JSON and Debug) and 005 (f64 everywhere).
- **docs/development/state.md** — live port state.
- **The reference tooling** (M0 part 2), Python and MPFR only:
  - `scripts/oracle/` holds `golden.py`, `mpfr_ref.py`, `rustsrc.py` and `gen.py`;
  - the golden corpus is generated, never committed, and `digests.txt` is committed;
  - `src/constants.cyr` and the harness's `const` dispatcher are generated from the spec.
- **The correctly rounded primitives**: `exp`, `ln`, `pow` and `cos`, vendored from kimiya 2.0.1 into
  `src/crmath.cyr` and `src/crmath_data.cyr` by `scripts/vendor_crmath.py`.
- **`src/mathx.cyr`** — the Rust-semantics helpers: NaN-correct `min`, `max` and `clamp`; the saturating `as u64`;
  and an exact `fmod` with `rem_euclid`.
- **The parity harness** (`tests/parity.tcyr`, on rasayan's core): 5,876 golden rows, all ok on x86_64 ELF,
  `--bounds`, PE and aarch64.
- **Probe 0** (`scripts/probes/p0_math.cyr`) and `docs/development/port-parity.md`.
- **`scripts/gates.sh`** — every gate, one target at a time (M0 part 3a).
- **`scripts/oracle/cr_verify.py`** — the dense MPFR sweep of the vendored primitives: 5.16M arguments, 0 mismatches,
  identical on x86_64 ELF, aarch64 and PE.
- **Probes P1–P4 and P10** (`scripts/probes/`, `run.sh`):
  - P1: sub-step counts;
  - P2: BrainState's shape and copies;
  - P3: the spike heap on Rust's algorithm;
  - P4: the absorption Newton solve;
  - P10: f64 hygiene.

  P1, P3 and P4 are checked against Python references on three targets.
- **Probes P6–P9 and P11** (M0 part 3b):
  - P6: the f32 stall table of every dt-driven statement, in ADR 005;
  - P7: sakshi's cost;
  - P8: JSON;
  - P9: rasayan 2.0.1 as the optional dependency;
  - P11: correct rounding's cost.
- **`src/fmtf.cyr`** — serde_json's and Rust's Display f64 text, vendored from impetus by `scripts/vendor_fmtf.py`.
- **`docs/development/issues/`** — three upstream addenda, drafted for the maintainer.
- **error** (M1 part 1) — `src/error.cyr`, the port of `error.rs`:
  - the `MSK_ERR_*` codes in `MastishkError`'s variant order, plus `MSK_ERR_DESERIALIZE`, `MSK_ERR_OUT_OF_MEMORY` and
    `MSK_ERR_BUFFER_TOO_SMALL`; `msk_error_name` and `msk_error_message`;
  - the crate-private `validate_dt` as `_msk_validate_dt`, which every tick will call first;
  - thiserror's Display text of every variant, from `msk_error_display_f`, `msk_error_display_text`,
    `msk_error_display_level` and `msk_error_display_transition`. Each writes into a caller's buffer, never grows it,
    never allocates, and returns the whole length so a cut text is detectable;
  - Rust's `{:?}` of a str, which the transition's text needs and the Debug writers of M2b and M4 will reuse. It reads a
    text as `String::from_utf8_lossy` does (ADR 002 row 16);
  - a refusal's Display text goes out as one level-gated sakshi DEBUG event, built on the stack.
- **`src/str_debug_data.cyr`** — vendored: the 910 ranges of code points rustc 1.99.1's `<str as Debug>` escapes
  (Unicode 17.0.0). pravash's Rust generator recorded them char by char, and `scripts/vendor_str_debug.py` copies them
  from pravash's tag 2.0.1 (`--check` in CI and the gates).
- **The error rows** — 656 golden rows, class A, all ok: `validate_dt`, each variant's message, every variant's Display
  text and a str's Debug text. Each is modelled in Python from the spec's text (`gen.display_variant`,
  `rustsrc.debug_str`).
- **The Rust tests of error** — error.rs's three, and tests/integration.rs's four error-Display tests, in
  `tests/error.tcyr` (76 assertions).
- **`scripts/surface_parity.py`** — every public item of a ported Rust module has its Cyrius name (error: 9 of 9).
  It runs in the gates.
- **`scripts/rust_test_ledger.py`** — every Rust test is ported by its module's milestone, marked `# rust <file>:
  <test>`. It writes `docs/development/rust-test-ledger.md` and runs in the gates (7 of 325 ported, 0 due unported).
- **logging** (M1 part 2) — `src/logging.cyr`, the port of `logging.rs`:
  - `msk_log_init` and `msk_log_init_with_level` read `MASTISHK_LOG` as Rust's `EnvFilter` reads the forms that set
    one level for all of mastishk (ADR 002 row 8); `msk_log_parse` and `msk_log_level_of` give that level without
    applying it. Other forms are refused with one warning, and the default applies;
  - the event helpers mastishk's 64 `tracing` sites port through. A site tests its level first and builds its event
    on the stack only when the level passes, never allocating. Filtered out, a site costs 5 ns.
- **The logging rows** — 196 golden rows, class A, all ok: every `MASTISHK_LOG` form and default. `scripts/oracle/
  logging_xcheck.py` compares the forms with Rust's own filter, through rasayan 2.0.1's measurement of the same
  statement on the same tracing-subscriber: the 98 forms the port reads match it exactly (port-parity §4.2). It runs in
  the gates when a rasayan checkout sits beside this one.
- **`tests/logging.tcyr`** (108 assertions) — every form read and refused, init, and each event helper's text and gate,
  including events at extreme values with no heap byte.
- **The fuzz harness** (`tests/mastishk.fcyr`) — 50,000 inputs through `MASTISHK_LOG`'s readers and the text writers.
- **Benchmarks** (`tests/mastishk.bcyr`) — the dt check, an event site filtered out and emitted, the env reader and
  the text writers, against an empty call.
- **The example** (M8 part 1) — `docs/examples/basic.cyr`, the port of `examples/basic.rs`: a default profile, a
  dopamine spike, a stress response and five seconds of decay, printed to three decimals. It includes
  `dist/mastishk.cyr` as a consumer does. `docs/examples/basic.expected` is generated: gen.py reads `basic.rs`'s
  statements from the Rust text and evaluates them on the f64 model, and refuses any printed value within 10⁻⁹
  thousandths of a rounding midpoint, so the stdlib's `fmt_float_buf` prints the exact rounding. `scripts/gates.sh`
  builds and runs it on ELF, PE and aarch64; all three print `basic.expected` byte for byte.
- **The nested fields' addresses** (M8 part 1, ADR 002 row 25) — an accessor for each Rust public field whose type is
  a public struct, as BrainState's (row 22): `msk_neurotransmitter_profile_<transmitter>` for the twelve transmitters,
  `msk_hpa_state_kinetics`, `msk_coupling_params_circuit_gain` and `_region`, `msk_active_drug_profile` and
  `msk_pharmacology_state_receptors`. Porting the example found the gap: `profile.dopamine.stimulate(0.4)` needed a
  private offset. ReceptorMap's 19 receptors are reached through `msk_receptor_map_get_mut`, as in Rust.
  `scripts/surface_parity.py` now checks the rule for every such field (36 more items: neurotransmitter 31 of 31,
  receptor 70 of 70). Each module's suite tests its accessors (10 assertions in all).
- **Issue draft** — an addendum to cyrius's open `fmt_float_buf` issue: in-range values next to a midpoint print the
  other digit (0.15 at 1 decimal prints `0.2`, Rust `0.1`; 494 of the 1,000 values 0.0005…0.9995 at 3 decimals).
- **The migration guide** (M8 part 2) — `docs/guides/migration-2.0.md` maps 1.3.0's API onto 2.0's. It covers names
  (D4), f64 (D1), the error codes, nested fields, owned buffers, out-pointers, vectors, enums, text, the spiking clock,
  JSON, Debug, equality, logging, accuracy, the biochemistry profile (D5) and the edge cases: each of ADR 002's 25
  rows, with Cyrius code beside the Rust it replaces.
- **The user docs, ported** (M8 part 2) — `docs/guides/usage.md` and `docs/architecture/overview.md` are 1.3.0's
  usage guide and architecture overview in Cyrius. The guide adds a logging section and says who owns which memory.
  The overview's module map is 2.0's files, its tick order points at `src/brain.cyr`, and it adds how the port is
  checked. The README is rewritten for 2.0.0, with a quick start, the profiles and the verification record.
  Getting started, CONTRIBUTING and SECURITY drop the port-in-progress and Rust-only text: SECURITY's attack surface
  now covers the JSON readers, memory and threads.
- **`scripts/doc_examples.py`** (M8 part 2) — pravash's checker with mastishk's two bundles: every ```` ```cyrius ````
  block in the README, the guides and the architecture pages is formatted, lint-clean, built warning-free against
  `dist/` and run to exit 0. A block with `fn main` is a whole program, written as a consumer includes the bundle;
  any other block is the body of one. 22 blocks in 6 docs, one of them on `[lib.biochemistry]`. A negative control
  (an undefined name, an f64 warning, a nonzero exit, misformatting) fails all four. `scripts/gates.sh` runs it as
  step 3c.
- **LICENSE** — the GPL-3.0 text (the canonical `gpl-3.0.txt`, as rasayan carries it). `Cargo.toml` and
  `cyrius.cyml` declared GPL-3.0-only, but the repository had no license file, not even at 1.3.0.
- **The release benchmark record** (M8 part 3) — all 17 twins in one build and one window, the median of five runs
  (x86_64, load 2.25–2.91): 10.0× (`pharmacology_tick_idle`, 209 ns) to 18.6× (`brain_state_tick`, 9.92 µs) Rust's
  time. Every twin is within 2.3% of the figure recorded at its milestone.
- **Issue draft** (M8 part 3) — an addendum to cyrius's open `#inline` issue: four benchmark twins with no
  transcendental take 10–15× Rust's time, nearly all of it calls that `#inline` refuses (more than two parameters, or
  a branch). Rust's NaN-correct `min` / `max` / `clamp` must branch, at 205 call sites in `src/`.
- **biochemistry** (M7 part 2, completing M7) — `src/biochemistry.cyr`, the port of `biochemistry.rs`, in the new
  `[lib.biochemistry]` bundle (`dist/mastishk-biochemistry.cyr`: `[lib]` plus the module; its consumer includes
  rasayan 2.0.1's bundle ahead of it, port plan D5):
  - `MskPrecursorState` (its Default, codecs, Debug) and `MskBiochemFlux` (codecs, Debug);
  - `msk_compute_biochem_flux(precursors, out)` over six of rasayan's `ry_*` bridges, the flux in f64 (Rust's `as
    f32` narrowing gone under D1; ADR 002 row 24), `msk_apply_biochem_flux` with its TRACE event, and
    `msk_cortisol_kinetic` / `msk_melatonin_kinetic` over rasayan's hormonal bridges;
  - the structs' field names and PrecursorState's Default are generated (`src/biochemistry_data.cyr`).
- **The biochemistry rows** — 1,258 golden rows, all ok (B 1,164, A 94): compute_biochem_flux over seeded precursors
  and each field's edges, apply_biochem_flux over profiles × fluxes (both branches of the GABA / glutamate ratio, a
  ratio of 0.5 and one ulp past it, the floors) × blends (clamped, NaN, inf), the kinetic wrappers over their
  inputs' edges, and both structs' JSON, Debug and documents. gen.py models rasayan's eight bridges from rasayan
  2.0.1's own Cyrius (`lib/rasayan.cyr`, tag-pinned and tracked), checking every function it transcribes against that
  text, and biochemistry.rs's statements against the spec.
- **A second parity harness**, `tests/parity_biochemistry.tcyr`: with rasayan's bundle in `tests/parity.tcyr`, that
  harness's static data passed the compiler's 128 KiB advisory (a consumer's program of rasayan and the bundle builds
  clean). It replays biochemistry alone on the minimal includes; `tests/parity.tcyr` skips it. `scripts/gates.sh`
  compares each target's set of parity summaries and requires every one clean. Fuzz and benches follow the same split
  (`tests/biochemistry.fcyr`, `tests/biochemistry.bcyr`).
- **`tests/biochemistry.tcyr`** (20 assertions) — biochemistry.rs's 7 tests, apply_biochem_flux's branches, floors
  and clamp, the flux as rasayan's values, round trips, refused writers, the TRACE event. **The Rust-test ledger
  reads 325 of 325: every Rust test is ported.**
- **Fuzz:** the two readers, 5,571 PrecursorStates (each then computed and applied) and 6,250 fluxes of 50,000
  inputs. **Surface parity:** biochemistry 13 of 13; no module is scheduled any more. P9's name check: still none of
  rasayan's 1,442 names shared with mastishk's 1,693.
- **Benchmarks** (no Rust twins; medians of three, `hpa_tick` at 335–336 ns): `compute_biochem_flux` 149 ns (six
  rasayan calls), `apply_biochem_flux` 86 ns, `cortisol_kinetic` 48 ns, `melatonin_kinetic` 33 ns.
- **bridge** (M7 part 1) — `src/bridge.cyr`, the port of `bridge.rs`:
  - the 30 single-state functions bhava consumes (`msk_serotonin_mood_effect` … `msk_seasonal_serotonin_modifier`),
    each transcribed in the source's order; `msk_eeg_dominant_band` returns the band's value;
  - `MskBrainMoodEffect` (28 f64s) with its serde codecs and Debug, and `msk_brain_mood_modifiers(state, out)`, which
    fills one from a BrainState (ADR 002 row 23);
  - BrainMoodEffect's field names are generated (`src/bridge_data.cyr`).
- **The bridge rows** — 792 golden rows, all ok (B 715, A 74, T 3): each function over its state's edges (NaN, ±inf,
  −0, subnormal, the clamps' bounds one ulp either side, a stage outside the enum), `brain_mood_modifiers` over 10
  brain states, bhava's call shape as three sessions (frames at 60 per second for a minute; an hour at 1 s with a
  threat and a drug; Rust's dt-independence scenario), and BrainMoodEffect's JSON, Debug and 48 documents. The model
  checks each function's body and brain_mood_modifiers' literal against bridge.rs before writing a row.
- **`tests/bridge.tcyr`** (29 assertions) — bridge.rs's 15 tests and the integration bridge test. Added: the composite
  against its functions, Debug, a refused document, refused writers. **`tests/brain.tcyr`** gains brain.rs's
  `test_outputs_independent_of_tick_rate` (181 assertions), the last brain test, so brain and bridge are both marked
  ported: the ledger reads 318 of 325, the 7 left biochemistry's.
- **Fuzz:** BrainMoodEffect's reader joins the brain readers (1,084 reads of 50,000 inputs for the seven).
- **Surface parity:** bridge is ported, 35 of 35 items.
- **Benchmarks** — Rust's `brain_mood_modifiers` twin, median of three at a load of 2.1–2.9 (the `hpa_tick` control
  at 335–341 ns): 221 ns against 18.13 ns (12.2×), about 40 calls where Rust inlines them all.
- **The reference sessions** (M6 part 3d; plan §6.2) — 6 golden rows, class T, all ok at 0 ulp over about 167,000
  model steps, each a digest of 22 values at every snapshot and the whole brain at its end:
  - a day and night at the consumer's defaults: awake from 07:00 for 16 h, asleep for 8, at 60 s ticks sub-stepped to
    1 s (86,400 steps), hourly snapshots;
  - three days of rumination and threat, then three of recovery; an infection over two days; the 21-day SSRI course
    of a daily sertraline dose; an amphetamine dose over 12 h and its week-long washout (60 s sub-steps);
  - Rust's dt-independence scenario at 16 ms for 600 s (37,500 steps), completing 16 ms to 600 s.
  The rows gain a `snap` op; gen.py now takes 48 s for the corpus.
- **P5, BrainState's half** — `scripts/probes/p5_soak.cyr` runs Rust's bench brain with the pharmacology bench's
  three drugs for 10⁶ ticks of 16 ms on an allocator that refuses everything, after a 10⁴-tick warm-up: every tick
  Ok, 0 allocations attempted, 0 bytes of heap growth, every buffer's capacity unchanged, the three drugs active
  throughout (D8). `run.sh` gates both halves.
- **brain, BrainState's serde and Debug** (M6 part 3c) — in `src/brain.cyr`:
  - `msk_brain_state_to_json(_a)`: serde_json's text, each field's own under its name in declaration order (the
    pharmacology's absorption cache skipped, as its serde skips it);
  - `msk_brain_state_from_json(_a)`: the first seven fields required, the other 21 their type's Default when absent
    (a 1.2 save without `modulation`, a save without `max_step_seconds`, one of the seven required fields only), by
    name or as a sequence of 7 to 28 entries, unknown keys ignored, each field by its own type's rules; *out
    untouched on a refusal;
  - `msk_brain_state_debug`: every field's Debug nested. Circuit and CouplingParams gain depth-taking writers
    (`_msk_circuit_dbg`, `_msk_coupling_params_dbg`) behind their unchanged public ones.
- **The serde rows** — 72 golden rows, all ok: 7 states' JSON and Debug (escaped names, NaN and inf written as
  `null`, drugs with their absorption cache in Debug), 52 documents read (20 refused: a missing required field,
  sequences of 6 and 29, wrong types, a nested refusal, a duplicate key), and 6 runs that write the brain and read it
  back mid-run and tick on (class T).
- **`tests/brain.tcyr`** (179 assertions, 19 new) — brain.rs's `test_serde_roundtrip`,
  `test_loads_state_saved_before_modulation_field` (the save edited as text) and
  `test_non_finite_dt_rejected_without_side_effects`, and the integration round trip. Added: write, read, write gives
  the same text and both copies tick on identically; Debug's nesting; a refused document; both writers refused.
- **Fuzz:** BrainState's reader, 377 of 50,000 inputs read, each ticked and dropped (the seeds: the default and test
  brains' saves cut after their seven required fields).
- **Surface parity:** brain is ported, 51 of 51 items. The ledger reads 301 of 325; the two tests that call the
  M7 bridge remain.
- **Benchmarks** (no Rust twins), medians of three at a load of 2.4–3.6 (the `hpa_tick` control at 339–341 ns):
  the drugged bench brain (8,160 bytes, 356 numbers) written as JSON in 347 µs and read back in 353 µs, about 1 µs
  a number either way, as the spiking network's documents.
- **brain, BrainState's tick** (M6 part 3b) — `msk_brain_state_tick` in `src/brain.cyr`:
  - the step transcribed in the source's causal order: the last step's modulation and drug effects removed, then
    the circadian clock, circadian → HPA, sleep → transmitters, the locus coeruleus (gated by the sleep stage) and
    raphe, pharmacology, the brain-level modulation, the transmitters' tick and the RPE its phasic decay delivers,
    testosterone → amygdala, the region, amygdala → HPA, DMN → HPA and cytokine → HPA couplings, the HPA tick, the
    microbiome's microglial dampening, inflammation and gut-brain, the basal ganglia and cerebellum couplings, the
    region ticks with TD learning, the opponent process, the ACC and insula, the autonomic coupling and tick,
    interoception, arousal → circuit, sleep and the EEG;
  - `remove_modulation` / `apply_modulation` on the AppliedModulation record, so modifiers never compound per step;
  - sub-stepping: a dt longer than `max_step_seconds` splits into ceil(dt / max_step) equal steps, capped at
    1,209,600 (the saturating cast, ADR 002 row 15); the two TRACE events;
  - the EEG's sleep-stage targets are generated (`src/brain_data.cyr`); a stage that is no SleepStage targets
    0.0 (ADR 002 row 9).
- **The tick rows** — 217 golden rows, class T, all ok at 0 ulp: 20 states (every stage and one outside the enum,
  drugs, stress, inflammation, hormones, NaN fields, a modulation record set by hand) × 9 dts including the
  refusals; the sub-step split at max_step and one ulp past it, sub-stepping off (0, −1, NaN, inf), fractional
  max_steps and a huge dt; the Rust tests' runs of up to an hour (3,600 one-second steps); and the dt-independence
  scenario (rumination, infection, threat, methylphenidate) over 600 s at 0.1, 1, 60 and 600 s steps.
- **`tests/brain.tcyr`** (160 assertions, 76 new) — brain.rs's 16 tick tests (the day-long and 21-day SSRI runs
  among them) and tests/integration.rs's 11 BrainState tests, as written. Added: each refused dt leaves every word of
  the brain unchanged, and the TRACE events' text. Still to come: the four serde tests (part 3c), and
  `test_outputs_independent_of_tick_rate` and the integration bridge test, which call `bridge::brain_mood_modifiers`
  (M7).
- **Surface parity:** counted now, brain has 48 of 51 items (missing: its serde and Debug writers). The ledger reads
  297 of 325.
- **Benchmarks** — Rust's five BrainState twins, medians of three at a load of 2.5–3.3 (the `hpa_tick` control at
  335–339 ns): `brain_state_tick` 9.94 µs against 534 ns (18.6×), `brain_state_tick_with_drugs` 12.66 µs against
  786 ns (16.1×), `brain_state_tick_inplace` 6.42 µs against 458 ns (14.0×), `brain_state_tick_with_drugs_inplace`
  8.71 µs against 652 ns (13.4×) and `brain_state_tick_60s_substepped` 390 µs against 27.0 µs (14.4×). A 16 ms
  step makes 79 correctly rounded `exp` calls with 31 distinct arguments, about 3.6 µs of its 6.4 µs.
- **Tooling:** gen.py's model takes 200 µs a step (from 3.9 ms): NeurotransmitterProfile's field list is cached
  (each split and join re-read the Rust source), and the transmitters' `exp` goes through the memo. The whole corpus
  now generates in 17 s instead of 60. Every other row is unchanged (`gen.py --check`).
- **brain, BrainState's struct and small methods** (M6 part 3a) — in `src/brain.cyr`:
  - `MskBrainState`: Rust's 28 fields as nested states by value, in declaration order (2,760 bytes; each offset
    checked against the sizes at compile time). A field reads and writes as `p.sleep.stage`, and
    `msk_brain_state_<field>(p)` gives a field's address to pass to its module's functions (ADR 002 row 22);
  - `msk_brain_state_default(_a)`, the derive's Default, and `msk_brain_state_clone` / `msk_brain_state_drop`
    (D8). Default and Clone return Err(MSK_ERR_OUT_OF_MEMORY) with their destination untouched when an allocation
    is refused;
  - `msk_brain_state_wake_up` (sleep's wake_up, then the CAR's anchor, only while asleep), `fall_asleep`,
    `administer_drug` (the profile taken over), `arousal` and `stress`.
- **The BrainState rows** — 57 golden rows, all ok: the Default whole (313 values, class A), and 56 states built by
  the small methods and word sets, each with its arousal and stress (class B): the three Rust tests that need no
  tick, every stage and two outside the enum, Rust's test and bench circuits, its bench's two drugs, doses outside
  0–1, a refused synapse, and 30 seeded states. A state's row form is every field in order, each read through its
  accessor (the pharmacology as its reader rows write it).
- **`tests/brain.tcyr`** (84 assertions, 23 new) — brain.rs's `test_default_creates_valid_state`,
  `test_arousal_drops_during_sleep` and `test_wake_up_anchors_car`. Added: the accessors' offsets and nested stores
  two levels down, a deep Clone (separate buffers, the original kept), a double drop, Default and Clone refused by
  the allocator, and wake_up / fall_asleep's guards (an outside stage wakes).
- **Surface parity:** BrainState carries its name; counted now, brain has 47 of 51 items (missing: `tick`, and its
  serde and Debug writers). The ledger reads 270 of 325.
- **Benchmarks** (no Rust twins), medians of three at a load of 2.4–3.8 (the `hpa_tick` control at 337–342 ns):
  a BrainState's clone and drop, Rust's test brain 3.31 µs and with its bench's two drugs 3.96 µs. Each copies
  about 5.6 KB (the state, the 1,544-byte absorption cache, the pharmacology's staging copy) and makes 5–9
  allocations that the drop frees; Rust's `brain_state_tick` twins (part 3b) pay one each iteration.
- **brain, the leaf types** (M6 part 2) — `src/brain.cyr`, the first part of `brain.rs`'s port:
  - `MskAppliedModulation` (the tick's record of the modulation it layered on the profile), `MskSexHormoneState`,
    `MskInteroceptiveState`, `MskAgeProfile`, `MskTdLearner` and `MskOpponentProcess`, with their Defaults, serde
    codecs and Debug. AppliedModulation's fields are private in Rust and ordinary fields here (ADR 002 row 21); its
    `serotonin_baseline_offset` reads as 0.0 when absent, by name or from a 3-entry sequence;
  - their methods, each transcribed in the source's operation order: `update_from_autonomic` and
    `anxiety_contribution`; `pfc_maturation`, `dopamine_capacity` and `deep_sleep_capacity`; `update` (with Rust's
    TRACE event) and `td_error`; and the opponent process's `tick`, `trigger` and `net_hedonic`.
    `update_from_autonomic` and the opponent `tick` check no `dt` and return nothing, as in Rust;
  - the private helpers BrainState's tick calls, `_msk_brain_scale_odds` and `_msk_brain_lc_resting_tonic`; a stage
    that is no SleepStage takes the `_` arm, 0.0 (ADR 002 row 9);
  - the field names, the Defaults and the LC's sleep-stage arms are generated (`src/brain_data.cyr`).
- **The brain rows** — 3,798 golden rows, all ok on ELF (C 1,921, B 1,590, A 272, T 15; `tests/golden/brain.tsv`):
  - every method over its inputs' edges (NaN, ±inf, −0, subnormal, every `dt` edge; ages either side of 18, 20, 40
    and 60; the anxiety clamp at an error of 2/3 and one ulp either side);
  - runs as class T: interoceptive learning at 1 s, 16 ms and 60 s, TD updates to both clamps, and the opponent
    process's tolerance over 20 triggers;
  - the six types' JSON, Debug and 136 documents;
  - `scale_odds` over 300 level and factor pairs, and `lc_resting_tonic` over every stage and five integers outside
    the enum.
- **`tests/brain.tcyr`** (61 assertions) — brain.rs's `test_scale_odds` and tests/integration.rs's five leaf-type
  tests (two on AgeProfile's curves, three serde round trips). Added: the Defaults, each method's limits, a stage
  outside the enum, bit-exact round trips with a save from before `serotonin_baseline_offset`, Debug's two forms,
  refused writers, and the TD event's text.
- **Fuzz:** the six readers, 975 of 50,000 inputs read, every value finite.
- **Surface parity:** the six types carry their names. brain stays scheduled until BrainState lands; counted now, 41
  of its 51 items are present, and the 10 missing are all BrainState's. The ledger reads 267 of 325.
- **Benchmarks** (no Rust twins: Rust benches brain.rs only through BrainState's tick), medians of three at a load of 2.4–4.9 (the `hpa_tick`
  control at 336–358 ns): `update_from_autonomic` at dt 1 s 114 ns and the opponent process's `tick` 122 ns (two
  correctly rounded `exp` calls each), `pfc_maturation` 61 ns (one).
- **Tooling:** gen.py's plain-state model takes per-field serde defaults (`PLAIN_SERDE`) and private fields, a
  reading that takes an `exp` is class C, and the brain model reads every statement it transcribes from the source
  text (`BR_TEXTS`) before it writes a row.
- **coupling** (M6 part 1) — `src/coupling.cyr`, the port of `coupling.rs`:
  - `MskCircuitGainParams`, `MskRegionCouplingParams` and `MskCouplingParams` (the last nesting both), with their
    Defaults, serde codecs and Debug. CouplingParams' `max_step_seconds` reads as 1.0 when absent (saves from before
    1.2), through `default_max_step_seconds()`'s literal;
  - `msk_sleep_neurotransmitter_targets(stage, out)`: the five targets through an out-pointer, the spec's one public
    tuple return (ADR 002 row 20); a stage that is no SleepStage takes the `_` arm, five 0.0 (row 9);
  - the fifteen couplings, each transcribed in the source's operation order: sleep → transmitters, circadian → HPA,
    DMN → HPA, `compute_circuit_gain` and the arousal → circuit tick, the composite arousal and stress, and the PFC
    (with and without maturation), amygdala, hippocampus, amygdala → HPA, basal ganglia and cerebellum couplings.
    `powi(2)` is `x * x`. Each emits Rust's TRACE event; the arousal coupling takes its gain and emits its event
    before the circuit's tick checks dt, as in Rust;
  - the field names, Defaults and stage targets are generated (`src/coupling_data.cyr`).
- **The coupling rows** — 15,555 golden rows, all ok on ELF (C 12,899, B 2,532, A 106, T 18;
  `tests/golden/coupling.tsv`):
  - every function over its inputs' edges (NaN, ±inf, −0, subnormal and refused `dt`; rumination one ulp past the
    threshold; the targets of every stage and of two integers outside the enum);
  - repeated steps as class T: the Rust tests' loops and longer runs at 1 s and 16 ms;
  - the arousal coupling through circuit op streams (Rust's test circuit and its bench circuit for 300 steps);
  - the three structs' JSON, Debug and 77 documents.

  The single-step grids are deterministic samples of each function's product of edge values, capped at 2,000 rows
  per function (the full products would have been 53,731 rows). The model checks coupling.rs's 20 tests'
  assertions at f64.
- **`tests/coupling.tcyr`** (51 assertions) — coupling.rs's 20 tests. Added: a stage outside the enum, refused `dt`
  leaving every state's bits unchanged, the sleep coupling moving its five baselines only, round trips (bit-exact,
  and a 1.1 save without max_step_seconds), refused writers, and the events' text.
- **Fuzz:** the three parameter readers, 1,028 of 50,000 inputs read, every value finite.
- **Surface parity:** coupling is ported, 30 of 30 items; the ledger reads 260 of 325.
- **Benchmarks** — Rust's two composite twins, medians of three (the `hpa_tick` control at 336–340 ns):
  `composite_arousal` 46 ns against Rust's 2.98 ns (15.4×) and `composite_stress` 17 ns against 1.13 ns (15.0×).
  Both are a few flops that Rust inlines; here they are calls (eight and two, ~3 ns each). The five region couplings
  at dt 1 s (no twin): 655 ns, of which six correctly rounded `exp` calls are ~300 ns.
- **Tooling:** gen.py's coupling model reads every transcribed statement from the source text before it writes a row,
  and the circuit runner gains the `arousal` op. `cp_grid` samples a large product deterministically.
- **spiking, the network's serde and Debug** (M5b part 2, completing M5) — in `src/spiking.cyr`:
  - **`msk_spiking_network_to_json(_a)`** writes serde_json's text of 1.3.0's SpikingNetwork: its keys in its order,
    `spiked` skipped, D1's f64 text, and the spike heap as its backing array, which is 1.3.0's (D9). The one f64
    clock (D13) is written as both `clock_ms` and `time_ms`, so a 1.x reader resumes at the full clock.
  - **`msk_spiking_network_from_json(_a)`** reads by serde's derive rules:
    - the vectors up to `inputs`, and `time_ms`, are required; `external`, `in_flight` and `clock_ms` default; `stdp`
      is none when absent or `null`; unknown keys, `spiked` among them, are ignored; an array is the 10-entry
      sequence form;
    - the vectors keep their lengths (the tick brings them into step);
    - the in-flight spikes are pushed one by one, as serde's BinaryHeap reader does, so any order reads as a heap;
    - **the clock is 1.3.0's own resync rule**, applied at read: `clock_ms` (default 0.0) when its f32 rounding equals
      `time_ms`'s, else `time_ms`. A document the port wrote reads back exactly, a 1.x save resumes at its f64 clock,
      and a save whose f32 mirror was edited (a reset) resumes at the mirror, as 1.3.0's next tick would. This refines
      D13's "`clock_ms` wins when present", which would lose such a reset (ADR 002 row 5).
  - **`msk_spiking_network_debug`** writes Rust's derived `{:?}` / `{:#?}`: every field, `spiked` included, the
    heap's SpikeEvents, and the clock under both names.
- **The network's serde rows** — 86 more spiking rows, all ok (spiking now 5,210):
  - `to_json` and `debug` of nine networks (class A): empty, in flight, NaN, ±inf, −0 and the 20-neuron driven one;
  - nine runs that write the network out and read it back mid-run (class T): Rust's three serde tests, and reloads
    the model asserts change nothing against the same run without them, plus the refusals of an +inf arrival and a
    NaN clock (serde_json writes `null`);
  - 59 documents read and ticked once (class T): the port's own; 1.x ones with the f32 mirror equal, edited and
    absent (`-0.0` and `1e-50` give +0.0, as 1.3.0's default clock does), and at the f32 overflow edge; the
    defaults; both forms; a heap rebuilt from an unordered array; mismatched lengths; unknown keys; 28 refusals.

  Swapping the reader's clock rule for "`clock_ms` wins when present" fails 5 of them.
- **`tests/spiking.tcyr`** (142 assertions, 28 new) — spiking.rs's three serde tests (`in_flight_spikes_survive_serde`,
  `external_inputs_survive_serde`, `serde_roundtrip`), so all 32 of its tests are ported. Added: the clock through
  serde (a byte-identical rewrite, the mirror kept or reset, Debug's tail), and refused allocations (the writers, and
  the reader refused at each of its seven buffers in turn).
- **Probe P5, the network half** (`scripts/probes/p5_soak.cyr`, in the gates) — Rust's active bench network soaked
  for 10⁶ ticks after a 10⁴-tick warm-up, on an allocator that refuses everything: every tick Ok, 0 allocations
  attempted, 0 bytes of global-heap growth, every capacity unchanged (D8). 1,100,678 spikes, 120 in flight at most,
  9.1 µs a tick. M6 adds BrainState's half.
- **Fuzz:** the network reader joins the spiking readers. Each accepted network holds variants, presence words 0 or 1,
  a finite clock and a valid heap, and then ticks Ok with its buffers in step: 389 of 50,000 inputs read and ticked.
- **Surface parity:** spiking is ported, 53 of 53 items. The tagged `SpikingNeuron` and its two variants are MAPPED
  to `MskSpikingNeuron`, `MskSpikingNeuronKind` and the constructors. The check now tells a mapped function from an
  enum member.
- **Benchmarks** (no Rust twins), medians of three (the `hpa_tick` control at 331–337 ns): Rust's active
  100-neuron network written as JSON 1.967 ms and read back 1.487 ms (the tree, seven buffers, the heap rebuilt by
  pushes). The tick twins are unchanged (5,337 and 8,915 ns this run, within noise of part 1's figures).
- **Tooling:** gen.py models the network's writer, reader and Debug, and the harness gains the `json`, `debug` and
  `reload` ops and the `from_json` rows. The name lists of SpikingNetwork and SpikeEvent are generated.
- **spiking, the network** (M5b part 1) — `src/spike_heap.cyr` and the network in `src/spiking.cyr`:
  - **The spike heap** (D9): std's `BinaryHeap` push and pop (`sift_up`, `sift_down_to_bottom`) transcribed on
    SpikeEvent's order, the earliest arrival (`total_cmp`) then the lower synapse, on an owned buffer that grows by
    doubling. Its backing array is 1.x's, so part 2's in-flight JSON will be too (UPSTREAM ledger L5, until the
    stdlib heap proposal ships).
  - **`MskSpikingNetwork`**: `new` / `default`, `add_neuron`, `add_synapse` with InvalidCircuit and its reason,
    `set_input` / `set_inputs` / `input` / `clear_inputs` (refusals named as Rust names them), `spikes_in_flight`,
    `last_spikes` as a (pointer, count) view, `clone`, `drop`, and `tick`.
  - **The tick, transcribed:** the per-neuron buffers brought into step, every spike due by `now + 1e-9` delivered
    in heap order, each neuron's step, new spikes queued at `now + max(delay, 0)`, then STDP on arrival time. It
    emits Rust's TRACE event.
  - **The clock is one public f64 `time_ms`** (D13; ADR 002 row 5).
  - **Rust's public fields** have Cyrius forms: `push_neuron` and `push_synapse` for the public vectors, `neuron` and
    `synapse` accessors, and `set_stdp` for the `Option` (ADR 002 row 19).
  - **No allocation in a steady tick (D8):** the tick reserves first, so a refused growth is Err(OutOfMemory) with
    the network unchanged.
  - **The STDP pass** skips a synapse unless exactly one of its neurons spiked at `now`. It reads that from the
    tick's spiked flags, comparing every spike time only when the clock stood still or is NaN, which is exact.
    Measured old against new in one quiet process: the pass over 300 synapses 6.14 → 2.96 µs, and the driven
    network's tick 10.6–11.5 → 8.5–9.0 µs, every row unchanged.
- **The network rows** — 55 more spiking rows, all ok (spiking now 5,124: C 3,176, B 1,736, A 138, T 74): the
  refusals' reason texts (class A), and 36 networks built and run from op streams (class T, the full state bit for
  bit, the heap's array in index order and a digest of every tick's spike indices).
  - **What they cover:** every Rust test's network; both Rust bench networks for 10⁴ ticks (idle, and driven at
    ~1.1 spikes a tick); delivery at the 1e-9 tolerance; negative, NaN, −0 and +inf delays; heap ties; NaN and +inf
    clocks; `dt` 0; STDP's window edges; a clock that stands still under STDP; directly pushed neurons and synapses.
  - **Model check:** the model checks the network tests' and the integration run's assertions at f64 (17 of 17).
- **`tests/spiking.tcyr`** (114 assertions, 66 new) — the network's 16 Rust tests that need no serde, and
  tests/integration.rs's standalone network and STDP / BCM round trips. Added beyond them: clones and drops, 8,000
  steady ticks on a refusing allocator, refused growth, and the events' text.
- **Fuzz:** `set_inputs` and `set_input`, the input's words as currents: 3,504 accepted of 50,000 inputs, the
  refusals leaving the currents unchanged.
- **Tooling:** the parity harness replays the network rows' op streams through the public API, and gen.py models the
  heap (P3's transcription) and the network, checking SpikingNetwork's fields, serde attributes and the tick's
  literals against the Rust text before it writes a row.
- **Benchmarks** — Rust's two network twins, medians of three (the `hpa_tick` control at 332–342 ns):
  `spiking_network_100n_300syn_tick_0_5ms` 5,402 ns against Rust's 350.39 ns (15.4×), and
  `spiking_network_100n_active_tick_0_5ms` 8,993 ns against 850.04 ns (10.6×). The quiet network's tick is mostly its
  100 neuron steps (60 Izhikevich at ~37 ns, 40 LIF at ~61 ns: ~4.7 µs).
- **spiking, the neurons and rules** (M5a) — `src/spiking.cyr`, the first part of the port of `spiking.rs`:
  - `MskIzhikevichNeuron`, with the four presets (`regular_spiking`, `fast_spiking`, `chattering`,
    `intrinsically_bursting`) and `tick`. The tick's forward-Euler sub-steps of at most 0.5 ms are transcribed: the
    single-step fast path up to 0.5 ms, the whole-step count from Rust's saturating `as u64` (ADR 002 row 15), then
    the remainder. A `dt` that is not finite and above 0 does nothing;
  - `MskLifNeuron` (`default_params`, `tick`): the exact membrane solution with τm floored at `f32::EPSILON` (a NaN
    τm too), and the refractory split. A 1.x save without the two refractory fields reads with their defaults;
  - `MskSpikingNeuron`, the data-carrying enum as a tagged struct (a kind plus both payloads, ADR 002 row 10), with
    `name`, the `izhikevich` and `lif` constructors, and `tick`;
  - `MskSpikingSynapse`, `MskStdpRule` (its Default; the learning runs in the M5b network) and `MskBcmRule` (Default,
    `update_threshold` solved exactly, `weight_change`);
  - serde codecs and Debug for all six types; SpikingNeuron's JSON is externally tagged (`{"Izhikevich":{…}}`).

  The field and variant names, the presets and the Defaults are generated into `src/spiking_data.cyr`.
- **The spiking rows** — 5,069 golden rows, all ok:
  - **C 3,176 at 0 ulp:** LIF's tick over the refractory boundaries and the τ floor, and BCM's `update_threshold`,
    the `exp` by MPFR;
  - **B 1,736:** the Euler step, and Izhikevich's tick across the fast path and the sub-step counts, with the steps
    taken; BCM's `weight_change`;
  - **A 119:** the presets, Defaults, documents and Debug text;
  - **T 38, firing runs:** each preset at five inputs, LIF at six, and every Rust test's run.
- **`tests/spiking.tcyr`** (48 assertions) — the neurons' and rules' 13 Rust tests, plus the tagged neuron, bit-exact
  round trips and refused allocations.
- **Benchmarks** (no Rust twins: Rust benches spiking only as the M5b network), medians of three quiet runs: an
  Izhikevich tick at 0.5 ms 36 ns, at 16 ms (32 sub-steps) 732 ns, and a LIF tick at 0.5 ms 59 ns. The same quiet
  runs re-measured the twins recorded under load: `neurotransmitter_tick_all` 774 ns (11.5×),
  `receptor_map_tick_occupied` 667 ns (10.4×), `pharmacology_tick_3drugs` 3,897 ns (14.4×),
  `pharmacology_tick_idle` 212 ns (10.2×), `circuit_tick_4pop_5syn` 1,158 ns (12.2×) and
  `circuit_tick_32pop_64syn_inplace` 2,983 ns (18.0×). No code changed; the earlier figures were taken at load.
- **Fuzz:** the six spiking readers, 1,601 reads of 50,000 inputs.
- **Tooling:** the parity harness's three largest buffers moved to the heap, below the compiler's static-data limit.
- **circuit** (M4 part 4) — `src/circuit.cyr`, the port of `circuit.rs`, which closes M4:
  - `MskNeuralPopulation` (`new`, `tick`, the crate-private `tick_unchecked`, `activation`, `drop`, `clone`), owning its
    UTF-8 name; a τ that is not above 0 (τ ≤ 0 or NaN) follows its target at once, as in Rust;
  - `MskSynapse`, and `MskCircuit` (`new` / `default`, `add_population`, which takes the population over as Rust's
    move does, `add_synapse` with InvalidCircuit and its reason, `tick`, `tick_with_gain`, `apply_hebbian` with
    Dale's principle, `drop`, `clone`), its populations and synapses in src/owned.cyr's buffers;
  - the private `propagate`, transcribed: the inputs from every synapse in order (pre-step rates), then each
    population's step. Up to 32 populations go through a stack buffer. Past that, a scratch buffer that grows only
    with the population count replaces Rust's per-tick heap vector, so a steady tick allocates nothing (ADR 002 row
    18);
  - serde codecs and Debug for all three types, and the five events.

  The field names are generated into `src/circuit_data.cyr`.
- **The circuit rows** — 2,811 golden rows, all ok. Classes: C 2,640 at 0 ulp (the population step over 24 states
  × 10 inputs × 11 `dt`, τ ≤ 0, NaN, +inf and subnormal among them), A 125, B 24, T 22.
  - **Scenarios (class T):** every Rust test's circuit, both Rust benches' circuits for one tick and for 60 s at
    60 fps, the 33- and 40-population heap path, Hebbian runs to saturation, gains of 0, −1, NaN and +inf, and
    hand-built synapses out of range.
  - **Model check:** the model checks the 16 tests' assertions at f64.
- **`tests/circuit.tcyr`** (66 assertions) — circuit.rs's 16 tests and tests/integration.rs's Circuit round trip,
  plus the move, deep clones and drops, negative indices, a name that is not UTF-8, no allocation in 100 steady ticks
  of a 40-population circuit, bit-exact round trips, refused allocations, and the events' text with
  InvalidCircuit's reason.
- **Benchmarks** — the M4 twins, medians of three: `circuit_tick_4pop_5syn` 1,207 ns against Rust's 95.22 ns
  (12.7×; clone, tick and drop) and `circuit_tick_32pop_64syn_inplace` 3,120 ns against 166.16 ns (18.8×; 32
  correctly rounded `exp` calls, 31 on one argument).
- **Tooling:** the parity harness builds circuits from the rows' op streams and drops each one after its row.
- **dmn and eeg** (M4 part 3) — `src/dmn.cyr` and `src/eeg.cyr`, the ports of `dmn.rs` and `eeg.rs`:
  - `MskDmnState` with `default`, `engage_task`, `rest`, `meditate`, `update_rumination` (the rumination spiral for
    negative valence and a DMN above 0.5), `tick` (the meditation depth's 5-minute fade, applied only to a nonzero
    depth, as Rust's `!= 0.0` reads) and `self_referential`;
  - `MskEegBand` (Delta … Gamma) with its name, serde codecs and Debug, and `MskEegState` with `default`,
    `tick_toward` a target state, `dominant_band` and `total_power`. `dominant_band` follows Rust's `Iterator::max_by`
    with `partial_cmp`: on a tie, or a comparison with NaN, the later band wins;
  - serde codecs and Debug for both states, and the four events.

  The names and Defaults are generated into `src/dmn_data.cyr` and `src/eeg_data.cyr`.
- **The rows** — 2,606 golden rows, all ok: dmn 2,000 (C 1,370 at 0 ulp, B 575, A 45, T 10), eeg 606 (C 450, A 120,
  B 32, T 4). The branch points are tested on both sides: `update_rumination`'s valence at ±0 and DMN at 0.5 ±1 ulp,
  and `tick` at depths of −0 and NaN. `dominant_band` is tested on ties, NaN in each position, and all NaN. The
  scenarios (class T) are every Rust test's run. The model checks the 13 tests' assertions at f64.
- **Tests** — `tests/dmn.tcyr` (32 assertions) and `tests/eeg.tcyr` (19): dmn.rs's 9 tests, tests/integration.rs's
  DmnState round trip, and eeg.rs's 4, plus the branch points, refused `dt`, refused allocations and the events'
  text.
- **Benchmarks** (no Rust twins), medians of three runs: a DMN step at 1 s (`meditate` then `tick`) 96 ns, an EEG
  `tick_toward` at 60 fps 89 ns (one `exp` each).
- **Tooling:** the plain-state row helper (`region_rows`) serves any module now, readings may return an enum value,
  and `plain_data` writes enum name lists. In the harness, a multi-argument call takes up to eight arguments (eeg's
  `tick_toward` passes a whole target state).
- **regions, part 2** (M4 part 2) — the other five region states, which completes `regions.rs` (99 of 99 public
  items, its 30 tests):
  - `MskRewardCircuitState` (`reward_cue`, `receive_reward`, `wanting`, `is_craving`);
  - `MskLocusCoeruleusState` (`tick_toward` an explicit resting tonic rate, with `tick` toward the waking
    `MSK_REGIONS_LOCUS_COERULEUS_STATE_WAKE_RESTING_TONIC`, `fire_phasic`, `shift_tonic`, `ne_output`);
  - `MskRapheState` (`tick_with_autoreceptor`, which carries the 5-HT1A feedback, with `tick` at full availability,
    and `serotonin_synthesis_modifier`);
  - `MskAccState` (`signal_conflict`, `signal_error`, `control_demand`);
  - `MskInsulaState` (`update_from_body`, whose `dt` is unchecked as in Rust, and `signal_disgust`);
  - serde codecs and Debug for each, and the nine events.
- **The regions rows** — 9,268 more (16,233 in all), all ok: C 6,980 at 0 ulp, B 2,012, A 251, T 25. The
  multi-argument ticks are tested over their arguments' edges: the raphe target's clamp bounds, the availability
  floored at 0, and `update_from_body` at negative and infinite `dt`. `is_craving` is tested at 0.4 ±1 ulp.
- **`tests/regions.tcyr`** (130 assertions) — the reward circuit's 4 Rust tests, plus checks on the four regions that
  have none (`tick` against `tick_toward` and `tick_with_autoreceptor` bit for bit, the SSRI-lag direction, the
  clamps, bit-exact round trips) and the nine events' text.
- **Benchmarks** (no Rust twins), medians of three runs at 60 fps: a LocusCoeruleusState tick 130 ns (two `exp`s),
  a RapheState `tick_with_autoreceptor` 73 ns (one).
- **regions, part 1** (M4 part 1) — `src/regions.cyr`, the first five of `regions.rs`'s ten region states:
  - `MskPfcState` (`exert_control`, `load_working_memory`, `impulse_control`, `available_capacity`),
    `MskAmygdalaState` (`perceive_threat` with habituation, `perceive_stimulus`, `condition_fear`, `extinguish_fear`,
    `threat_response`, `emotional_salience`), `MskHippocampusState` (`encode`, `provide_context`,
    `memory_formation_rate`, `context_quality`), `MskBasalGangliaState` (`initiate_action`, `suppress_action`,
    `receive_reward` with the prediction error and habit, `action_selection`, `is_habitual`) and `MskCerebellumState`
    (`signal_error`, `practice`, `motor_output_quality`, `timing_quality`);
  - each state's `default` and `tick`, transcribed in the source's order through one relaxation helper
    (`_msk_region_relax`), with serde codecs and Debug, and the twelve events.

  The field names and Defaults are generated into `src/regions_data.cyr`. The other five regions follow in part 2.
- **The regions rows** — 6,965 golden rows, all ok: C 2,880 at 0 ulp (every tick), B 3,795, A 259, T 31. Every
  action is tested over the states and its argument's edges, and every reading over the states. The cerebellum's
  consolidation branch is tested at its 0.2 threshold ±1 ulp, and `is_habitual` at 0.6 ±1 ulp. The 31 scenarios
  (class T) are every Rust test's run, each region at 60 fps, and refused steps. The model checks the 26 tests'
  assertions at f64.
- **`tests/regions.tcyr`** (85 assertions) — the 26 Rust tests of these five regions, plus Rust's `min` and `max` on
  NaN, the 0.2 branch, sequence forms, refused allocations, and the twelve events' text.
- **Benchmarks** (no Rust twins), medians of three runs at 60 fps: a PfcState tick 252 ns and an AmygdalaState tick
  239 ns (four `exp`s each), a CerebellumState tick 210 ns (three).
- **Tooling:** `gen.py`'s plain-state helpers now key by type, so one module (regions) can hold several states, and a
  scenario can take any of a state's actions. The parity harness drives every plain state through one dispatcher.
- **inflammation, gut_brain and autonomic** (M3 part 4), which closes M3:
  - `src/inflammation.cyr`: `MskInflammationState` with `default`, `infect`, `tick` and `tryptophan_depletion`. The
    tick runs microglia → cytokines (τ 1 h) → neuroinflammation (τ 2 h) → sickness (τ 2 h), then the microglia's
    return to rest (τ 12 h), in the source's order, with four correctly rounded `exp`s;
  - `src/gut_brain.cyr`: `MskGutBrainState` with `default`, `tick`, `central_serotonin_modifier` and
    `vagal_stress_buffer`;
  - `src/autonomic.cyr`: `MskAutonomicState` with `default`, `tick` (reciprocal inhibition, then HRV) and `balance`,
    whose `f32::EPSILON` guard is 2⁻²³ (ADR 002 row 6);
  - serde codecs (every field required, or the exact sequence form) and Debug for each, and the four events.

  Each state's field names and Default are generated into `src/<module>_data.cyr`.
- **The rows** — 2,322 golden rows, all ok: inflammation 868, gut_brain 720, autonomic 734. Each tick is class C at
  0 ulp. `balance`'s guard is tested at f32::EPSILON ±1 ulp.
  - **Scenarios (class T):** every Rust test's run, among them the 72 h time course: the cytokine peak at 2.7 h, the
    sickness peak at 8.15 h, resolved by 72 h. Also the first 6 h of an infection at steps from 1 s to one 6 h step,
    and the gut-brain and autonomic relaxations from 60 fps up.
  - **Model check:** every Rust test's assertion held on the Python model before the port existed.
- **Tests** — `tests/inflammation.tcyr` (44 assertions), `tests/gut_brain.tcyr` (25) and `tests/autonomic.tcyr`
  (24): the 13 Rust tests, plus refused `dt` with the state untouched, the NaN semantics, 1.x saves and sequence
  forms, refused allocations, and the events' text.
- **Benchmarks** (no Rust twins), medians of three runs: an InflammationState tick at 1 min, 248 ns (four `exp`s);
  a GutBrainState tick at 60 fps, 127 ns (two); an AutonomicState tick at 60 fps, 90 ns (one).
- **Tooling:** `gen.py` models a plain f64 state once (its Default, codecs, documents, scenarios and data file), shared
  by the three modules.
- **sleep** (M3 part 3) — `src/sleep.cyr`, the port of `sleep.rs`:
  - `MskSleepStage` (Wake, NREM1–3, REM) with its name, serde codecs and Debug;
  - `MskSleepState` with `default`, `sleep_pressure`, `is_asleep`, `recovery_multiplier`, `consolidation_rate`,
    `tick_adenosine` (Process S: the rise with τw 18.2 h awake, the decay with τs 4.2 h asleep, the debt and the
    night's total), `fall_asleep`, `wake_up` and `tick_stage_transitions`;
  - the stage transition loop, transcribed: up to 64 transitions a step, the time left after each carried into the
    next stage, and the private `next_transition`, `nrem3_duration` and `rem_duration` with every threshold a strict
    `>` as in the source;
  - serde codecs and Debug. A 1.x save without `post_nrem3` reads it as false, the sequence form reads 6 or 7
    entries, and the cycle count reads as a u32;
  - the TRACE and DEBUG events: the adenosine tick, sleep onset, waking, and each stage transition.

  `cycles_completed` is Rust's u32 in an i64 word. Its increment wraps at 2³² as Rust's release build does (ADR 002
  row 17). A stage value that is no variant is defined (ADR 002 row 9). The names, the Default and the two per-stage
  maps' arms are generated into `src/sleep_data.cyr`.
- **The sleep rows** — 2,271 golden rows, all ok. Classes: B 1,404, C 651 at 0 ulp, A 185, T 31.
  - **Thresholds:** each one at its value and one ulp either side: NREM1's 0.1 h, the 1-min NREM3 threshold, the
    post-NREM3 return's 0.15 h, the opening NREM2's floor and the REM cap.
  - **The 64-transition cap:** the step that makes the 64th transition and the one that would make the 65th, ±1 ulp.
  - **Scenarios (class T):** each Rust test's run, and full nights from 1 s to 8 h steps, each with its transition
    count, the hours in every stage, NREM3's and REM's hours by cycle, and the stage sequence. Also multi-day 16 h /
    8 h schedules, 40 h awake, and refused steps.
  - **Model check:** every Rust test's assertion held on the Python model before the port existed. A night from
    adenosine 0.62 gives N2 55.4%, N3 18.3% and REM 25.0% over five cycles, with NREM3 in the first three only.
- **`tests/sleep.tcyr`** (111 assertions) — sleep.rs's 21 tests and tests/integration.rs's two SleepState tests, the
  transition cap, a stage value that is no variant, the u32 wrap, 1.x saves and sequence forms, a refused allocation,
  and the four events' text.
- **Benchmarks** (no Rust twin: Rust benches sleep only inside the M6 composites), medians of seven runs:
  `tick_adenosine` awake at 1 min, 81 ns; a 1-minute night step (`tick_adenosine` then `tick_stage_transitions`),
  118 ns; one 7.5 h step through 18 stage transitions, 571 ns.
- **Refactor:** the Debug writers' `_msk_dbg_unit_field` and `_msk_dbg_f64_run` moved from `src/pharmacology.cyr` to
  `src/debug.cyr`, now that sleep is their third user.
- **chronobiology** (M3 part 2) — `src/chronobiology.cyr`, the port of `chronobiology.rs`:
  - `MskCircadianState` with `default` (its literal, then the rhythms computed from it), `tick` (the phase wrapped
    into [0, 24), a negative one included), `signal_wake`, `set_photoperiod`, `serotonin_photoperiod_modifier`,
    `set_light` and `alertness`;
  - the private waveforms, transcribed in the source's order:
    - `wrap_24`, whose far-off fallback is Rust's `rem_euclid` on the exact `fmod`;
    - `wrapped_offset`, and `smooth_ramp`'s raised cosine on f64 π (`_MSK_PI` in `src/mathx.cyr`, D12);
    - the melatonin curve and its light factor;
    - the cortisol curve with the CAR pulse;
    - the temperature curve;
  - serde codecs and Debug. A 1.x save without `photoperiod_hours` or `last_wake_phase` reads with the values of their
    default functions, and the sequence form reads 5 to 7 entries;
  - the TRACE and three DEBUG events.

  The field names and the Default's literal are generated into `src/chronobiology_data.cyr`.
- **The chronobiology rows** — 6,281 golden rows, all ok. Classes: C 5,427 at 0 ulp, B 751, A 82, T 21.
  - **Waveforms:** each over 24 h at 1 min with its edges, and the cortisol curve at 288 wake-relative points of a
    23:00 wake.
  - **`wrap_24`:** every range edge and the Rust test's grid.
  - **Extremes (class T):** the Rust tests' maxima, each over 2,400 hours. These are the plan's references: the CAR
    at +62.6% 36 min after waking, the temperature nadir at 04:30 and peak at 18:00, and the melatonin peak at 03:00.
  - **Scenarios (class T):** a day at 1 min tracking each rhythm's extreme, a week, a night in the dark then a wake in
    bright light, and refused steps.
- **`tests/chronobiology.tcyr`** (62 assertions) — chronobiology.rs's 16 tests (on the private waveforms, as Rust's
  are) and tests/integration.rs's CircadianState round trip, the setters' NaN semantics, a 1.x save, refused `dt` with
  the state untouched, a refused allocation, and the four events' text.
- **Benchmarks** (no Rust twin): a CircadianState tick at 1 min, 353 ns at 08:00 and 306 ns at 02:00 in the dark; the
  cortisol curve alone, 173 ns.
- **hpa** (M3 part 1) — `src/hpa.cyr`, the port of `hpa.rs`:
  - `MskHpaKinetics` with `msk_hpa_kinetics_default`, `scale_load_timescales` (Rust's by-value builder, here in place;
    ADR 002 row 3) and `msk_hpa_kinetics_eq` for its derived PartialEq (ADR 002 row 12);
  - `MskHpaState` with `default`, `stress`, `tick`, `is_stressed` and `is_chronic`. The tick is transcribed in the
    source's order: CRH's combined clearance and feedback rate, ACTH and cortisol solved exactly over the step, the
    allostatic load and sensitization. The private `per_second`, `rate` and `decay` keep Rust's edges: a τ ≤ 0 or NaN
    is instant, an infinite τ keeps everything, a non-positive or non-finite `*_days` disables its process;
  - serde codecs and Debug for both. HpaKinetics' container `#[serde(default)]` lets any field be absent and reads a
    sequence of 0 to 10; a 1.x HpaState save without `sensitization` or `kinetics` reads with their defaults, and its
    sequence form reads 6 to 8 entries;
  - the DEBUG and TRACE events.

  The field names and both Defaults are generated into `src/hpa_data.cyr`.
- **The hpa rows** — 1,878 golden rows, all ok: `decay` and `tick` class C at 0 ulp, the rest of the arithmetic class
  B, and 27 scenarios (class T). The scenarios are every Rust test's run plus the plan's references: the 66 min
  cortisol half-life (Weitzman 1971), allostatic load reaching 1.0 in ten days and recovering over thirty (McEwen
  1998), and the acute peak's height and minute. They also cover dt-independence of a stressor's first ten minutes
  from 0.5 ms to 600 s, and refused steps. Every value of every final state matches the model.
- **`tests/hpa.tcyr`** (94 assertions) — hpa.rs's 17 tests and tests/integration.rs's two HPA tests, refused `dt`
  with the state untouched, bit-exact round trips, both sequence forms, a refused allocation, and the two events'
  text.
- **`hpa_tick`** twin: 329 ns against Rust's 29.17 ns (11.3×), the median of three quiet runs.
- **Tooling:** `scripts/surface_parity.py` checks that a public struct's derived PartialEq has its `msk_<t>_eq`.
  `gen.py` reads a struct's serde attributes once for every module, its container's included (`struct_serde`), and
  `_msk_jr_f64_fields_opt` (src/json.cyr) reads a struct of f64 fields whose later ones carry serde's `default`.
- **pharmacology, part 3b** (M2b part 3b) — PharmacologyState's serde and Debug, which completes `pharmacology.rs`:
  - `msk_pharmacology_state_to_json(_a)` writes the receptors, the active drugs, the applied ledger and the PAM
    multiplier; the 1.1 snapshot is never written and the cache is skipped, as serde's attributes say;
  - `msk_pharmacology_state_from_json(_a)` reads 2.0's documents and 1.1 saves: `applied` (and its `active` flag)
    and `gaba_pam_cache` default, `clearance_snapshot` (null or absent: none) is kept for the first `remove_effects`,
    and the sequence form reads 2 to 5 entries; the cache starts empty;
  - `msk_pharmacology_state_debug` writes every field by its Rust name, the private ledger, snapshot and cache
    included.

  36 more golden rows (5 documents written, 5 Debug texts, 26 documents read), pharmacology.rs's last two tests
  (`test_legacy_save_mid_drug_restores_clearance`, `test_serde_roundtrip`), and the reader in the fuzz harness.
  pharmacology joins surface parity's (48 of 48) and the Rust-test ledger's ported modules, which closes M2b.
- **pharmacology, part 3a** (M2b part 3a) — PharmacologyState's behaviour:
  - the effect ledger (Rust's private AppliedDrugEffects and PendingEffects, one layout of 12 consecutive offsets and
    12 multipliers, ADR 002 row 13), applied and removed exactly, so drug effects never compound per tick;
  - `MskPharmacologyState` with `default`, `administer` (the profile taken over), `gaba_pam_multiplier`,
    `remove_effects` (a 1.1 snapshot taken first, restoring drug-free clearance mid-drug), `drop` and a deep `clone`;
  - `tick`: the PK step with each profile's cached absorption, the eliminated drugs dropped, repeat doses grouped by
    name, every mechanism, reuptake blockade with its 30% floor, indirect agonism, withdrawal and rebound, receptor
    adaptation; it allocates nothing;
  - the DEBUG and TRACE events.
- **The scenario rows** — 38 rows (class T), each a course from a default state replayed whole: receptor.rs's tests'
  courses, every mechanism, repeat doses, the 1.1 snapshot, and single ticks over the time steps' edges. Every value
  of every final state matches the model.
- **`tests/pharmacology.tcyr`** (126 assertions) — pharmacology.rs's 17 tests on the state, a thousand ticks shown to
  allocate nothing, refused allocations, a deep clone, and the two events' text.
- **`pharmacology_tick_3drugs` and `pharmacology_tick_idle`** twins: 4,419 ns and 219 ns against Rust's 271.47 and
  20.82 ns (16.3× and 10.5×).
- **pharmacology, part 2** (M2b part 2) — DrugProfile and ActiveDrug, the first owned types:
  - `MskDrugProfile`: a name and two binding lists in owned buffers, with `msk_drug_profile_new(_a)`, the two adders,
    accessors, `_drop` and a deep `_clone`. A name that is not UTF-8 is refused (a Rust String is UTF-8);
  - the six presets (`msk_drug_profile_ssri_fluoxetine` and the rest), generated from the source's constructors;
  - `MskActiveDrug`: `new`, which takes over its profile as Rust's move does, the PK step, `is_negligible`, the two
    occupancies, `_drop` and `_clone`;
  - the private absorption cache as a fixed 32-entry block, so the solve runs once per profile and a tick never
    allocates;
  - serde codecs and Debug for both types. A 1.x profile without `transporter_bindings` reads with an empty list.
- **`src/owned.cyr`** — the memory under every owned type (D8): `msk_freelist_alloc()`, the freelist as an Allocator,
  and the growable buffers that stand in for `Vec` and `String`. An owned struct keeps the Allocator its buffers came
  from, so a test's refusing allocator reaches every growth path. `freelist` joins `[deps]`.
- **The rows** — 1,279 more pharmacology rows (4,913 in all), all ok: the PK step over every preset's course and the
  degenerate kinds (class C), nine trajectories (class T), the presets, both types' documents and Debug, and the cache
  (hits return the cold solve's bits; a 33rd key clears it; its Debug text).
- **`tests/pharmacology.tcyr`** (80 assertions) — pharmacology.rs's 5 PK and preset tests and tests/integration.rs's
  `test_serde_drug_profile`, with the owned types' move, clone, drop and refused allocations. Both readers join the
  fuzz harness, the cache lookup and the PK step the benches.
- **pharmacology, part 1** (M2b part 1) — `src/pharmacology.cyr`, the start of `pharmacology.rs`:
  - `msk_hill_equation`, the Hill dose-response curve, on the correctly rounded `pow`;
  - `MskDrugMechanism`, and `MskReceptorBinding` and `MskTransporterBinding` with their serde codecs and Debug;
  - the private absorption profile: its four kinds (Bateman, the coincident limit, instant, a ramp for an invalid
    half-life), their relative concentration, and the Newton solve for the absorption rate, transcribed with its
    caps and tests as probe P4 proved it;
  - the private maps from receptor and transporter to transmitter, and `mean_availability`, whose sum folds from
    −0.0 as std's float `Sum` does.
- **`src/pharmacology_data.cyr`** — generated: pharmacology.rs's name lists, and its private `match` maps as tables.
- **The pharmacology rows** — 3,634 golden rows, all ok: `hill_equation` (1,980), the solve with its iteration count
  (326), `Absorption::new` and `relative_concentration` (1,090), all class C at 0 ulp; the enums, bindings, maps and
  Debug text (class A).
- **`tests/pharmacology.tcyr`** (46 assertions) — pharmacology.rs's 5 Hill tests, `test_solve_rate_ratio` and
  `test_pk_degenerate_profiles`; the solve's documented bound (at most 9 steps for x ≤ 0.98, over 10,000 x),
  round trips and refused allocations. The binding readers join the fuzz harness, three part-1 benches the bench file.
- **receptor** (M2a parts 2 and 3) — `src/receptor.cyr`, the port of `receptor.rs`:
  - `MskTransporterType` and `MskReceptorSubtype`, with append-only `MSK_` members, a name, serde and Debug for each;
  - `MskReceptorState` with `new` and `tick`. The tick is transcribed exactly: the occupancy EMA, then each side of
    the baseline solved exactly (`relax`), with a step that crosses the baseline split at the crossing time
    (`time_to_reach`, the module's `ln`);
  - `MskReceptorOccupancies` with its Default, `get`, `add` and the crate-private `net_of`. Its fields are
    ReceptorSubtype's variants in order, so a subtype's value indexes it; gen.py checks that against the source;
  - `MskReceptorMap` (part 3): the Default, `get` / `get_mut` (a pointer into the map), `is_quiescent`, and
    `tick_all` with one shared EMA factor and the quiescent fast path. Its reader takes a 1.x save without the ten
    later receptors, by name or as a sequence of 9 to 19, with their serde defaults;
  - serde codecs and Debug writers for all five types. Unit variants read from `"Name"` or `{"Name":null}`, as
    serde_json reads them.
- **`src/receptor_data.cyr`** — generated: receptor.rs's variant and field name lists, and ReceptorMap::default()'s
  76 values read from its literal and its ten serde default functions (checked to be the same functions). The longer
  name lists would pass lint's 120 columns as string literals, and Cyrius has no literal concatenation, so each is a
  table of the literal's bytes.
- **The receptor rows** — 7,633 golden rows, all ok:
  - the tick over every branch's edges and seeded states, and `relax`, `time_to_reach` and the EMA factor alone, all
    class C at 0 ulp;
  - `ReceptorMap::tick_all` over 6 maps × 6 occupancy sets × 11 time steps, class C at 0 ulp;
  - ten trajectories of 168 to 10,000 ticks (class T) from receptor.rs's test scenarios and the bench's;
  - the enums, the occupancies, the map's Default, `get` and `is_quiescent`, and each type's documents and Debug text
    (class A).
- **`tests/receptor.tcyr`** (110 assertions) — receptor.rs's 19 tests. Also each enum member's name, values outside
  the enums, bit-exact round trips, a 1.x map document, refused allocations and no events. The receptor readers join
  the fuzz harness, and two one-receptor ticks and the map's twin join the benches.
- **`receptor_map_tick_occupied`** twin: 774 ns against Rust's 64.00 ns (12.1×; median of three runs, 719–786 ns).
- **`_msk_jr_unit` and `_msk_name_at`** (`src/json.cyr`) — a unit enum's reader and a name list's lookup, for every
  enum from here on. `json_xcheck.py` runs the reading rule over pravash's 20 recordings of serde_json reading unit
  enums and finds 0 differences.
- **neurotransmitter** (M2a part 1) — `src/neurotransmitter.cyr`, the port of `neurotransmitter.rs`, the first spec
  module:
  - `MskTransmitterState` and `MskNeurotransmitterProfile` (twelve transmitters and the phasic dopamine burst), with
    every method: `at_baseline`, `stimulate`, `tick`, `deviation`, `tick_all`, `fire_dopamine_burst`,
    `inhibition_ratio` (its `f32::EPSILON` guard kept as `_MSK_GUARD_EPSILON` = 2⁻²³, D12), `arousal`,
    `reward_sensitivity`, `plasticity_rate`, and the profile's Default;
  - serde codecs for both types, reading a 1.x save that lacks histamine, endocannabinoid and orexin with their
    serde defaults, in object or sequence form;
  - Debug writers for both types, in `{:?}` and `{:#?}`;
  - the three tracing events.
- **`src/neurotransmitter_data.cyr`** — generated from `NeurotransmitterProfile::default()`'s literal and its serde
  default functions.
- **The neurotransmitter rows** — 2,094 golden rows, all ok: every method over each field's edges and seeded states
  (the ticks class C at 0 ulp), five trajectories of 144 to 3,750 ticks (class T), and the documents and Debug text.
- **`tests/neurotransmitter.tcyr`** (28 assertions) — neurotransmitter.rs's 12 tests, tests/integration.rs's two that
  need only the profile, and the three events' text. The profile's readers join the fuzz harness.
- **`docs/benchmarks-rust-v-cyrius.md`** — the record of every Rust benchmark's twin. First: `neurotransmitter_tick_all`,
  938 ns against Rust's 67.07 ns (14.0×), most of it the 13 correctly rounded `exp` calls.
- **debug** (M1 part 3b) — `src/debug.cyr`, the primitives of Rust's derived Debug (D11, ADR 004):
  - `{:?}` of an f64 (core's `float_to_general_debug`), on fmtf's digit core;
  - the `{:?}` / `{:#?}` layout of core's DebugStruct, DebugTuple and DebugList, four spaces a nesting level;
  - an Option, an f64 list and an all-f64 struct, from which most types' writers are made.

  The writers take the builder's allocator and reserve first, as the JSON writers do, so they never abort.
- **The debug rows** — 9,544 golden rows, class A, all ok: `{:?}` of 9,498 doubles, and seven shapes in both forms.
  `scripts/oracle/debug_xcheck.py` runs the models over pravash's recordings of rustc itself (6,871 doubles; 44 struct
  rows in both forms, nested tuple structs and arrays among them) and finds 0 differences.
- **`tests/debug.tcyr`** (32 assertions) — each f64 form's edges, empty and three-deep shapes, refused growth and the
  reserve bound.
- **json** (M1 part 3a) — `src/json.cyr`, the shared helpers behind every type's codec (ADR 004):
  - writers of serde_json 1.0.154's text: an f64, a string, an integer, a bool, null, Option<f64>, an array and an
    all-f64 struct. Each takes the builder's allocator and reserves its worst case first, so it never aborts; a
    refused reserve returns -1 with nothing written;
  - readers with serde's derive rules on bayan's tree: an f64 correctly rounded, so a 1.x document's f32 text reads
    as the nearest f64 of the text; integers in range; bools; UTF-8-checked strings; structs by name or by sequence,
    with unknown members ignored; a raw control byte anywhere refuses the document.
- **The json rows** — 20,429 golden rows, class A, all ok: 9,498 doubles' serde and Display text (60 exact ties
  among them), every kind's writer and 1,238 reader documents. 16 reader rows are accepted under ADR 004, each one of
  bayan's filed gaps. `scripts/oracle/json_xcheck.py` runs the model over rasayan 2.0.1's 19,943 rows of
  serde_json's own output and finds 0 differences.
- **`tests/json.tcyr`** (80 assertions) — refused growth, reserve bounds, nested and 1.x documents, round trips, arena
  reuse and each helper's edges. The JSON readers join the fuzz harness, and their benches join the bench file.

### Fixed
- **Eleven test suites ran their assertions twice** (M6 part 3b). From M3 part 3 on, `tests/sleep.tcyr` through
  `tests/brain.tcyr` ended with `var exit_code = main();` and no exit, so the program fell through and ran `main` a
  second time (the issue the probes' `sys_exit_group` guards against). Each now ends as `tests/error.tcyr` does,
  with the exit: each suite runs once, in half the time, and the totals it prints are its own.
- **The Rust-test ledger checks spiking's and coupling's tests as due** (M6 part 2). Its list of ported modules
  stopped at circuit, so a spiking or coupling test left unported would not have failed the gate. Adding both turned up
  one: tests/integration.rs's `test_serde_coupling_params`, due at M6 part 1, is now ported in `tests/coupling.tcyr`
  (54 assertions).
- **The parity harness gates every class C row at 0 ulp.** Its bound table listed only the four math primitives, so a
  class C row of any other function was counted as measured, not compared. The neurotransmitter ticks were the first
  such rows; every one is at 0 ulp. Only the stdlib's shadow lines stay measured.
- **Rust's `{:?}` of a str escapes what rustc escapes.** Part 1 rebuilt rustc's escape set from the general category
  and Grapheme_Extend, and pravash's recording of rustc showed that rule wrong on 6 code points: rustc escapes the four
  Hangul fillers and writes U+FF9E and U+FF9F as they are. The set is now rustc's own (`src/str_debug_data.cyr`), which
  replaces `src/ucd.cyr` and its Grapheme_Extend extract (ADR 002 row 16).
- **`scripts/surface_parity.py`** cut each Rust file at its first `#[cfg(test)]`, and pharmacology.rs has an indented
  one at line 292. It would have checked only 34 of pharmacology's 48 public items when M2b ports it. It now cuts at
  the top-level one.
### Performance
- **Word-at-a-time copies for owned types** (M4 part 4; ledger L4): `_msk_copy` / `_msk_zero` in `src/owned.cyr`
  replace lib/string.cyr's byte-loop `memcpy` / `memset` in the buffer helpers, the circuit and pharmacology (an
  80-byte copy 134 → 25 ns). Back to back at the same load: a five-population circuit's clone and drop 1,854 → 678
  ns, `circuit_tick_4pop_5syn` 2.43 → 1.23 µs, and `pharmacology_tick_3drugs` 4.37–4.41 → 4.07–4.09 µs. Every golden
  row is unchanged. The upstream issue's mastishk addendum carries the numbers.
- **Call overhead in the receptor and pharmacology ticks** (M2b part 3a): `#inline` on the ledger's address helpers
  and the receptor quiescence check written out in the map's two loops. Medians of three runs (x86_64):
  `pharmacology_tick_idle` 318 → 219 ns, `pharmacology_tick_3drugs` 4,911 → 4,419 ns,
  `receptor_map_tick_occupied` 774 → 688 ns. Every golden row is unchanged.
- **Rust's `{:?}` of a str** (`_msk_debug_str`): 12 chars with 6 non-ASCII, 7.96 µs → 0.59 µs (x86_64); `"NREM3"`,
  122 → 93 ns. A non-ASCII char is one search of rustc's 910-range table instead of up to two stdlib category lookups
  (1.03 µs each, decoding hex text), and printable ASCII takes core's own fast path, no lookup.

## [1.3.0] - 2026-12-01

Completes the 1.2.0 accuracy follow-ups that needed new public fields.

### Breaking

New public fields, all `#[serde(default)]`, so saved states load unchanged:

- `LifNeuron::refractory_ms` (default 2.0) and
  `LifNeuron::refractory_remaining_ms`.
- `SleepState::post_nrem3`.
- `HpaState::kinetics` (new `HpaKinetics` struct).

**Migration:** code that builds these structs with exhaustive struct
literals must add the fields. Build from `LifNeuron::default_params()` /
`Default::default()` with `..` instead:
`LifNeuron { tau_m: 20.0, ..LifNeuron::default_params() }`. To keep the
pre-1.3 LIF behavior, set `refractory_ms: 0.0`.

### Added

- **spiking** — absolute refractory period for `LifNeuron`: after a spike
  the membrane is held at `v_reset` and input is ignored for `refractory_ms`.
  This caps the rate at `1000 / refractory_ms` Hz. A step that ends the
  refractory period mid-way integrates only the remainder. Old saves get the
  2 ms default.
- **sleep** — explicit return to NREM2 after NREM3: cycles run
  NREM2 → NREM3 → NREM2 (~9 min) → REM, tracked by `SleepState::post_nrem3`.
  The opening NREM2 shortens to match, so stage proportions are unchanged
  (~17% NREM3, ~25% REM on a normal night). REM is never entered directly
  from NREM3.
- **hpa** — `HpaKinetics` exposes the cascade constants (CRH clearance and
  feedback, ACTH, cortisol half-life, adrenal gain and saturation, pituitary
  feedback) and the slow stress-load timescales
  (`allostatic_days_to_chronic`, `allostatic_recovery_days`,
  `sensitization_tau_days`). Defaults equal the 1.2.1 constants.
  `HpaKinetics::scale_load_timescales(factor)` compresses only the load
  timescales, e.g. `1.0 / 24.0` makes a day of chronic stress count like
  24. A non-positive time constant means "instant"; a non-positive `*_days`
  disables that process. Partially specified `kinetics` in JSON fill the rest
  from defaults.
- **spiking** — external input currents for `SpikingNetwork`:
  `set_input(neuron, current)`, `set_inputs(&[f32])`, `input(neuron)` and
  `clear_inputs()`. A sustained current (current clamp) is added to each
  neuron's synaptic input every tick until changed. Previously neurons could
  only be driven through synapses. Units match synaptic input: a
  regular-spiking Izhikevich cell fires from `I ≈ 4` (~7 Hz) and at ~21 Hz at
  `I = 10`; the default LIF neuron fires above `I = 1.0` (~29 Hz at 1.2).
  Out-of-range neurons and non-finite currents are rejected, inputs are
  serialized, and old saves load with no inputs.
- **benches** — `spiking_network_100n_active_tick_0_5ms`: the 100-neuron
  network held active by external drive (~22 Hz per neuron, ~1.1 spikes per
  tick), so queueing, delivery and STDP are measured under load. The
  existing spiking bench falls silent at steady state.
- 17 regression tests (refractory rate cap and step splitting, old-save
  defaults, NREM3 → NREM2 → REM sequence, flag reset, default kinetics,
  game-paced load, degenerate kinetics, decay helper, partial JSON, input
  drive and rates, input/synapse summation, input validation, serde, driven
  network stays active): 282 unit + 36 integration with default features.

### Performance

1.2.1 code vs 1.3.0 code, identical bench definitions, measured three ways
as other builds kept loading the machine: an interleaved best-of-two A/B, a
clean back-to-back run before the input API landed, and the recorded
`bench-history.csv` run (commit `01d7a03`). The recorded run had light
background load (median load average 2.2 on 16 cores); functions unchanged
since 1.2.0 stayed within ±5% in it. Everything not listed moved within noise.

| Benchmark | 1.2.1 | 1.3.0 | Δ (range across runs) |
|---|---|---|---|
| `hpa_tick` | 25.0–27.5 ns | 29.2–30.5 ns | +10% to +17% |
| `spiking_network_100n_300syn_tick_0_5ms` | 321–327 ns | 337–350 ns | +5% to +8% |
| `spiking_network_100n_active_tick_0_5ms` | — | 850 ns (recorded) | new |

- `hpa_tick`: tunable kinetics turn compile-time constants into runtime
  divisions (~3–4 ns per tick, < 1% of a brain tick). CRH clearance and
  feedback share one `exp`, and `dt = 0` returns early. Before those two
  changes the cost was +21%.
- Spiking (idle network): the refractory check runs on every LIF step
  (~0.5 ns per neuron). The external-input buffer adds nothing measurable.
- Active network: ~850 ns per 0.5 ms tick at ~22 Hz per neuron, the first
  measurement of spike queueing, delivery and STDP under load.

## [1.2.1] - 2026-12-01

Accuracy follow-ups from the 1.2.0 domain review. Every item below changes
numeric output for the same inputs, several of them on timescales consumers
will notice (HPA recovery, allostatic load, inflammation, drug onset). No
public fields were added; one enum variant (`DrugMechanism::Releaser`, the
enum is `#[non_exhaustive]`) and a few methods were.

### Changed

- **hpa** — physiological kinetics: cortisol half-life 66 min (Weitzman
  1971), ACTH half-life ~10 min, CRH first-order clearance (τ 15 min),
  saturating adrenal output with pituitary glucocorticoid feedback. A single
  `stress(0.8)` now peaks at ~1.7× baseline ~50 min later and clears over
  ~3 h. Sustained stress gives a graded response instead of pinning cortisol
  at 1.0.
- **hpa** — allostatic load builds over days: +0.5 cortisol excess sustained
  for ~10 days reaches 1.0 (McEwen 1998), and 1.0 clears in ~30 days.
  Sensitization τ ≈ 4 days. Previously one stressor made `is_chronic()` true
  within ~14 min.
- **inflammation** — hours, not seconds: microglia τ 12 h, cytokines τ 1 h,
  neuroinflammation and sickness τ 2 h. After `infect(1.0)`, cytokines peak at
  ~2.5 h, sickness at ~6–8 h (≈0.5), resolved within 2–3 days (Dantzer 2008).
  `infect` activates microglia only; cytokines follow. A resting brain has
  zero neuroinflammation. Microbiome diversity now speeds microglial recovery
  (diversity 0.6: τ ≈ 9 h) rather than zeroing activation within a minute, and
  the cytokine → HPA input is scaled for hours-long elevation.
- **sleep** — architecture follows Process S: NREM3 length is proportional to
  adenosine above 0.2 (front-loaded, absent after cycle 3, rebounds after
  deprivation), REM periods lengthen ~7 min per cycle (10 → ~36 min), NREM2
  fills the 90-min cycle. A normal night gives ~17% NREM3, ~25% REM, ~56% NREM2
  (was 27.5% / 17%). Cycles now run NREM2 → NREM3 → REM; the short return to
  NREM2 after NREM3 is folded into NREM2. Stage logic no longer depends on
  `total_sleep`.
- **pharmacology** — first-order absorption (Bateman function) normalized to
  peak at `onset_delay`, now documented as Tmax. Presets use label values:
  fluoxetine 6 h, sertraline 6 h, diazepam 1.25 h, alprazolam 1.5 h (t½ 11 h,
  was 6 h), amphetamine 3 h, methylphenidate 2 h. Previously 15–60 min linear
  ramps.
- **pharmacology** — amphetamine is a releaser (new
  `DrugMechanism::Releaser`), releasing NE ~3.5× more potently than DA
  (Rothman 2001), plus DAT/NET blockade. It no longer binds D1/D2 as a direct
  agonist. Methylphenidate NET EC50 0.085 vs DAT 0.15 (Hannestad 2010; was
  0.20 vs 0.15).
- **pharmacology** — indirect agonism: transmitter elevation from reuptake
  blockade or release drives adaptation at that transmitter's receptors.
  Chronic SSRIs therefore desensitize 5-HT receptors and stimulants D1/D2 and
  adrenergic receptors (tolerance, withdrawal). The serotonin withdrawal signal
  uses postsynaptic 5-HT2A instead of the 5-HT1A autoreceptor.
- **brain** — the serotonin synthesis multiplier (raphe, gut, photoperiod, IDO
  depletion, estradiol) now shifts the steady-state baseline, using the same
  production/clearance odds mapping as reuptake blockade, as well as scaling
  refill speed. Winter photoperiod and inflammation now lower serotonin;
  estradiol raises it.
- **brain** — raphe autoreceptor inhibition scales with 5-HT1A availability.
  Daily sertraline (0.6) shows the therapeutic lag (Blier & de Montigny 1994):
  5-HT1A availability falls 0.91 → 0.40 and raphe firing recovers
  0.20 → 0.42 over 21 days. Waking serotonin rises 0.876 → 0.908, on top of
  the acute jump from 0.747; levels are near the top of the normalized range.
- **spiking** — every spike is queued per synapse and delivered after its
  delay. Previously only each neuron's most recent spike propagated, so spikes
  were lost when a neuron fired again within the delay. Queued spikes are
  serialized. STDP pairs on arrival time (emission + delay).
- **spiking** — the network clock is `f64` internally; `time_ms` stays an
  `f32` mirror (setting it resyncs the clock). At ~5.6 h simulated, `f32`
  time stalled under 0.25 ms steps.

### Added

- `DrugMechanism::Releaser`.
- `RapheState::tick_with_autoreceptor` (5-HT1A availability input).
- `SpikingNetwork::spikes_in_flight`.
- `inflammation::RESTING_ACTIVATION`.
- 20 net new regression tests (HPA timing and half-life, chronic vs acute load,
  inflammation time course, sleep norms and deprivation rebound, Bateman PK
  per preset, releaser potency, SSRI receptor adaptation and lag, steady-state
  modulation, spike queue, clock precision): 265 unit + 36 integration with
  default features.

### Fixed

- **brain** — `scale_odds` edge case: zero production gives an empty steady
  state even from saturation.

### Performance

Criterion medians: 1.2.0 code vs 1.2.1 code, identical bench definitions, run
back-to-back on the same machine (noise ≈ ±5%).

| Benchmark | 1.2.0 | 1.2.1 | Δ |
|---|---|---|---|
| `brain_state_tick` (fresh state per iteration) | 565.4 ns | 601.5 ns | +6% |
| `brain_state_tick_with_drugs` (fresh state) | 779.4 ns | 851.2 ns | +9% |
| `brain_state_tick_inplace` (long-running) | 565.2 ns | 455.4 ns | **−19%** |
| `brain_state_tick_with_drugs_inplace` | 708.1 ns | 661.1 ns | −7% |
| `brain_state_tick_60s_substepped` | 35.6 µs | 27.4 µs | **−23%** |
| `pharmacology_tick_3drugs` | 169.7 ns | 275.8 ns | +62% |
| `spiking_network_100n_300syn_tick_0_5ms` | 559.7 ns | 346.6 ns | **−38%** |

Other benches moved within noise.

- **Per tick, slightly more work (+6–9%)**: Bateman PK (two `exp`s per drug),
  the steady-state serotonin mapping, raphe 5-HT1A coupling.
- **Long-running brains are faster (−19%)** because in 1.2.0 inflammation
  decayed into subnormal floats (sickness ~2e-42) and every op on them hit
  the slow path. Inflammation now rests at its surveillant level. With
  flush-to-zero on, both versions run at ~466 ns, so this is the subnormal
  fix, not cheaper arithmetic.
- **Pharmacology with drugs (+62%)**: indirect agonism makes stimulants and
  SSRIs adapt up to 8 receptors (each an exact exponential solve) instead of
  only the directly bound one, plus Bateman PK.
- **Spiking (−38%)**: the event queue touches synapses only when spikes are
  emitted or arrive, instead of checking every synapse's delay window every
  tick.

### Deferred

LIF refractory period and an explicit post-NREM3 NREM2 both need new public
fields, so they are held for a minor release. Exact region couplings would
remove the need for sub-stepping, but only for performance. See the roadmap.

## [1.2.0] - 2026-11-20

Toolchain and dependency refresh plus a P(-1) audit. Most changes fix wrong
results: drug effects ratcheted transmitter baselines, several couplings
depended on tick rate, and some state collapsed to clamp bounds. Expect
different numbers from 1.1.0 for the same inputs; see **Fixed**.

### Breaking

- **MSRV raised to Rust 1.100** (from 1.89); edition 2024. Required by
  `rasayan` 1.2.
- New public fields `BrainState::modulation` and
  `CouplingParams::max_step_seconds` (both `#[serde(default)]`). Code that
  builds these structs with exhaustive struct literals must add them or use
  `..Default::default()`. Saved states load unchanged.
- `BrainState::tick` sub-steps any `dt` above `coupling.max_step_seconds`
  (default 1 s), so a 60 s tick now costs about 60 fine ticks. Set
  `max_step_seconds = 0.0` to restore single-step behavior.
- Non-finite `dt` (NaN, ±∞) now returns the new
  `MastishkError::NonFiniteTimeDelta` from every `tick` instead of being
  accepted. Negative `dt` still returns `NegativeTimeDelta`.

**Migration:** states saved by 1.1 may carry a serotonin `synthesis_rate`
already collapsed to 0.005 and dopamine/GABA baselines ratcheted by past
drugs. Reset `neurotransmitter.serotonin.synthesis_rate` (default 0.02) and
any affected `baseline` after loading. A 1.1 save taken while a drug was
active has its drug-free clearance rates restored on the first tick.

### Changed

- **Dependencies** — `rasayan` 1.2, `serde` 1.0.229, `thiserror` 2.0.21,
  `tracing` 0.1.44, `tracing-subscriber` 0.3.23; dev: `criterion` 0.8.2,
  `serde_json` 1.0.154. Benches use `std::hint::black_box`.
- Removed `rust-toolchain.toml`: its `channel = "stable"` overrode the
  toolchain pinned by the CI MSRV job. CI actions updated (checkout v7,
  codecov v7, action-gh-release v3); MSRV job pins 1.100.
- `scripts/bench-history.sh` honors `BENCH_SAMPLES` (used by the release job).
- **pharmacology** — drug effects are recorded in a ledger, removed at the
  start of each tick, and recomputed from current occupancy. Effects no
  longer accumulate per tick, no longer depend on tick rate, and vanish on
  elimination. Consumer-set baselines and clearance rates are preserved
  (previously clearance was restored to library defaults).
- **pharmacology** — reuptake blockade raises the steady-state transmitter
  level (`L → L / (L + m·(1 − L))` for clearance multiplier `m`), not just the
  decay time. Previously SSRIs and methylphenidate left steady-state levels
  unchanged.
- **pharmacology** — repeat doses of the same drug sum plasma concentrations
  before the Hill curve, rather than summing effects. Transporter occupancy is
  aggregated per transmitter, so the 30% clearance floor holds across drugs.
- **pharmacology** — withdrawal/rebound shifts track receptor deviation
  (`0.5 × deviation`; dopamine uses the D1/D2 mean) and fade as receptors
  recover. Previously they integrated without bound and never reversed.
- **receptor** — occupancy is net agonism in `-1..=1`: agonists, partial
  agonists, and PAMs desensitize; antagonists now upregulate, possibly above
  baseline (Silvestri 2000). Previously antagonists desensitized receptors
  and availability could never exceed baseline. The ODE is solved exactly per
  regime, so multi-day steps are stable.
- **brain** — the locus coeruleus resting tonic rate follows sleep stage
  (wake 0.3, NREM1/2 0.15, NREM3 0.1, REM 0.02), and it runs before
  pharmacology. NE now drops in sleep and is nearly silent in REM
  (Aston-Jones & Bloom 1981); previously the LC overwrote sleep-stage NE
  control every tick.
- **brain** — the five serotonin-synthesis modifiers (raphe, gut,
  photoperiod, IDO depletion, estradiol) form one smoothed multiplier on the
  underlying rate. Sickness behavior lowers the dopamine baseline
  proportionally (up to 30%), reversibly.
- **chronobiology** — cortisol curve rebuilt around wake time: nadir
  overnight, a rise over the 3 h before waking, a CAR peaking ~36 min after
  waking at +60% (Clow 2004; Stalder 2016), and a decline to the nadir
  ~17 h after waking. Previously the CAR was a +5% plateau with a step at
  16 h.
- **chronobiology** — core body temperature nadir at 04:30, peak at 18:00
  (Baehr 2000), as documented; the old cosine had its minimum at 07:00.
- **chronobiology** — melatonin is near zero by day, with onset ~21:00, a
  peak at 03:00 and offset ~07:30. Light suppression is now a smooth curve
  with half-maximum near 100 lux (Zeitzer 2000), replacing a step at 100 lux.
- **spiking** — `LifNeuron::tick` integrates the membrane equation exactly
  (stable for any `dt_ms`).
- **circuit** — `apply_hebbian` preserves weight sign (Dale's principle):
  inhibitory synapses strengthen toward −1 instead of drifting excitatory.

### Added

- `BrainState::wake_up` (also anchors the CAR via `circadian.signal_wake()`)
  and `BrainState::fall_asleep`.
- `PharmacologyState::remove_effects` for standalone loops that adjust
  baselines before pharmacology.
- `coupling::apply_nt_pfc_coupling_with_maturation` and
  `LocusCoeruleusState::tick_toward`.
- `DmnState::tick`: meditation depth fades (τ = 5 min) once meditation stops.
  Previously it never decreased.
- `BcmRule::update_threshold` and `BcmRule::weight_change` (the struct had no
  behavior).
- `StdpRule` and `BcmRule` derive `Copy`. `brain::MAX_SUBSTEPS`.
- 53 regression tests (tick-rate independence, washout restoration, rebound,
  legacy-save migration, waveform continuity, spiking robustness): 245 unit +
  36 integration with default features. 9 new in-place benchmarks (16 total).

### Fixed

- **brain** — PFC working memory was multiplied by the age factor every tick:
  0.29 at 60 fps, 0.52 at 1 Hz, 0.65 at 1/min. Age now scales the coupling
  target (0.654 at every rate).
- **brain** — TD learning added `α × phasic` every tick, so one burst
  saturated the value at 60 fps and moved it ~0.01 at 1 Hz. It now consumes
  the RPE delivered per step; a burst `m` moves the value by `α·m` at any
  rate.
- **brain** — serotonin synthesis compounded `rate *= modifier` each tick and
  collapsed to its 0.005 floor in a default brain within an hour.
- **brain** — one amphetamine dose drove the dopamine baseline to 1.0 and,
  after washout, permanently to the 0.1 floor. Inflammation likewise
  ratcheted dopamine down without recovery.
- **brain** — coarse ticks distorted drive/relaxation couplings (sympathetic
  tone 0.20 vs 0.55 at dt = 60 s); fixed by sub-stepping.
- **error** — NaN `dt` was accepted and turned the whole state NaN; `+∞`
  saturated every smoother in one step.
- **spiking** — `IzhikevichNeuron::tick` looped forever for `dt_ms ≳ 8.4e6`
  (float remainder stalled) or `∞`.
- **spiking** — STDP re-applied the same spike pair every time any neuron in
  the network spiked; each pair now counts once, and weights never change
  sign.
- **spiking** — zero-delay synapses never delivered spikes.
- **spiking** — `SpikingNetwork::tick` panicked if `neurons` was extended
  directly or a synapse index was out of range in STDP.
- **sleep** — a long step made at most one stage transition and dropped the
  excess time; transitions now carry time over (8 h in one tick ≈ 8 h in
  1-minute ticks).
- **circadian** — a negative `phase_hours` stayed negative (`%` → `rem_euclid`).
- **receptor** — `ReceptorOccupancies::add` did not floor at 0 as documented.
- **pharmacology** — `half_life ≤ 0` produced NaN concentration; NaN doses
  poisoned occupancy.
- **circuit** — `tau ≤ 0` with `dt = 0` produced NaN rates.
- **pharmacology** — `hill_equation` returned NaN when `cⁿ` overflowed
  (`inf/inf`); it now evaluates `emax / (1 + (ec50/c)ⁿ)`.
- Docs: receptor count (19, not 20); stale half-life comments (τ vs t½);
  Process S cycle values; HPA sensitization τ (~2.8 h, not days); usage guide
  no longer claims an SSRI 5-HT1A lag that is not modeled.

### Performance

Criterion medians: 1.1.0 code vs 1.2.0 code, identical bench definitions, run
back-to-back on the same machine (run-to-run noise here is about ±5%).
History in `bench-history.csv` / `benchmarks.md`.

| Benchmark | 1.1.0 | 1.2.0 | Δ |
|---|---|---|---|
| `pharmacology_tick_idle` | 49.8 ns | 20.9 ns | **−58%** |
| `brain_state_tick` | 535.3 ns | 542.1 ns | +1% |
| `brain_state_tick_inplace` | 480.7 ns | 501.5 ns | +4% |
| `brain_state_tick_with_drugs_inplace` | 584.5 ns | 652.5 ns | +12% |
| `pharmacology_tick_3drugs` | 116.6 ns | 164.9 ns | +41% |
| `receptor_map_tick_occupied` | 41.3 ns | 69.5 ns | +68% |
| `spiking_network_100n_300syn_tick_0_5ms` | 483.9 ns | 559.9 ns | +16% |
| `circuit_tick_32pop_64syn_inplace` | 162.1 ns | 164.4 ns | +1% |
| `brain_state_tick_60s_substepped` | 526.2 ns | 31.1 µs | by design |

- **Faster**: receptors at rest are skipped (previously 19 `exp`s per tick
  with no drugs). The EMA factor is computed once per map, not per receptor.
  Circuits of ≤ 32 populations tick from a stack buffer (no heap allocation).
- **Idle brain tick at parity**: the new circadian waveforms cost ~6 ns more,
  offset by the pharmacology fast path. Branch-based 24 h wrapping replaced
  `rem_euclid` (fmod), and flat waveform segments skip `cos`/`exp`.
- **Slower with drugs active (+12% brain tick)**: the exact per-regime
  receptor solve (two divisions + `exp` per occupied receptor, vs Euler),
  net agonist/antagonist occupancy, and the steady-state reuptake mapping.
  This buys stability for multi-day steps and correct antagonist and
  reuptake behavior.
- **Spiking (+16%)**: per-pair STDP bookkeeping and buffer resync, the cost of
  the panic and double-counting fixes. A single-step fast path keeps
  `IzhikevichNeuron::tick` at `dt ≤ 0.5 ms` free of step-count arithmetic.
- **Coarse ticks**: `tick(60.0)` now runs 60 one-second sub-steps (~31 µs).
  Set `coupling.max_step_seconds = 0.0` to get the old single-step cost and
  the old coarse-tick inaccuracy.

## [1.1.0] - 2026-04-01

### Added
- **biochemistry** — optional `biochemistry` feature bridging
  [rasayan](https://crates.io/crates/rasayan) enzyme kinetics: precursor
  availability (tryptophan, tyrosine, choline, acetyl-CoA, glutamine, POMC)
  drives neurotransmitter synthesis fluxes; cortisol-from-HPA and
  melatonin-from-serotonin wrappers.

## [1.0.0] - 2026-03-31

### Core Neuroscience
- **neurotransmitter** — 12 transmitters: serotonin, dopamine (tonic + phasic RPE), norepinephrine, GABA, glutamate, oxytocin, endorphins, acetylcholine, BDNF, histamine, endocannabinoid, orexin. TransmitterState with exponential decay, synthesis/clearance kinetics
- **receptor** — 20 receptor subtypes: 5-HT1A/2A/2C, D1/D2, Alpha1/Alpha2/Beta-adrenergic, GABA-A/B, CB1, mu-opioid, NMDA, AMPA, OX1/OX2, nicotinic ACh alpha4beta2/alpha7, H1. Desensitization/upregulation ODE with occupancy EMA
- **circuit** — Rate-model neural populations, synaptic propagation, neuromodulatory gain (GANE model), tick_with_gain, Hebbian plasticity
- **spiking** — Full-fidelity Izhikevich (2003) with 4 presets (RS, FS, CH, IB) + LIF neurons, SpikingNetwork with synaptic delay, STDP learning rule, BCM sliding threshold. Standalone ms-timescale
- **sleep** — Borbely two-process model (exponential adenosine: tau_w=18.2h, tau_s=4.2h), automated 90-min ultradian cycle with stage transitions (NREM1→NREM2→NREM3→NREM2→REM), fall_asleep/wake_up
- **hpa** — CRH→ACTH→cortisol cascade with biologically realistic timing (tau 300/600/900s), negative feedback, allostatic load, stress sensitization/kindling (Post 1992)
- **dmn** — DMN/TPN anticorrelation, rumination (negative valence + high DMN), meditation suppression
- **chronobiology** — SCN pacemaker, melatonin (peak 3AM, light suppression), asymmetric cortisol CAR coupled to wake event (not fixed clock), core body temperature, photoperiod/seasonal serotonin effects (Lambert 2002)

### Brain Regions (10)
- **regions** — PFC (executive control, working memory with dopamine inverted-U, fatigue/ego depletion), amygdala (threat detection, fear conditioning/extinction, habituation, bidirectional PFC coupling), hippocampus (encoding, consolidation, context, BDNF-driven neurogenesis), basal ganglia (Go/NoGo with tonic DA, RPE with phasic DA, habit formation), cerebellum (motor precision, timing, error correction), VTA/NAc reward circuit (incentive salience/wanting, craving, sensitization), locus coeruleus (tonic/phasic NE modes — Aston-Jones 2005), raphe nuclei (5-HT source with autoreceptor feedback), anterior cingulate cortex (conflict monitoring, error detection, effort allocation), insula (interoceptive cortex: body awareness, disgust, empathy, pain)

### Pharmacology
- **pharmacology** — Drug profiles with Hill equation dose-response, transporter targets (SERT/DAT/NET), receptor bindings, two-phase PK lifecycle (absorption + elimination), ClearanceRateSnapshot for drift-free rate restoration. Mechanisms: Agonist, PartialAgonist, Antagonist, PositiveAllostericModulator, ReuptakeInhibitor. Withdrawal/rebound dynamics (receptor deviation feeds back into NT baselines post-drug)
- **pharmacology** — 6 preset drugs: fluoxetine (SSRI, 5-day effective half-life), sertraline (SSRI), diazepam (BZD PAM), alprazolam (BZD PAM), amphetamine (DA/NE releaser + DAT/NET blocker), methylphenidate (DAT/NET blocker)

### Body Systems
- **inflammation** — Microglial activation, pro-inflammatory cytokines, neuroinflammation, sickness behavior, IDO tryptophan depletion → reduced serotonin synthesis
- **gut_brain** — Enteric serotonin (95% of body 5-HT), vagal tone, microbiome diversity, central serotonin modifier
- **autonomic** — Sympathetic/parasympathetic reciprocal inhibition, HRV proxy
- **eeg** — Delta/theta/alpha/beta/gamma band powers derived from brain state (sleep stage, PFC focus, meditation, amygdala activation)

### Integration
- **brain** — Unified `BrainState` with 30+ step causal tick ordering all subsystems. `AgeProfile` (PFC maturation, DA decline, sleep depth), `InteroceptiveState` (Seth 2013 predictive processing), `SexHormoneState` (estradiol→5-HT, testosterone→amygdala), `TdLearner` (Schultz 1997 TD learning), `OpponentProcess` (Solomon & Corbit 1974 hedonic adaptation)
- **coupling** — 15+ cross-module coupling functions with tunable `CouplingParams`, `RegionCouplingParams`, `CircuitGainParams`. Sleep→NT, circadian→HPA, DMN→HPA, arousal→circuit, NT→all regions, amygdala↔PFC (bidirectional), amygdala→HPA, inflammation→HPA/NT, gut-brain→inflammation/NT, autonomic coupling, interoceptive coupling
- **bridge** — 28-field `BrainMoodEffect` composite struct: mood offset, reward sensitivity, arousal, anxiety, focus, pain dampening, stress multiplier, burnout, energy penalty, recovery rate, drowsiness, rumination stress, regulation boost, growth plasticity, executive control, working memory, fear level, emotional salience, learning rate, action drive, habit level, motor quality, sickness behavior, sympathetic, parasympathetic, HRV, interoceptive anxiety, seasonal modifier

### Infrastructure
- **error** — `MastishkError` with variants: LevelOutOfRange, InvalidCircuit, InvalidSleepTransition, NegativeTimeDelta, InvalidDrugParameter
- **logging** — Optional structured logging via `MASTISHK_LOG` env var (feature-gated)
- 228 tests (192 unit + 36 integration), 7 criterion benchmarks
- All types `Serialize + Deserialize + Clone + Debug` with `#[serde(default)]` backward compatibility
- All public enums `#[non_exhaustive]`, all pure functions `#[must_use]`, all hot paths `#[inline]`
- `tracing` instrumentation on all state-mutating operations
- Two external domain audits with 13+ accuracy improvements implemented
