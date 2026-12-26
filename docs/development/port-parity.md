# mastishk port parity — measured baselines and probe results

The record of what the port's checks measured, milestone by milestone: the math check, the harness baselines on three
targets, the probes, then each module's parity. The port plan
([`mastishk-port-plan.md`](mastishk-port-plan.md)) says what to measure, and this file says what was found.

Each section keeps the names, the versions and the figures of its own date. Sections 0 to 4 are the port's, on cyrius
6.7.18. Section 5 is 2.1.0's, on 6.7.24, where the stdlib took the place of `src/crmath.cyr`, `src/fmtf.cyr`,
`_msk_fmod`, `_msk_copy` and `_msk_zero`.

## 0. Math check: the stdlib against Rust's float semantics (M0 step 4, 2026-12-02)

**Probe:** `scripts/probes/p0_math.cyr` (`cyrius build scripts/probes/p0_math.cyr build/p0_math && ./build/p0_math`,
Cyrius 6.7.18, x86_64 Linux). It is rasayan 2.0.1's probe 0, plus two sections for mastishk. On this toolchain the 108
lines the two probes share are **byte-identical** to rasayan's run, so rasayan's findings
([`rasayan/docs/development/port-parity.md` §0](../../../rasayan/docs/development/port-parity.md)) hold for mastishk
exactly. **The reference side** is the golden `math` rows (`tests/golden/math.tsv`, 3,143 rows of classes A and B).
`scripts/oracle/gen.py` writes them from Rust 1.100's recorded semantics, which are the rules below.

### 0.1 What carries over from rasayan's §0

- **`min` / `max`.** Rust ignores a NaN operand in either position, and on (±0, ∓0) returns the second operand. The
  stdlib's `f64_min` / `f64_max` (`a < b ? a : b`) agree except for a NaN in the **second** slot, which they return.
  The port's `_msk_min` / `_msk_max` return `a` when `b` is NaN, and otherwise use the stdlib form.
- **`clamp`.** Rust's `x < lo → lo`, then `x > hi → hi`. NaN passes through, and −0 stays −0. `f64_clamp` is the same.
  Every one of mastishk's 113 clamps has literal or constant bounds with lo ≤ hi, so Rust's panic branch is
  unreachable.
- **Comparisons.** Typed f64 comparisons are IEEE: NaN compares false, and `+0 == −0`.
- **`is_nan` / `is_finite`.** Neither is in the stdlib. The bit tests are `(b & 0x7FFF…) > 0x7FF0…` and
  `(b & 0x7FF0…) != 0x7FF0…`.
- **`powi(2)`** is one multiply, `x * x`.
- **`round`.** Cyrius's `f64_round` rounds ties to even, unlike Rust's `round`. mastishk's library calls no `round`,
  so nothing ports onto `f64_round`.
- **`ceil`** is IEEE: `ceil(−0.5)` is −0.
- **Signed zeros.** `+ − × ÷` are IEEE. The trap is negation: Rust's `-z` for z = +0 is −0, and so is Cyrius's
  unary minus on a typed f64 (or `f64_neg`), but `0.0 - z` is +0. The port writes unary minus wherever Rust writes
  `-x`.

### 0.2 mastishk's additions

**`as u64` from a float.** Two sites make this cast:
- brain's sub-step count, `((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS)`;
- Izhikevich's `full_steps = (dt_ms / MAX_STEP_MS) as u64`.

The other `as usize` casts in the library are enum-to-index, not float-to-int.

| x | NaN | negative (incl. −0.5) | 1209600 + ulp | 2⁶³ − 1024 | 2⁶³ … < 2⁶⁴ | 2⁶⁴ and past, +∞ |
|---|---|---|---|---|---|---|
| Rust `x as u64` | 0 | 0 | 1209600 | 9223372036854774784 | the value | 18446744073709551615 |
| `f64_to(x)` (i64) | 0 | truncated (−1.5 → −1) | 1209600 | 9223372036854774784 | **i64::MAX** | **i64::MAX** |
| the port's `_msk_f64_to_u64` (M1) | 0 | 0 | 1209600 | 9223372036854774784 | **i64::MAX** | **i64::MAX** |

The port cannot hold a u64 at or past 2⁶³ in an i64, so its helper saturates there (ADR 002 row 15). Both sites are
unaffected:
- brain clamps the count to `MAX_SUBSTEPS` either way;
- Izhikevich's loop count is unbounded at such a `dt` in Rust as well.

The golden `as_u64` rows carry Rust's value below 2⁶³, and the row-15 value at and past it.

**`%` on two f64 values.** `7.5 % 2.0` compiles **without a warning** and gives `0x1e000000000000`: the integer
remainder of the two bit patterns. The library's one remainder, `rem_euclid(24.0)` in `wrap_24`'s fallback, is
therefore ported as an exact `_msk_fmod` (from hisab 3.5.0), then Rust's `r + |y|` when `r < 0`. The golden
`rem_euclid` rows (class B: the `fmod` is exact, the add rounds once) come from Python's exact `math.fmod`. Two cyrius
documents cover this: the fmod proposal (`cyrius/docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md`)
and the issue draft task for the silent `%`.

### 0.3 The helpers the port needs (`src/mathx.cyr`, written at M0 part 2c and checked against `math.tsv`)

| Helper | Must reproduce | Form |
|---|---|---|
| `_msk_max(a, b)` / `_msk_min(a, b)` | Rust: a NaN operand is ignored; (±0, ∓0) gives the second | `b` NaN → `a`; else `a > b ? a : b` / `a < b ? a : b` |
| `_msk_clamp(x, lo, hi)` | Rust's two comparisons; NaN and −0 pass through | `f64_clamp`'s form |
| `_msk_is_nan(x)` / `_msk_is_finite(x)` | Rust's predicates on every bit pattern | the bit tests |
| `_msk_f64_to_u64(x)` | Rust's saturating cast, with ADR 002 row 15 above 2⁶³ | NaN or negative → 0; `x ≥ 2⁶³` → i64::MAX; else `f64_to(x)` |
| `_msk_fmod(x, y)` | C's exact `fmod` | hisab 3.5.0's `f64_fmod`, transcribed (`UPSTREAM(L1)`) |
| `powi(x, 2)` | one multiply | `x * x` |
| negation | Rust's `-x` | unary minus on a typed f64, or `f64_neg` |
| `ceil` | IEEE ceil, −0 kept | builtin `f64_ceil` |

The correctly rounded `exp`, `ln`, `cos` and `pow` (class C: 2,680 `math` rows, re-verified by
`mpfr_ref.py --check`) are `src/crmath.cyr`, vendored from kimiya 2.0.1 at M0 part 2c (§2).

## 1. Generated data (M0 step 6, 2026-12-02)

`src/constants.cyr` holds every scalar const of the spec's library code: 53 items, 54 Cyrius consts, since the one
tuple becomes two. `tests/parity_const.cyr` replays them, and `scripts/oracle/gen.py` generates both. The coverage
proof in `gen.py`: of the spec's 54 `const` / `static` items, 53 are rows and 1 is excused. The excused one is
`TransmitterTarget::ALL`, an enum list, which pharmacology's enum rows cover at M2b. Each module's `Default` literals
and tables are generated with that module (port plan §5 step 6, as amended).

## 2. Baselines (M0 step 8)

### 2a. The parity harness on three targets (M0 part 2c, 2026-12-02)

`tests/parity.tcyr` runs on rasayan 2.0.1's `tests/parity_core.cyr` and `tests/ulp.cyr`, copied unchanged. It
replays the 5,876 rows of `constants` and `math`:

| Target | Summary |
|---|---|
| x86_64 ELF | 2 modules, 0 failing; 5,876 ok, 0 failed, 0 measured, 0 pending |
| x86_64 ELF `--bounds` | the same line |
| x86_64 PE (wine) | the same line |
| aarch64 (qemu) | the same line |

Apart from the builtin shadow lines below, every per-function line on `--bounds`, PE and aarch64 is identical to
ELF's. No warning lines appear on any target.

**Class C, at 0 ulp:** `exp` 829 rows, `ln` 526, `cos` 426 and `powf` 899 are exact on every target. They run on
`src/crmath.cyr`, kimiya 2.0.1's correctly rounded primitives, which `scripts/vendor_crmath.py` vendors.

**The stdlib's counterparts** run as shadow lines, ungated, on the same rows:

| Candidate | x86_64 ELF and PE | aarch64 |
|---|---|---|
| `f64_exp` builtin | 829 at 0 ulp (x87) | 32 rows at 1 ulp (the polyfill) |
| `f64_ln` builtin | 526 at 0 ulp (x87) | 10 rows at 1 ulp (the polyfill) |
| `f64_cos` builtin | 11 rows at 1 ulp | 11 rows at 1 ulp (the same polyfill on every target) |
| `_f64_exp_polyfill` | 32 rows at 1 ulp | the same |
| `_f64_ln_polyfill` | 10 rows at 1 ulp | the same |
| `f64_min` / `f64_max` | 51 rows each differ from Rust: a NaN second operand | the same |
| `f64_to` for `as u64` | 25 rows differ: negatives, and 2⁶³ and past | the same |
| `f64_clamp` | agrees on all 482 rows | the same |

The builtins' bits depend on the target. Here x87 happened to be exact on these rows, which is not a guarantee. The
vendored primitives give identical bits everywhere. That is ADR 003's case, in numbers.

### 2b. The dense MPFR sweep: `cr_verify.py` (M0 part 3a, 2026-12-02)

`scripts/oracle/cr_verify.py` is rasayan's sweep (ushma's and kimiya's before it), adapted to mastishk's four
primitives:
- `expm1` is dropped and `cos` added, with kimiya 2.0.1's `cos` argument families. Their π and 2/π come from
  Machin's formula in exact integer arithmetic, and k·π/2 is rounded by `float(Fraction)`.
- mastishk's call sites are added as their own families: the integrators' exp(−dt/τ), Bateman's exp(−k·t), the
  Newton solve's ln, the Hill equation's (ec50/c)^n and smooth_ramp's cos(x·π).

The full run, `python3 -I -B scripts/oracle/cr_verify.py`, took 129 s:

| Function | Arguments | Accurate path forced | Mismatches | Fast path fell back | Same bits and flags on ELF, aarch64, PE |
|---|---|---|---|---|---|
| `exp` | 1,307,283 | 100,874 | 0 | 317 (2.4e-4) | yes |
| `ln` | 1,161,727 | 100,565 | 0 | 62 (5.3e-5) | yes |
| `pow` | 1,431,998 | 101,436 | 0 | 253 (1.8e-4) | yes |
| `cos` | 1,260,234 | 100,651 | 0 | 117 (9.3e-5) | yes |

The special values and published hard cases match MPFR on all four. glibc 2.44 misrounds four of them, where ours
is correctly rounded: `exp(2⁻⁵³)`, `cos(1.4200803311175678)` and two `pow` cases. `--quick` (a 1/10 sample, ELF,
aarch64 and PE) is the gate. `--tamper cos` makes the run report the planted mismatch and exit 1.

## 3. Probes (M0 step 9)

`bash scripts/probes/run.sh` builds every probe and checks each against its reference. `--gate` is the form
`scripts/gates.sh` runs. The references are Python, reading rust-old/src as text; nothing runs Rust. Part 3a ran P1,
P2, P3, P4 and P10. Part 3b runs P6, P7, P8, P9 and P11, and P5 moves to M5 and M6.

### Probe 1: sub-step counts (`p1_substeps.cyr`, `p1_substeps.py`)

The step-count arithmetic of `BrainState::tick` and `IzhikevichNeuron::tick`, in binary64. For the brain, the probe
computes `ceil(dt / max_step)` through the saturating cast, clamps it to [1, `MAX_SUBSTEPS`] and divides the step.
For Izhikevich, it computes the full 0.5 ms steps, the remainder, and the remainder step.

The cases are 40,619 lines:
- k · max_step for 8 step sizes and 16 values of k, from 1 to 2⁵², each exact, one ulp either side, and half a step
  on;
- the edges, including a non-finite or non-positive `max_step`;
- the Izhikevich list one ulp either side;
- 20,000 seeded draws for each.

**The result is identical to the reference on ELF, aarch64 and PE.**

One grid case shows the rounding the transcription must keep. 3 × 0.1 is `0.30000000000000004`, so `dt = 3·0.1`
with `max_step = 0.1` takes 4 sub-steps, not 3. The port reproduces it by computing the count with Rust's division,
as rasayan's probe 1 found for its sub-steppers. The sleep loop's 64-transition cap is state-machine logic, so its
rows come with sleep at M3.

### Probe 2: BrainState's shape (`p2_layout.py`, `p2_layout.cyr`)

`p2_layout.py` reads BrainState's type tree from the spec and declares it in Cyrius under D1's mapping. It is
**2,736 bytes (342 words) in 38 struct types**, with four buffers: the circuit's populations and synapses, the
active drugs and the absorption cache. Every claim holds on ELF and aarch64:
- a struct copy (`b = a`) is full and independent;
- **the field-store-of-call issue reproduces at 6.7.18**: `h.y = p2_half(h.x)` stores the argument. Binding the call
  to a local first stores the result, which is CLAUDE.md's rule;
- the 12-field ledger works: rasayan's plain-address idiom plus a typed-pointer cast reach exactly
  `baseline_offset_0..11`, and stop there, with no warning. A field's address can't be taken, so a nested value is
  reached by its byte offset, which the generator computes (ADR 002 row 13);
- a struct copy shares a buffer, and a deep clone separates it (D8's `msk_<type>_clone`).

Timings on x86_64, per operation:

| Operation | ns |
|---|---|
| a BrainState struct assignment (`b = a`) | 62 |
| the same copy as a 342-word load/store loop | 836 |
| the same copy through the stdlib's `memcpy` (a byte loop) | 4,472 |
| a walk over every word as f64 through a pointer (`x = x·0.5 + 1`) | 1,115 |

Struct assignment is 72× faster than `memcpy`, so the port copies state by assignment and keeps `memcpy` off every
tick path, as rasayan did.

### Probe 3: the spike heap (`p3_spike_heap.cyr`, `p3_spike_heap.py`)

D9's queue as M5b will build it: Rust std's `BinaryHeap` algorithm, specialized to the 16-byte `SpikeEvent` with
1.3.0's order written inline (total_cmp on the arrival, then the synapse). The reference is the heap proposal's
Python transcription of Rust's sift functions, driven by the same generator.

The pops, the final drain and the backing array's hash at every checkpoint are **identical** on:
- five traces on ELF: two with arrivals k·0.25 and both zero signs; two with negatives and both NaN signs; and one of
  10⁶ operations (601,492 lines);
- one trace on aarch64 and one on PE.

An identical backing array means in-flight spikes serialise byte for byte as serde writes them (D9).

### Probe 4: the absorption Newton solve (`p4_solve.cyr`, `p4_solve.py`)

`solve_rate_ratio` (`ln r = x·(r − 1)`), transcribed operation for operation in binary64, on the correctly rounded
`ln` and Rust's `max`. The cases are 18 edges (±0, 1, > 1, negative, NaN, ∞) and 100,000 seeded ones in four
families: (0, 1), small x, x near 1, and [0.98, 1). The result and the iteration count are **identical to the
reference on ELF, aarch64 and PE**.

The spec's comment, "≤ 9 iterations for x ≤ 0.98", holds in f64: the worst is 9. Above 0.98 the count grows (10 at
0.99, 13 at 0.999, 20 at 0.999999), and none reaches the cap of 30. The tolerance `1e-6 · r` is the spec's own,
written for f32, and it is transcribed as written (D1 changes the arithmetic, not the termination test).

### Probe 10: f64 hygiene (`p10_f64_hygiene.cyr`)

This is rasayan's probe 12, plus trap 12. The build gives exactly rasayan's **8 diagnostics**, and the exponent
literal is still a compile error. **Trap 12, `%` on two f64 values, has no diagnostic**: `7.5 % 2.0` is
`0x1e000000000000`. CLAUDE.md's f64 rules cover it ("never `%` on f64; use `_msk_fmod`"). The cyrius issue draft for
it is a separate task.

### Probe 7: sakshi's cost (`p7_log_cost.cyr`)

rasayan's probe 8 run around mastishk's hottest small tick instead of Michaelis–Menten. That tick is a transcription
of `HpaState::tick` in `scripts/probes/p_hpa.cyr`: four exp calls and about 30 flops. It ran 10⁶ ticks per variant,
three runs, under a host load average of 4–6:

| Variant | ns per tick | Over the plain tick |
|---|---|---|
| plain (copy + tick, dt 0.016) | 353–379 | — |
| raw `sakshi_span_enter` / `_exit`, TRACE off | 520–585 | +170 to +210 |
| span behind a level test, TRACE off | 366–382 | +3 to +13 |
| raw `sakshi_trace` event, TRACE off | 360–379 | 0 to +7 |
| level-gated event helper, TRACE off | 357–375 | 0 to +7 |
| any variant, TRACE on (ring buffer) | 470–680 | +150 to +320 |

D10 stands as decided: every span and event goes through a level-gated helper. A raw span costs half a tick even when
filtered out. The sakshi addendum (`docs/development/issues/`) records these numbers.

### Probe 8: JSON (`p8_json.py`, `p8_json.cyr`)

`src/fmtf.cyr` is vendored from impetus by `scripts/vendor_fmtf.py` (rasayan's script, `_msk_` names). Its
`--check-ushma` proves the copy identical to ushma's below the header. `sakshi`, `log` and `bayan` joined `[deps]` in
this part. On x86_64 ELF, aarch64 and PE, **0 differences** in each check:
- **2.0's writers:** fmtf's serde_json form and Display form match the Python models of serde_json 1.0.154 (zmij:
  shortest digits, ties to even) and of Rust's Display (an exact tie rounds up), byte for byte. The models are
  rasayan's, in `scripts/oracle/rustsrc.py`. The 22,241 doubles cover special values, mastishk's ranges, every f32
  value of the sweep widened, and draws over every binade.
- **1.x documents:** `bayan_f64_parse` reads 12,444 f32 texts, positional and exponent forms of 6,222 f32 values'
  shortest digits, to the nearest f64 of the text (ADR 002 row 11). The f32 values include the range ends and
  subnormals. The same texts, as one JSON array through bayan's value tree, read the same bits.

### Probe 9: rasayan 2.0.1 as `[deps.rasayan]` (`p9_rasayan.cyr`, `p9_names.py`)

`cyrius deps --features biochemistry` resolves rasayan at tag 2.0.1. It is commit-pinned in `cyrius.lock` at
`f04fea2`, and vendored as `lib/rasayan.cyr` (846 KB, `dist/rasayan.cyr`). A plain build doesn't see it, which is
D5's point; once resolved, a plain `cyrius deps` notes the file outside its footprint. So the project resolves with the
feature: CLAUDE.md, CI and `scripts/gates.sh` all use `cyrius deps --locked --features biochemistry`.
- **No name collides:** rasayan's bundle defines 1,442 top-level names and mastishk's `src/` 167; they share none.
- **They compile together:** mastishk's modules and rasayan's bundle build into one program with no warnings. The
  eight bridges `src/biochemistry.cyr` will call, at a resting and a stressed input set, plus a mastishk primitive,
  give **identical bits on ELF, aarch64 and PE**.
- The probe binary is 1.58 MB. rasayan's bundle is most of it, so [lib.biochemistry] consumers will want DCE
  (`[build] dce`).

### Probe 11: what correct rounding costs (`p11_cost.cyr`)

These are ns per call over 2·10⁶ calls on mastishk's argument ranges, x86_64, with two runs agreeing within 2 ns.
The loop overhead is 6 ns.

| Function | Correctly rounded (vendored) | Builtin | Target-independent polyfill |
|---|---|---|---|
| exp | 51 | 24 (x87) | 60 |
| ln | 61 | 26 (x87) | — |
| pow | 146 | — | — |
| cos | 96 | 46 | — |

The correctly rounded `exp` is faster than the stdlib's own same-bits-everywhere polyfill. Only the target-dependent
x87 builtin beats it.

**`HpaState::tick`, transcribed** (`scripts/probes/p_hpa.cyr`, a copy plus a tick at dt 0.016, as Rust's bench):
**about 340 ns against Rust 1.3.0's 29.2 ns, about 11.7×.** That is above the plan's first estimate of 3–9× (§3.4,
revised). The four `exp` calls are about 180 ns of it; the rest is about 30 flops and some ten calls to the non-inlined
`_msk_min` / `_msk_max` / `_msk_clamp` helpers (cyrius `issues/2026-11-11-inline-refuses-small-numeric-helpers`).

Two bit-identical savings are in scope for 2.0 (§3.4):
- caching each exp(−dt/τ) for a repeated `dt`, which leaves no exp in a steady-dt tick;
- inlining the helpers by hand on hot paths.

The module and its rows come at M3.

### Probe 6: the f32 stall table (`p6_f32_stall.py`)

1.3.0's f32 arithmetic against the exact rates for every dt-driven statement of the spec, at `dt` 1/60, 1/30, 0.1 and
1 s. The probe is Python only: binary32 rounding of every operation, and MPFR at 24 bits for `expf` / `logf`.
- **Coverage:** 123 statements, measured as 166 processes. The list is proved complete: 179 candidate source lines
  (`exp` sites, dt arithmetic, smoothing-factor uses), each claimed by a process or one of 15 stated exclusions.
- **Self-check:** it reproduces port plan §3.2's figures exactly before anything else.
- **Results:** at 60 fps, 9 statements stall and 8 more bias by at least 1%; at 1 Hz, 1 stalls and 5 bias.
  Everything with a time constant up to about half an hour stays within 0.42%. The slow processes fail: receptor
  availability, allostatic load, sensitization, the PK clock, Process S, sleep debt, the circadian clock and
  microglia.

The table, the key failures and their consequences are in ADR 005. The full matrix is the probe's output (`--all` for
every row).

## 4. Modules

### 4.1 error (M1 part 1, 2026-12-02)

- **Rows:** 656, class A, all ok on x86_64 ELF, `--bounds`, PE and aarch64:
  - `error::validate_dt`, 228 rows: the specials, mastishk's step sizes and 200 seeded draws. NaN and ±inf give
    `NonFiniteTimeDelta` before the sign test, and −0 passes;
  - `error::MastishkError::message`, 6 rows: each variant's `#[error]` text up to its first payload, read from the spec;
  - `display_f` (120), `display_text` (22), `display_level` (85) and `display_transition` (29): thiserror's whole
    Display text of each variant. Python renders each from the spec's own format string (`gen.display_variant`), and
    the four writers must give the same bytes and return the length they wrote;
  - `error::str::debug`, 166 rows: Rust's `{:?}` of a str over every branch. That covers the six named escapes,
    ASCII controls and DEL, Mn, Me, Mc and Lm Grapheme_Extend, Zs, Zl, Zp, Cc, Cf, Co (up to plane 16), Cn,
    noncharacters, printable non-ASCII in planes 0 and 1, and seven ill-formed UTF-8 inputs (a lone continuation, an
    overlong lead, 3- and 4-byte truncations, a surrogate, past U+10FFFF, 0xFF), plus 120 seeded mixes of them.
- **Superseded at part 3b (§4.4):** the escape rule below was rebuilt from the general category and Grapheme_Extend,
  and rustc's recorded escape set showed it wrong on 6 code points. The two bullets that follow are the part-1 record.
- **Two models:** the Python model of `{:?}` (`rustsrc.debug_str`) is written from Rust's `impl Debug for str` and
  `char::escape_debug_ext`. It reads Grapheme_Extend from the committed Unicode 17.0.0 extract and the category from
  Python's `unicodedata`. The Cyrius side reads the category from the stdlib's tables and Grapheme_Extend from
  `src/ucd.cyr`. The rows use only code points assigned by Unicode 6.0, so Python's Unicode version (16.0 here) cannot
  move a row, and `gen.py` fails if one is unassigned.
- **Grapheme_Extend outside Mn and Me:** 160 code points in 49 ranges at Unicode 17.0.0 (61 Mc, 2 Lm, 97 Cf). perl's
  `\p{Grapheme_Extend}` (Unicode 17.0.0) gives the same 160. A writer that used Mn | Me alone would write the 63 Mc and
  Lm code points raw where Rust escapes them.
- **Rust tests:** error.rs's 3 and tests/integration.rs's 4 error-Display tests pass as written, with each text also
  pinned whole (`tests/error.tcyr`, 76 assertions).
- **Surface:** `scripts/surface_parity.py` finds error's 9 public items, 0 missing; the ledger has 7 of 325 Rust tests
  ported and none due unported.
- **Gates:** `scripts/gates.sh` exits 0 in 122 s; the four targets print one parity summary line, and `cyrius test` is warning-free on each.

### 4.2 logging (M1 part 2, 2026-12-02)

- **Rows:** 196, class A, all ok: `logging::init` over 139 `MASTISHK_LOG` forms and the variable unset, and
  `logging::init_with_level` over 14 defaults with the variable unset, read (`debug`), refused (`mastishk=verbose`)
  and empty. Each row is the level the port gives all 16 of mastishk's event targets. gen.py's model of the grammar is
  rasayan 2.0.1's (from its `validate.py`) with mastishk's name; 98 rows are forms the port refuses, noted as such.
- **Against Rust's own filter:** mastishk runs no Rust, so `scripts/oracle/logging_xcheck.py` reads rasayan 2.0.1's
  frozen `logging.tsv`. Its 196 rows are the same forms with rasayan's name, each holding the level Rust's filter gave
  every rasayan target: rasayan's generator compiled logging.rs's statement, which mastishk's matches, against
  tracing-subscriber 0.3.23, which both pin. A form carries over with the crate's name and its prefixes renamed. Pair
  by pair, both forms are read or both refused (0 mismatches), and:
  - 98 forms the port reads give the level Rust gave, every one;
  - 37 refused forms get Rust's level anyway (Rust refuses them too, and both use the default);
  - 61 refused forms differ: misspelled or blank-padded levels and other targets (Rust: OFF), a prefix of the crate's
    name (Rust: that level for every target), per-module directives (Rust: per module), span and field directives,
    and a refused or non-UTF-8 variable over a refused default (port ERROR, Rust OFF). These are ADR 002 row 8's.

  rasayan measured the same split, 135 identical and 61 different.
- **Events:** `tests/logging.tcyr` (108 assertions) pins every helper's text in the shapes mastishk's 64 sites take
  (one to four f64 fields, a `%` text, an integer, a bool, `?` enum names, no field), the gates at each level, and that
  an event allocates nothing at any value (fields of −5e-324 and f64::MAX, whole; a 3,000-byte text, cut at
  `_MSK_EV_CAP`).
- **Fuzz:** `cyrius fuzz --poison --bounds`, 50,000 inputs: `MASTISHK_LOG`'s readers answer in range and never read
  past the bytes; the text writers (`{:?}`, Display, the four error writers) write min(length, room) bytes into a
  builder of random capacity and nothing past it (6,673 inputs read as levels, 4,707 Debug texts cut).
- **Benchmarks** (`cyrius bench`, x86_64): an empty call 3 ns; `_msk_validate_dt` 7 ns; a trace site with its event
  filtered out 5 ns, the same site built and emitted (two f64 fields, to a dropping hook) 1.38 µs; `msk_log_parse` of
  `info,mastishk=debug` 155 ns; `_msk_debug_str("NREM3")` 122 ns; `msk_error_display_level` 1.15 µs (three f64
  Display forms).
- **Rust's `{:?}` of non-ASCII text:** each non-ASCII char costs one `unicode_category` lookup, 1.03 µs on the
  stdlib's hex-text tables. 12 chars, 6 of them non-ASCII, took 7.96 µs with up to two lookups a char. One lookup a char
  (`_msk_debug_raw`) takes 6.20 µs, the floor on those tables. Part 3b's rustc table (§4.4) took it to 0.59 µs.
- **A latent bug fixed:** `surface_parity.py` cut each Rust file at its first `#[cfg(test)]`, and pharmacology.rs has
  an indented one at line 292. It would have checked 34 of pharmacology's 48 public items at M2b. It now cuts at the
  top-level one, as `rustsrc.library_part` does, and so does gen.py's scan of event targets.
- **Gates:** `scripts/gates.sh` exits 0 in 144 s, the cross-check among its steps; the four targets print one parity summary line, warning-free.

### 4.3 json (M1 part 3a, 2026-12-02)

- **Rows:** 20,429, class A, all ok; 16 reader rows accepted under ADR 004 (bayan's filed gaps):
  - writers: serde_json's text of 9,498 doubles, and Rust's Display of the same 9,498. They include specials, every
    power of ten from 1e-30 to 1e30 with its 1.5 multiple, the forms' edges, 3,022 f32 values and 200 of their
    negatives, 4,500 random bit patterns, 1,500 unit draws and 60 exact ties;
  - writers of the other kinds: 149 strings (every ASCII byte, the escapes, UTF-8, mixes), u32, usize (to 2⁶⁴ − 1),
    bool, Option<f64>, `Vec<f64>`, `[f64; 12]` and TransmitterState (the all-f64 struct writer);
  - readers: 1,238 documents. 1,091 are read as an f64: JSON's lexical edges, rounding edges, 520 1.x f32 texts
    (positional and exponent), 300 round trips and 200 long decimals. The rest are read as the other kinds and as
    TransmitterState (field order, unknown and nested members, missing, null, duplicate, sequence form).
- **Exact ties:** in [2⁵⁰, 2⁵¹) the ulp is 0.25, so a double ending in .25 or .75 sits exactly between two 17-digit
  decimals that both read back to it. serde_json picks the even digit and Display rounds up, so the two texts
  differ. gen.py generates 60 such ties (both signs, several binades) and finds each by the exact test.
- **Against serde_json itself:** `json_xcheck.py` runs gen.py's model over rasayan 2.0.1's frozen rows. Those hold
  serde_json 1.0.154's and Rust's own output: rasayan's generator ran them, and both crates pin the same serde_json and
  serde. The kinds mastishk holds cover 19,943 rows, and the model differs on 0. The 177 `char` and `i32` rows are
  skipped, since no mastishk type holds one.
- **The accepted rows** (ADR 004's table): an integer `-0` read as an f64, an Option, a Vec element, a struct field,
  a u32 and a usize (6 rows); integers at or past 2⁶³ as an f64, a usize and an ignored member (7); and a repeated
  key, a lone surrogate and 130-deep nesting, each in an ignored member (3).
- **Tests:** `tests/json.tcyr` has 80 assertions:
  - a refused grow returns -1, never exits, and writes only what fits;
  - the reserve bounds the longest f64 texts, and the buffer never moves;
  - nested reads, and a 1.x document's f32 texts read to the nearest f64;
  - a bit-for-bit round trip;
  - one arena over 10,000 documents;
  - each helper's edges.
- **Fuzz:** the readers join `tests/mastishk.fcyr`. Over 50,000 inputs, every accepted f64 is finite, every string
  valid UTF-8, every bool 0 or 1, and every Vec reads its own length; 1,505 documents read as a TransmitterState.
- **Benchmarks** (x86_64): `_msk_jw_f64(1/60)` 3.35 µs (17 digits by impetus's exact printer); a TransmitterState
  of short values written 2.15 µs, its document parsed and read 3.18 µs.
- **Gates:** `scripts/gates.sh` exits 0 in 143 s, `json_xcheck.py` among its steps; the four targets print one parity summary line (27,141 ok, 16 accepted), warning-free.

### 4.4 debug, and rustc's str escape set (M1 part 3b, 2026-12-02)

- **Rows:** 9,544, class A, all ok:
  - `f64::debug`: Rust's `{:?}` of the 9,498 json doubles (60 exact ties among them, rounded up as Display rounds);
  - seven shapes, each row giving `{:?}` then `{:#?}`: TransmitterState (15 rows), `Option<f64>` (9), `Vec<f64>` with
    0 to 12 entries (6), `Option<TransmitterState>` (4), `Vec<TransmitterState>` (4), `Vec<Option<f64>>` (4) and
    `Option<Vec<f64>>` (4). Together they nest a struct in a tuple in a list, two levels below the top.
- **Against rustc itself:** mastishk runs no Rust. pravash 2.0.0 recorded rustc's Debug output with its Rust generator
  and froze it. `debug_xcheck.py` runs the models over those recordings and finds 0 differences:
  - `rustsrc.debug_f64` over 6,871 doubles;
  - `rustsrc.debug_render` over 35 all-f64 struct rows and 9 FluidParticle rows, in both forms. FluidParticle nests
    a tuple struct (`DVec3(..)`), an integer and an array.

  The Python renderer nests through a PadAdapter, as core does. The Cyrius helpers write each level's indentation
  from its depth, so the two are independent.
- **rustc's escape set, and part 1's rule:** pravash also recorded which code points rustc 1.99.1's `<str as Debug>`
  writes as `\u{…}`: 910 ranges at Unicode 17.0.0, read from rustc char by char. Part 1 had rebuilt that set from the
  general category (Zs, Zl, Zp, Cc, Cf, Cs, Co, Cn) and Grapheme_Extend (Unicode 17.0.0). Over all 1,112,064 non-surrogate
  code points, the rule differs from rustc on 6:
  - rustc escapes the four Hangul fillers, U+115F, U+1160, U+3164 and U+FFA0 (Lo, printable by category);
  - rustc writes U+FF9E and U+FF9F, the halfwidth katakana sound marks, as they are (Lm, Grapheme_Extend in Unicode
    17.0.0).

  So the rule is not rustc's. `src/str_debug_data.cyr` now vendors rustc's own set from pravash's tag 2.0.1
  (`scripts/vendor_str_debug.py`, `--check` in CI and the gates). It replaces `src/ucd.cyr`, the Grapheme_Extend
  extract and ledger row L3. The six code points are among the `error::str::debug` rows (now 170), and every row
  passes.
- **Cost:** a non-ASCII char is one binary search of the 910 ranges, and printable ASCII takes core's own fast path,
  no lookup (`tests/error.tcyr` checks the table escapes none of U+0020–U+007E). `_msk_debug_str` of 12 chars with 6
  non-ASCII: 7.96 µs (part 1) → 6.20 µs (part 2) → 0.59 µs; `"NREM3"`: 122 → 93 ns.
- **Tests:** `tests/debug.tcyr` has 32 assertions: each f64 form's edges (1e-4, 1e16, −0.0, NaN, ±inf, the smallest
  subnormal, a tie), empty structs, tuples and lists, a three-level shape pinned whole in both forms, refused growth,
  and the reserve bound.
- **Benchmarks** (x86_64): `{:?}` of 1/60, 3.50 µs (17 digits); a TransmitterState in `{:#?}`, 2.93 µs.
- **Gates:** every check of `scripts/gates.sh` passes (185 s), `debug_xcheck.py` and `vendor_str_debug.py --check` among them; the four targets print one parity summary line (36,689 ok, 16 accepted), warning-free.

### 4.5 neurotransmitter (M2a part 1, 2026-12-02)

- **Rows:** 2,094, all ok:
  - TransmitterState: `at_baseline`, `stimulate` (12 levels × 12 deltas: ±0, the clamps, ±1e-17, ±inf, NaN),
    `deviation`, and `tick` (53 states × 17 time steps: 0, −0, 0.5 ms to 1 day, 1e30, f64::MAX, the refused
    negatives and non-finites), class C;
  - NeurotransmitterProfile: the Default (49 values), `tick_all` (32 profiles × 17 time steps, class C),
    `fire_dopamine_burst`, `inhibition_ratio` (its guard at 2⁻²³ and one ulp either side, NaN levels), `arousal`,
    `reward_sensitivity` and `plasticity_rate`;
  - five trajectories (class T): a stimulated profile ticked 3,750 times at 16 ms, 3,600 at 1 s, 1,440 at 1 min,
    144 at 10 min and 2,000 at 0.5 ms, every field at the end, bit for bit;
  - the serde documents (27 profile readings, among them a 1.x save without histamine, endocannabinoid and orexin and
    in f32 text, sequence forms of 9 to 14 entries, a null field, a short inner struct, a repeated field, a string
    level), the writers, and the Debug text of both types in both forms.
- **The ticks are 0 ulp.** Every class C row matches the MPFR-evaluated model bit for bit. That is now gated: the
  harness's class C bound had been set only for the four primitives, so until this part a class C row of any other
  function would have been counted as measured. It is 0 for every golden function and -1 only for the stdlib's
  shadow lines.
- **Tests:** `tests/neurotransmitter.tcyr` has 28 assertions: neurotransmitter.rs's 12 tests and tests/integration.rs's
  `test_neurotransmitter_profile_serde_roundtrip` and `test_stress_raises_arousal`, as written, plus the three
  events' text. Surface parity finds all 19 public items.
- **Fuzz:** the profile's reader joins the harness, seeded with the default document: 410 of 50,000 mutated inputs
  read as a profile, every value finite.
- **Benchmark:** `neurotransmitter_tick_all`, 938 ns against Rust's 67.07 ns (14.0×; `docs/benchmarks-rust-v-cyrius.md`).
  The 13 correctly rounded `exp` calls account for about 660 ns of it, at P11's ~51 ns each.
- **The reference checks:** `mpfr_ref.py --check` re-derives the 2,680 primitive rows from MPFR as before. It now counts the module rows built on those primitives (1,450 class C and T), which `gen.py --check` re-derives with the module's model. An `f64::` primitive with no model there still refuses.
- **Gates:** `scripts/gates.sh` exits 0 in 216 s; the four targets print one parity summary line (38,783 ok, 16 accepted), warning-free.

### 4.6 receptor, part 2 (M2a part 2, 2026-12-02)

- **Rows:** 7,050, all ok:
  - the two enums: each variant's Debug (both forms) and serde text, and 78 documents read (each name, the
    `{"Name":null}` form, whitespace and escapes, and serde_json's refusals: another case, an index, `null`, a second
    entry, a non-null value, a trailing byte, an escaped NUL, a lone surrogate). A variant input is its value, and a
    read variant is its value, so no row decodes through the port's own name list;
  - ReceptorState: `new`, and `tick` over 34 edge states (each branch: a turnover time of 0, −5, +inf, NaN, a
    subnormal or f64::MAX; a non-positive or infinite rate; NaN fields; availability one ulp either side of baseline
    and outside 0..=1.5; both crossings) × 7 occupancies × 16 time steps, and 60 seeded states, class C;
  - the tick's pieces alone: `relax` (1,740 rows: every λ branch, +inf, ±0, negative, NaN, f64::MAX), `time_to_reach`
    (480: the `ln` branch, the linear drift, neither) and the EMA factor (58), class C;
  - seven trajectories (class T) from receptor.rs's test scenarios: a day of agonist at 1 min steps, two days of
    withdrawal, three days of antagonism at 10 min, a week at 1 h, 5,000 one-second steps from 1.4 across the
    baseline, 10,000 at 1 s, 1,000 with the clamp at 1.5;
  - ReceptorOccupancies: the Default, `get` per subtype, `add` (every start × delta on GabaA and D2, three on each
    other subtype), `net_of`; the documents (sequence forms of 18 to 20, missing and null fields) and Debug text.
- **The tick is 0 ulp,** pieces and trajectories included: `exp` and `ln` correctly rounded and the operation order
  transcribed give the MPFR model's bits.
- **The index transcription is checked.** ReceptorOccupancies' fields, and ReceptorMap's, are ReceptorSubtype's
  variants in order, and `get` / `field_mut` map each variant to its own field, so the port indexes by the variant's
  value instead of a 19-arm match. `gen.rc_subtypes` reads all of it from the source and refuses to generate if any of
  it differs.
- **Unit enums against serde_json:** `json_xcheck.py` runs `gen.serde_unit` over pravash 2.0.0's 20 recordings of
  serde_json reading its FlowRegime and BoundaryCondition: 0 differences.
- **Tests:** `tests/receptor.tcyr` has 82 assertions:
  - 14 of receptor.rs's 19 tests as written. The 1-second-step tests run in full, 1.2 million ticks; the suite takes
    0.7 s with its compile;
  - each enum member's name, and values outside the enums: `get` reads 0.0, `add` changes nothing, a name is
    `Unknown`, which no reader takes;
  - bit-exact round trips, refused allocations and no events. Surface parity, run with receptor counted: 42 of 51, the 9 missing all ReceptorMap's (part 3).
- **Fuzz:** 1,411 of 50,000 inputs read as a receptor type: every variant in range, every f64 finite.
- **Benches:** one receptor's tick under agonist, 162 ns (one `exp` for the EMA, one for its regime); across its
  baseline, 185 ns. No Rust twin: Rust benches the map, part 3's `receptor_map_tick_occupied`.
- **Gates:** `scripts/gates.sh` exits 0 in 233 s: 45,833 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free. The first run caught `dist/mastishk.cyr` stale (receptor joined `[lib]`); `cyrius distlib --all` regenerated it.

### 4.7 receptor, part 3: ReceptorMap (M2a part 3, 2026-12-02)

- **Rows:** 583 more, all ok (receptor has 7,633):
  - the Default (114 values), `get` and `get_mut` on a seeded map for every subtype, and `is_quiescent` on the
    default map and with each receptor perturbed six ways (an EMA of 1e-300, −0.0 and NaN, availability one ulp
    either side of baseline, another baseline);
  - `tick_all` over 6 maps (the default and five seeded) × 6 occupancy sets (none; the bench's; receptor.rs's test's;
    −0.0, NaN, 1.5, −2 and 1e-300; random signed; sparse) × 11 time steps, refusals included, class C;
  - three trajectories (class T): receptor.rs's `test_receptor_map_tick_all` at 1 min steps for a day, the bench's
    occupancies for 3,600 one-second steps, and a seeded map recovering at zero occupancy for 3 days at 10 min;
  - the documents (a 1.x save without the ten later receptors and in f32 text; a missing required field; sequences
    of 8 to 20; a null or short state; a repeated field; an unknown nested member) and the Debug text in both forms.
- **The Default is read from the source,** each of the ten serde default functions checked to be the function the
  `Default` literal calls for that field, and the defaulted fields checked to be the last ten
  (`_MSK_RECEPTOR_MAP_REQUIRED` = 9 is generated).
- **Tests:** `tests/receptor.tcyr` has 110 assertions with receptor.rs's other five tests (one runs 86,400 map ticks)
  and the map's edges: `get` outside the enum, a change through `get_mut`, a refused dt leaving the map untouched, a
  ticked map's bit-exact round trip and a nine-receptor 1.x document. Surface parity: 51 of 51; the ledger: all 33
  of M2a's due tests ported.
- **Fuzz:** 352 of 50,000 inputs read as a ReceptorMap, every value finite.
- **Benchmark:** `receptor_map_tick_occupied`, 774 ns against Rust's 64.00 ns (12.1×; median of three runs, 719–786
  ns). Five receptors tick (one `exp` each) and share one `exp` for the EMA factor; the other 14 take the quiescent
  fast path.
- **Gates:** `scripts/gates.sh` exits 0 in 316 s: 46,416 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (67 of 68). The first run failed lint and audit on one 121-column comment line in the fuzz harness, rewrapped.

### 4.8 pharmacology, part 1 (M2b part 1, 2026-12-02)

- **Rows:** 3,634, all ok:
  - `hill_equation` (1,980, class C): 15 concentrations × 8 half-maximal concentrations × 7 Hill coefficients × 2
    maxima across the guard's edges (±0, NaN, ±inf, negatives, subnormals, f64::MAX), and 300 seeded cases;
  - `solve_rate_ratio` (326, class C), the root and the iteration count: P4's edges, the Rust test's six x, the edge
    x = 0.98 and one ulp below it, and seeded families in (0, 1), at small x, near 1 and in [0.98, 1);
  - `Absorption::new` (66) and `relative_concentration` (1,024), class C: every branch (Bateman for the six presets'
    Tmax and half-lives, coincident at ke·Tmax ≥ 0.98, instant at Tmax ≤ 0 or NaN, a ramp for an invalid half-life,
    the extremes), each across its time course, Tmax one ulp either side, and non-finite times;
  - the enums, both bindings' documents (the sequence form, a missing field, a wrong-case or numeric variant, the
    `{"Name":null}` form, a repeated field) and Debug text, the private maps and `mean_availability` on seeded
    receptor maps, class A.
- **The maps are read from the source.** `receptor_to_transmitter`, `transmitter_receptors` and
  `transporter_to_transmitter` become tables generated from their `match` arms, each checked to cover its enum, and
  TransmitterTarget is checked to be the profile's twelve transmitters in order, so a target indexes them.
- **A Rust semantic pinned:** `mean_availability` sums with `Iterator::sum::<f32>()`, and current std folds a float
  sum from −0.0 (core's `float_iter_sum_identity` test pins it; earlier releases folded from +0.0), so the port's sum
  starts at −0.0. Only a sum of −0.0s shows it, staying −0.0; one row has one.
- **Tests:** `tests/pharmacology.tcyr` has 46 assertions: the 5 Hill tests, `test_solve_rate_ratio` and
  `test_pk_degenerate_profiles` as written (`f32::MAX` taken both as f32's value and as f64's), the solve's
  documented bound (at most 9 steps for x ≤ 0.98: true over 10,000 x), DrugMechanism's names, the maps outside their
  enums, bit-exact round trips and refused allocations.
- **Fuzz:** 750 of 50,000 inputs read as a binding, every enum in range and every f64 finite.
- **Benches:** `msk_hill_equation` 150 ns (one `pow`); `_msk_absorption_new` cold 543 ns (the solve and two `exp`);
  `relative_concentration` (Bateman) 103 ns. The cache that part 2 ports makes the solve a lookup after the first
  tick.
- **Gates:** `scripts/gates.sh` exits 0 in 242 s: 50,050 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (84 of 85).

### 4.9 pharmacology, part 2: DrugProfile, ActiveDrug, the absorption cache (M2b part 2, 2026-12-02)

- **Rows:** 1,279 more, all ok (pharmacology has 4,913):
  - the six presets, read from the source's constructors (each name, list and value), and DrugProfile's documents:
    2.0's own, a 1.x save without `transporter_bindings`, f32 text, the sequence form (only five entries read, since
    the defaulted field sits before two required ones), a missing or null field, a non-string name, a lone surrogate,
    an unknown variant in a binding, a repeated field;
  - ActiveDrug: `new` over the dose's clamp and the non-finite guard; the PK step (1,055 rows, class C) over each
    preset's course and the degenerate kinds; nine courses (class T): each preset dosed at 0.8 for two days at 1 min,
    and the tests' courses; `is_negligible` one ulp either side of its two thresholds; the occupancies; documents and
    Debug text;
  - the absorption cache: the presets' keys three times over (hits), 42 keys (the 33rd clears it), and ±0 and NaN
    keys (compared by bits), each get's count and profile; and its Debug text, each key the port's u64 bits of an
    f64.
- **The cache never changes a value:** every hit returns the cold solve's bits (rows and `tests/pharmacology.tcyr`).
- **The owned types:** `tests/pharmacology.tcyr` checks a deep clone independent of its source, `ActiveDrug::new`
  emptying the profile it takes, a second drop doing nothing, a profile grown to a hundred bindings, and refused
  allocations (for the name, for the first binding, for a clone) each leaving the value as it was.
- **Tests:** 80 assertions: 12 of pharmacology.rs's 31 tests and tests/integration.rs's `test_serde_drug_profile`.
  Surface parity with pharmacology counted: 37 of 48. Ledger: 53 of 325.
- **Fuzz:** 652 of 50,000 inputs read as a drug, each name valid UTF-8 and each value finite, then dropped.
- **Benches:** a warm cache lookup 75 ns (the 6th of 6 keys); an active drug's PK step 112 ns (two `exp`).
- **Gates:** `scripts/gates.sh` exits 0 in 245 s: 51,329 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 97% (113 of 116).

### 4.10 pharmacology, part 3a: the effect ledger and PharmacologyState's tick (M2b part 3a, 2026-12-02)

- **Rows:** 38 scenario rows (class T), all ok. Each replays a course of ops from a default state and profile
  (administer a profile given in full, run n ticks at dt with or without the profile ticking, `remove_effects`, set a
  profile word, set the 1.1 snapshot) and compares the whole state after: the profile's 49 values, the receptors' 114,
  the ledger's flag and 24 values, the snapshot flag, the PAM multiplier, and each drug's name, concentration, time
  and dose (6,351 values, all at 0 ulp). The courses:
  - receptor.rs's tests' courses, at their own steps where the model stays quick and coarser otherwise (the
    antagonist's three weeks at 10 min, the steady-state SSRI at 1 min with the profile ticking);
  - a profile with every mechanism and a NET binding, a partial agonist above its ceiling, repeat doses interleaved
    with another drug and a `remove_effects` mid-course, the 1.1 snapshot with and without a drug, set extremes of the
    profile;
  - single ticks over the time steps' edges (±0, a subnormal, 1e9, f64::MAX, the refused ±inf and −subnormal) from a
    three-drug state.
- **The model memoizes** its source-derived helpers (the source is frozen) and the absorption solve by its
  arguments' bits, which took a scenario's 3,600 ticks from minutes to 0.3 s; `gen.py --check` shows every earlier
  module's output unchanged.
- **Rust's let-chain in `remove_effects`** (`if let Some(s) = self.legacy_clearance.take() && !drugs.is_empty()`)
  takes the snapshot before testing for drugs, so a snapshot is gone after the first removal even with no drug
  active. Transcribed so, and a scenario covers it.
- **Tests:** `tests/pharmacology.tcyr` has 126 assertions: pharmacology.rs's 17 tests on the state (the
  tick-rate-independence test at 0.1 s steps, 36,000 ticks; the antagonist's 73,440), refused allocations for the cache
  and for a drug, a deep clone ticking on its own, a second drop, the two events' text, and a thousand ticks that
  allocate nothing from the owner (a counting allocator) or the global heap (`alloc_used`).
- **Benches:** `pharmacology_tick_3drugs` 4,419 ns (16.3× Rust) and `pharmacology_tick_idle` 219 ns (10.5×). The idle
  tick has no transcendental, so its cost is calls; `#inline` on the ledger's address helpers and the quiescence
  check written out took idle from 318 ns and three drugs from 4,911 ns (`docs/benchmarks-rust-v-cyrius.md`).
- **Gates:** `scripts/gates.sh` exits 0 in 281 s: 51,367 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (122 of 124).

### 4.11 pharmacology, part 3b: PharmacologyState's serde and Debug (M2b part 3b, 2026-12-02)

- **Rows:** 36 more, all ok (pharmacology has 4,987): five states built by scenarios (the default, one drug, three
  drugs mid-course, a state holding a 1.1 snapshot, a profile with odd fields) written and shown in both Debug forms,
  and 26 documents read. The documents: 2.0's own; a 1.1 save (no `applied`, a `clearance_snapshot`), with the
  snapshot null or short; the ledger short, without `active`, without its multipliers, as a sequence of 3 or 2; no
  `gaba_pam_cache` or a null one; unknown `absorption` and `legacy_clearance` members; null drugs; no receptors; a
  numeric `active`; the sequence form of 1 to 6; `{}`, `[]`, `null`.
- **The serde attributes are read from the source** (`default`, `default = "…"`, `rename`, `skip_serializing`,
  `skip`), and the model refuses to generate if the written or read keys differ from the port's lists.
- **Debug shows the cache:** its entries in insertion order, each key the port's u64 bits of an f64 (ADR 002 row 1),
  so the model now tracks the cache's bookkeeping; no value depends on it.
- **Tests:** `test_legacy_save_mid_drug_restores_clearance` (a 1.1 save built by hand, read, ticked: clearance
  reduced once, and the snapshot never written back) and `test_serde_roundtrip` (with a three-drug state read back to
  the same bytes, its cache empty). pharmacology joins the PORTED lists: surface parity 48 of 48, every due test
  ported.
- **Fuzz:** 339 of 50,000 inputs read as a PharmacologyState, each dropped again.
- **Gates:** `scripts/gates.sh` exits 0 in 257 s: 51,403 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (127 of 129). Before it: one run failed lint and audit on four long lines (rewrapped), and two runs caught a Wine-truncated PE log under load (load average 4–5): once `tests/json.tcyr` printed nothing and once the parity replay stopped after its math module, each exiting 0. The gates' summary checks exist for exactly this (gates.sh's header); the PE step then passed 5 of 5 full runs and 24 of 24 single-file runs on its own, and in the run above.

### 4.12 hpa (M3 part 1, 2026-12-02)

- **Rows:** 1,878, all ok: A 155, B 670, C 1,026, T 27.
  - **Class C at 0 ulp:** `decay` over 18 dt edges × 16 τ edges (288 rows: dt ≤ 0, NaN, ±inf; τ ≤ 0, NaN, subnormal,
    infinite), and `tick` over 41 seeded states × 18 dt edges (738). The states include the degenerate kinetics of
    the Rust test, cortisol exactly at each load threshold and one ulp below, NaN and infinite fields, a negative
    pituitary feedback and a negative half-saturation (the guard floors it).
  - **Class B:** `per_second`, `rate`, the two load rates, `scale_load_timescales` (every factor edge, ignored ones
    included), and `stress` (540 rows).
  - **Class A:** the Defaults, the derived PartialEq (26 rows: every field one ulp off, NaN fields, ±0), the two
    predicates at their thresholds, both types' documents and Debug text.
  - **Class T, 27 scenarios:** each a start state and ops (stress, n ticks, n × stress-then-tick, a peak scan), the
    whole state after. They cover every Rust test's run and the 66 min half-life in one step and in 3,960. They also
    cover allostatic load over ten days of stress at 600 s steps then thirty days at 3,600 s, the acute response's
    peak (×2.05 at 46.5 min, 1 s steps over 5 h), a stressor's first ten minutes at 0.5 ms, 16 ms, 0.5 s, 1 s, 60 s
    and 600 s, and refused steps mid-run.
- **The model checks the Rust tests' claims at f64:** each assertion of hpa.rs's 17 tests holds on the model before
  the port ran, and `tests/hpa.tcyr` asserts them on the port.
- **serde:** the attributes are read from the source: `#[serde(default)]` on HpaKinetics' container (so `{}`, `[]`
  and any short sequence read as defaults, which is why 6,428 of the fuzz harness's 50,000 inputs read as an HPA
  type), and on HpaState's last two fields. The 1.x saves of `test_old_save_gets_default_kinetics` are rows.
- **Events:** a refused tick emits only the refusal's DEBUG event (ADR 002 row 2), not the tick's TRACE; a zero `dt`
  traces, as Rust's event comes before its early return.
- **Gates:** `scripts/gates.sh` exits 0 in 504 s at a load average of ~20 (other projects' runs): 53,281 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (145 of 147); surface parity hpa 16 of 16, the ledger 91 of 325 with every due test ported. Its bench lines ran 1.6–2.4× slow under that load; the `hpa_tick` twin, re-measured quiet at the start of part 2, is 329 ns (11.3×).

### 4.13 chronobiology (M3 part 2, 2026-12-02)

- **Rows:** 6,281, all ok: C 5,427, B 751, A 82, T 21.
  - **The 24 h waveforms at 1 min** (the plan's grid): the melatonin, temperature and cortisol curves at 1,440 hours
    each, plus edges (each peak and one ulp before it, ±24, ±1e6, ±inf, NaN); the cortisol curve also at 288 points
    of a 23:00 wake (its window crossing midnight) and 60 random (hour, wake) pairs. Class C at 0 ulp: `cos` and `exp`
    by MPFR, π the f64 nearest.
  - **`wrap_24`** (class B): every boundary of its three one-period branches (0, 24, −24, 48 and one ulp around each),
    −1e-17 (x + 24 rounds to 24, then wraps to 0), far-off values through `rem_euclid`, ±inf and NaN, and the Rust
    test's grid of k · 0.137.
  - **The Rust tests' extremes** (class T, 2,400 hours each): the CAR at +62.6% over the waking level 36 min after a
    07:00 wake, following the wake (5:00 and 10:00 peaks 5 h apart), the temperature nadir at 04:30 and peak at
    18:00, the melatonin peak at 03:00. These are the plan's references (Clow 2004, Stalder 2016, Baehr 2000).
  - **13 scenarios** (class T), each tracking the highest melatonin, lowest temperature and highest cortisol with
    their tick index:
    - a dark day at 1 min, and an hour at 1 s then a day in quarter hours;
    - a week at 1 min;
    - a night in the dark, then a wake at 08:00 into bright light;
    - photoperiod and light set past their limits;
    - a phase of 10⁹ h, and refused steps.
- **The model checks the Rust tests' claims at f64:** each assertion of chronobiology.rs's 16 tests holds on it,
  among them the waveforms' continuity (the largest step over 4,800 points is 0.0049) and `wrap_24` against
  `rem_euclid` on the whole grid.
- **Fuzz:** 296 of 50,000 inputs read as a CircadianState.
- **Benches** (quiet, medians of three; `hpa_tick` at 330–333 ns as the control): a CircadianState tick at 1 min, 353 ns at 08:00 (the cortisol decline's `cos`, the CAR's `exp`, the temperature rise's `cos`; melatonin flat) and 306 ns at 02:00 in the dark (two `cos`); the cortisol curve alone, 173 ns.
- **Gates:** `scripts/gates.sh` exits 0 in 292 s: 59,562 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (157 of 159); surface parity chronobiology 11 of 11, the ledger 108 of 325 with every due test ported.

### 4.14 sleep (M3 part 3, 2026-12-02)

- **Rows:** 2,271, all ok: B 1,404, C 651, A 185, T 31.
  - **`tick_adenosine`** (class C at 0 ulp): 31 states (awake and in each stage; adenosine at 0, 1, NaN, ±inf, −0.5
    and 2; debts and totals at NaN and −0) at 21 `dt` (0, −0, 1 min, 1 s, 60 fps, 1–1,000 h, 10³⁰, MAX, the
    subnormal, the refusals). Process S's `exp` by MPFR.
  - **The thresholds, each at its value and one ulp either side** (`next_transition`, class B): NREM1's 0.1 h, the
    post-NREM3 return's 0.15 h, the opening NREM2's length at 17 pressures × 7 cycle counts (the 1-min NREM3
    threshold's pressure and the one below it, the floor, the NREM3 cap's pressure, NaN, ±inf; cycles 0–7 and
    2³² − 1), NREM3's at each pressure, REM's at 15 cycle counts (the 0.6 h cap from the fourth cycle). 472 rows.
  - **The transition loop** (`tick_stage_transitions`, class B, with the transitions made): 32 states from a night
    and random ones at 19 `dt`; the 64-transition cap at the step that makes the 64th transition and the one that
    would make the 65th, ±1 ulp, each followed by a subnormal step.
  - **31 scenarios** (class T), each night tallying its transitions, the hours in each stage, NREM3's and REM's hours
    by cycle and the stage sequence, as the Rust tests' `night()` does:
    - every Rust test's run (one 7.5 h step against 450 minutes; 2 h and 8 h in the stages-first order; nights from
      0.62, 0.85 and 0.4; the sequence's 4 h);
    - full nights from 0.62 at 1 s, 1 min, 5 min, 15 min, 30 min, 1.5 h and one 8 h step, and at 0.1 h stages-first;
    - nights from 0.2, 0.0 and 1.0; two 16 h / 8 h days at 1 min, five in quarter hours, 40 h awake then 10 h asleep;
    - the stage set as a field, a 1,000 h step at the cap, refused steps.
- **The model checks the Rust tests' claims at f64:** each assertion of sleep.rs's 21 tests holds on it. A night
  from 0.62 at 1 min: N2 55.4%, N3 18.3%, REM 25.0%, five cycles, NREM3 in cycles 1–3 only (45, 31 and 12 min), REM
  10 → 36 min; the sequence N1 N2 N3 N2 REM N2 …; deprivation (0.85) 27.1% N3, short pressure (0.4) 5.8%. One
  7.5 h step and 450 one-minute steps both end at five cycles.
- **Not in the rows:** an integer `-0` in a SleepState document. bayan reads it as +0 (serde_json: −0.0 for an f64, a
  refusal for the u32); the json module's reader rows map that filed gap (ADR 004), and serde_json never writes one.
- **Fuzz:** 569 of 50,000 inputs read as a SleepState, each with a variant stage, a u32 cycle count and a 0 / 1 flag.
- **Benches** (no Rust twin; medians of seven runs at a load of ~3 from other projects, `hpa_tick` at 332–340 ns as
  the control against its quiet 329–336): `tick_adenosine` awake at 1 min, 81 ns (one `exp`); a 1-minute night step,
  `tick_adenosine` then `tick_stage_transitions` in NREM3 with no transition due, 118 ns; one 7.5 h step through 18
  transitions, 571 ns (~30 ns a transition).
- **Gates:** `scripts/gates.sh` exits 0 in 284 s: 61,833 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 98% (177 of 179); surface parity sleep 22 of 22, the ledger 131 of 325 with every due test ported. (An earlier run lost `tests/json.tcyr`'s output under wine at load ~4, the truncation §5 step 8 warns of; the target passed alone twice, then the whole run.)

### 4.15 inflammation, gut_brain and autonomic (M3 part 4, 2026-12-02)

- **Rows:** 2,322, all ok: inflammation 868 (C 640, B 169, A 45, T 14), gut_brain 720 (C 600, B 66, A 45, T 9),
  autonomic 734 (C 620, B 61, A 44, T 9).
  - **Each tick** (class C at 0 ulp: the `exp`s by MPFR): 30–32 states (the Default, each field at 0, 1, past its
    range, NaN, ±inf and −0, the cytokine level at the resting 0.05 ±1 ulp, 20 random) at 20 `dt` (0, −0, 0.5 ms,
    60 fps, 1 s to 1 d, 10⁷, 10³⁰, MAX, the subnormal, the refusals).
  - **`balance`'s guard** (class B): the total at f32::EPSILON, one ulp either side, split over both branches; NaN,
    ±inf, MAX and subnormal totals.
  - **Scenarios** (class T), each scan tracking the tracked fields' peaks and the minute that first reached each, as
    the Rust tests' folds do: inflammation's 72 h time course (the cytokine peak 0.369 at 2.7 h, sickness 0.524 at
    8.15 h, 0.003 at 72 h), 48 h at rest, the 6 h + 42 h decay, an hour at 60 fps, repeated infections, refused
    steps; gut-brain and autonomic relaxations at 60 fps, 1 s, 5–60 s and one long step, refused steps.
- **The model checks the Rust tests' claims at f64:** each assertion of the 13 tests holds on it.
- **An observation on 1.3.0's design (not a port difference):** the inflammation cascade is not `dt`-independent at
  long steps. Each stage relaxes toward a target taken from the start of the step, so after a full infection, sickness
  at 6 h reads 0.4781 at 60 fps and at 1 s (3.8e-5 apart), +0.23% at 1 min, +2.2% at 10 min, +11% at 1 h and +59% in
  one 6 h step. BrainState sub-steps at 1 s by default (M6), where the effect is 3.8e-5. The port transcribes it; the
  rows pin each step size's values.
- **Fuzz:** 1,339 of 50,000 inputs read as one of the three states.
- **Benches** (no Rust twins; medians of three at load ~3, `hpa_tick` at 337–342 ns as the control against its quiet
  329–336): an InflammationState tick at 1 min an hour after `infect(0.8)`, 248 ns (four `exp`s); a GutBrainState
  tick at 60 fps, 127 ns (two); an AutonomicState tick at 60 fps, 90 ns (one). The cost tracks the `exp` count:
  about 55 ns each, plus 15–35 ns for the rest of the tick.
- **Gates:** `scripts/gates.sh` exits 0 in 325 s: 64,155 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (203 of 205); surface parity inflammation 9 of 9, gut_brain 8 of 8, autonomic 7 of 7, the ledger 144 of 325 with every due test ported.

### 4.16 regions, part 1 (M4 part 1, 2026-12-02)

- **Rows:** 6,965, all ok: C 2,880, B 3,795, A 259, T 31. By state: PfcState 1,255, AmygdalaState 1,778,
  HippocampusState 1,189, BasalGangliaState 1,507, CerebellumState 1,236.
  - **Each tick** (class C at 0 ulp): 27–30 states (the Default, fields at 0, 1, past their ranges, NaN, ±inf and
    −0, each state's branch points, 20 random) at the 20 `dt` of the M3 part 4 states.
  - **Each action** (class B): 16 of the states × 17 arguments (0, −0, the tests' values, past 1, negatives, MAX,
    ±inf, NaN, the subnormal), so every `min` / `max` bound and its NaN case is crossed. **Each reading** over every
    state (`is_habitual` class A).
  - **Branch points:** the cerebellum's consolidation, which runs only while the decayed error is below 0.2 (at 0.2
    and ±1 ulp), and `is_habitual`'s 0.6 (±1 ulp).
  - **31 scenarios** (class T): every Rust test's run (1,000 s of fatigue recovery; 20 threats with 5 s between them;
    100 s of threat decay; 50 s of error decay; …), each region at 60 fps for 60 s, repeated actions, refused steps.
- **The model checks the Rust tests' claims at f64:** each assertion of the 26 tests holds on it (habituation reaches
  0.777 after the 20 threats).
- **Benches** (no Rust twins; medians of three at a load of ~3.5, `hpa_tick` at 341–347 ns as the control against
  its quiet 329–336): a PfcState tick at 60 fps after `exert_control(0.6)`, 252 ns (four `exp`s); an AmygdalaState
  tick after `perceive_threat(0.8)`, 239 ns (four); a CerebellumState tick from the default, 210 ns (three).
- **Fuzz:** 469 of 50,000 inputs read as a region state.
- **Gates:** `scripts/gates.sh` exits 0 in 325 s: 71,120 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (261 of 263); surface parity 0 missing (regions scheduled until part 2), the ledger 170 of 325 with every due test ported.

### 4.17 regions, part 2 (M4 part 2, 2026-12-02)

- **Rows:** 9,268 more, all ok (regions: 16,233): C 6,980, B 2,012, A 251, T 25. By state: RewardCircuitState
  1,234, LocusCoeruleusState 1,820, RapheState 2,634, AccState 1,138, InsulaState 2,442.
  - **The multi-argument ticks** (class C at 0 ulp), over the first ten states: `tick_toward` at six resting rates
    (NaN and negative among them) × 11 `dt`; the raphe's `tick` at eight serotonin levels × 11 `dt`, and
    `tick_with_autoreceptor` at four levels × seven availabilities (±0, negative, NaN, +inf) × six `dt`, which cross
    the target's clamp at both bounds; the insula's `update_from_body`, which Rust does not validate, at negative,
    infinite and NaN `dt` (where `1 − exp(−0.1 · dt)` is −inf, 1 or NaN).
  - **The actions and readings** as in part 1 (`is_craving` at 0.4 ±1 ulp), and 25 scenarios (class T): the reward
    tests' runs, the LC's burst at 60 fps and at 0.1 s, a night's LC toward a sleeping rate, the raphe at full and
    desensitized autoreceptors (the SSRI-lag direction), refused steps.
- **The model checks the reward circuit's 4 tests at f64.** The other four regions have no Rust tests; the rows are
  their reference, and `tests/regions.tcyr` checks `tick` against `tick_toward` and `tick_with_autoreceptor` bit for
  bit.
- **Fuzz:** 1,371 reads of 50,000 inputs by the ten region readers.
- **Benches** (no Rust twins; medians of three at a load of ~3.3, `hpa_tick` at 338–343 ns as the control): a
  LocusCoeruleusState tick at 60 fps after `fire_phasic(1.0)`, 130 ns (two `exp`s); a RapheState
  `tick_with_autoreceptor` at 60 fps, 73 ns (one).
- **Gates:** `scripts/gates.sh` exits 0 in 308 s: 80,388 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (311 of 313); surface parity regions 99 of 99, the ledger 174 of 325 with every due test ported. Two earlier runs at a load of 4–7 lost suites' output under wine (receptor, error, hpa and the smoke suite, none changed here: the truncation §5 step 8 warns of); wine passed alone three times, then the whole run passed in a quiet window. The first run also caught a duplicate local in the new benches.

### 4.18 dmn and eeg (M4 part 3, 2026-12-02)

- **Rows:** 2,606, all ok: dmn 2,000 (C 1,370, B 575, A 45, T 10), eeg 606 (C 450, A 120, B 32, T 4).
  - **dmn's branch points, each side:** `update_rumination` at valences −0.7, −1, 0.5, 0, −0, −subnormal, NaN, −inf
    and 2 against DMN activations at 0.5 and one ulp either side (the spiral needs `valence < 0 && dmn > 0.5`);
    `tick` at depths −0 (left as it is: `!= 0.0` is false) and NaN (faded: NaN `!= 0.0` is true).
  - **eeg's `dominant_band`** (class A) on all-equal powers (Gamma, the last), two tied maxima (the later), NaN in the
    first, second and last positions, all NaN (Gamma), ±0 mixes and infinities: std's `max_by` keeps the running best
    only when it compares Greater, and `partial_cmp`'s None reads as Equal.
  - **`tick_toward`** (class C) over five targets (one with NaN, one with ±inf and −0) × nine `dt`.
  - **Scenarios** (class T): every Rust test's run (60 s of meditation then 30 min of fading; 20 s of meditation;
    100 s toward deep sleep), plus 60 fps runs and refused steps.
- **The model checks the Rust tests' claims at f64:** each assertion of the 13 tests holds on it (60 s of meditation
  reach a depth of 0.9967).
- **Fuzz:** 3,733 reads of 50,000 inputs by the twelve region, DMN and EEG readers.
- **Benches** (no Rust twins; medians of three at a load of ~5.5, `hpa_tick` at 344–390 ns as the control; each
  read the same in all three runs): a DmnState `meditate` then `tick` at 1 s, 96 ns; an EegState `tick_toward` at
  60 fps, 89 ns (one `exp` each).
- **Gates:** `scripts/gates.sh` exits 0 in 304 s: 82,994 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (338 of 340); surface parity dmn 11 of 11 and eeg 17 of 17, the ledger 188 of 325 with every due test ported.

### 4.19 circuit (M4 part 4, 2026-12-02)

- **Rows:** 2,811, all ok: C 2,640, A 125, B 24, T 22.
  - **The population step** (class C at 0 ulp): 24 states (τ 0.5, 0.1, 0, −0.5, NaN, +inf, the subnormal and 1e-300
    among them; rates and resting rates at NaN, ±0 and past 1) × 10 inputs (±0, NaN, ±inf, past 1) × 11 `dt`.
    `tau > 0` decides the path: τ ≤ 0 and NaN follow the target at once (α = 1), and a subnormal τ gives
    `exp(−inf) = 0`, the same α by another road.
  - **InvalidCircuit's reason** (class A), its indices printed as usize.
  - **22 circuits** (class T): every Rust test's, the integration round trip's, Rust's two bench circuits (one tick,
    and 60 s at 60 fps), a 33-population ring and the 40-population heap path, Hebbian runs that saturate at ±1 with
    signs kept and a zero weight taking its source's sign, gains 0, −1, NaN and +inf, self-synapses, NaN and −0
    weights, and hand-built synapses with indices 7 and −3 (skipped by the tick and by Hebbian learning).
  - **Documents** for the three types: names with escapes and a lone surrogate (refused), a usize index at i64::MAX,
    negative and fractional indices (refused), sequences, duplicates, a populations vector holding `{}` (refused).
- **The model checks the 16 tests' assertions at f64.**
- **A harness defect, not a port one:** the first replay failed 1,998 rows because the harness added byte offsets to
  typed pointers, which step whole structs (CLAUDE.md's `p + n` rule). The library was right; the harness reads
  through untyped words now.
- **Fuzz:** 428 reads of 50,000 inputs by the three circuit readers; each accepted circuit is dropped again.
- **Benches** (medians of three at a load of ~4.3, `hpa_tick` at 345–348 ns as the control): the twins
  `circuit_tick_4pop_5syn` 1,207 ns against Rust's 95.22 ns (12.7×), `circuit_tick_32pop_64syn_inplace` 3,120 ns against 166.16 ns (18.8×). The first is the clone (word-at-a-time copies since this part, ledger L4: it was
  2,425 ns on the byte loops) and five `exp`; the second is 32 `exp` calls, 31 on the same argument.
- **Gates:** `scripts/gates.sh` exits 0 in 326 s: 85,805 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (372 of 374); surface parity circuit 22 of 22, the ledger 205 of 325 with every due test ported. An earlier run at load ~4 lost five unchanged suites' output under wine (the known truncation) and caught a bench helper that had displaced `main`'s doc comment; wine passed alone, and the final run passed whole.

### 4.20 spiking, part 1: the neurons and the rules (M5a, 2026-12-03)

- **Rows:** 5,069, all ok: C 3,176, B 1,736, A 119, T 38.
  - **The Izhikevich step** (class B): `euler_step` over 24 neurons, the four presets and v at 29, 30 and just below
    30, NaN, +inf and 1e154 among them, × 6 inputs × 5 steps. The tick (class B) covers 12 neurons × 4 inputs × 20
    `dt`, across the fast path (0.5 and the doubles either side), the whole-step count and the remainder (1.3, 7.25),
    ±0, −1, the subnormal, NaN and ±inf. Each tick row carries the Euler steps taken, so the sub-step loop is checked
    by count as well as by bits.
  - **The LIF tick** (class C at 0 ulp, the `exp` by MPFR): 28 neurons × 6 inputs × 17 `dt`. The neurons reach the
    refractory split's edges (a remainder of 0.5, 1.5 and 2.0 against `dt` 1.5 and the doubles either side), a
    refractory period of 0, NaN, +inf and −1, and τm at 0, −3, NaN and 2⁻²⁴ (all floored to 2⁻²³). The `dt` grid
    includes 1000, 1e30, ±0, −1, NaN, +inf and the subnormal.
  - **BCM:** `update_threshold` (class C) over 8 rules × 5 activities × 8 `dt`, τθ at 0, −5, NaN and +inf among them;
    `weight_change` (class B).
  - **38 firing runs** (class T): each Izhikevich preset at inputs 0, 5, 10, 14 and 20 for 1 s at 0.5 ms; LIF at
    six inputs; the Rust tests' runs; 1 s of LIF at 16 µs steps (62,500 ticks); and 7 ms LIF steps against a 2 ms
    refractory period. Each row carries the spike count and the first and last spike's tick.
  - **Documents** for the six types: the externally tagged SpikingNeuron (a bare name, another key and a second
    entry refused), 1.x LIF saves without the refractory fields, and synapses with reordered keys, a missing delay,
    and an index below 0 or written `0.0` (each refused but the first).
- **The model checks the 13 tests' assertions at f64:** 16 regular-spiking spikes in 500 ms at I 14, 87 LIF spikes in
  200 ms under the 2 ms refractory period (667 without it), BCM's θ at 0.80999 after ten 1 s slides, and 20,000,000
  Euler steps for `dt` 1e7 ms. The Cyrius suite asserts the same counts.
- **The harness:** the replay first warned "large static data" when its static buffers passed the compiler's 131,072
  bytes; the three largest (1,544, 1,264 and 912 bytes) are now allocated once on the heap.
- **Fuzz:** 1,601 reads of 50,000 inputs by the six spiking readers, every accepted SpikingNeuron a variant.
- **Benches** (medians of three quiet runs, load ~2.2, the `hpa_tick` control at 330–331 ns; no Rust twin): an
  Izhikevich tick at 0.5 ms 36 ns, at 16 ms 732 ns (32 sub-steps, ~23 ns each), a LIF tick at 0.5 ms 59 ns. The
  same runs re-measured six twins recorded under load, each lower (`neurotransmitter_tick_all` 938 → 774 ns, 11.5×);
  the record (`docs/benchmarks-rust-v-cyrius.md`) now carries the quiet figures.
- **Gates:** `scripts/gates.sh` exits 0 in 351 s: 90,874 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64,
  one parity summary across them, warning-free; function coverage 99% (417 of 419); surface parity 0 missing
  (spiking is scheduled until M5b completes it), the ledger 218 of 325 with every due test ported. The run before it
  failed only the PE probes P1 and P4: wine wrote no output at a load of ~6. Both were identical to the reference
  when rerun alone (40,619 and 100,018 lines), and the whole run then passed.

### 4.21 spiking, part 2: the network's tick (M5b part 1, 2026-12-03)

- **Rows:** 55 more, all ok (spiking now 5,124: C 3,176, B 1,736, A 138, T 74).
  - **Reasons** (class A): add_synapse's, set_input's (the index first, then a non-finite current, printed as Rust's
    Display prints `NaN`, `inf`, `-inf`) and set_inputs'. Indices are usize, so −1 prints as 18446744073709551615.
  - **36 networks built and run** (class T). Each row is an op stream: add, push or replace neurons, add or push
    synapses, set or clear inputs, set the rule or the clock, tick. Each op's result is checked, then the full state:
    neurons, synapses, spike times, last spikes, inputs, currents, the heap's backing array in index order, the
    clock and the rule. Each tick op also records the spike count and an FNV-1a digest of every tick's spike indices,
    so the spike indices are class A over the whole run.
  - **Covered:** every Rust test's network and the integration test's driven run; Rust's two bench networks for 10⁴
    ticks (the idle one fires its ten kicked neurons once; the driven one fires 11,060 times, ~1.1 a tick); a 0.3 ms
    delay at dt 0.1, where the accumulated clock 0.30000000000000004 passes the arrival only through the 1e-9
    tolerance; delays of 0.5 ± 1e-9; negative, NaN, −0, subnormal and +inf delays (max(0) makes the first ones 0;
    +inf stays in flight); equal arrivals ordered by synapse index; NaN and +inf clocks (every arrival compares as
    due); `dt` 0 and −0 accepted, NaN and +inf refused mid-run; STDP's window edges, NaN and non-positive time
    constants, NaN and −0 weights and both clamps; directly pushed neurons and out-of-range synapses.
- **The model checks the 16 network tests' and the integration run's assertions at f64** (17 of 17): the
  regular-spiking neuron at I 10 fires at 21 Hz, the driven recurrent network fires 348 times in its last second,
  and the clock reaches 2e7 + 4 ms exactly.
- **STDP's shortcut, and the test that guards it.** The first version's pass cost ~20 ns a synapse (55 under load).
  Two exact changes took it from 6.14 to 2.96 µs for 300 synapses, and the driven network's tick from 10.6–11.5 to
  8.5–9.0 µs (the idle one's 5.70–5.77 → 5.32 µs, with hoisted buffer pointers and the neuron step dispatched
  directly), old against new in one quiet process, the end states identical:
  - a synapse is skipped unless exactly one of its neurons spiked at `now` (Rust's two arms give dw = 0 otherwise);
  - the tick's spiked flags answer "spiked at `now`" unless the clock stood still (an older spike time equals `now`)
    or is NaN, when every spike time is compared.

  Three scenarios stop the clock under STDP: set back, absorbed (2e7 + 1e-12 is 2e7) and NaN. A build with the
  fallback removed fails the first two, so the corpus would catch a wrong shortcut.
- **Fuzz:** set_inputs and set_input on a three-neuron network, each input's words as currents: 3,504 accepted of
  50,000, every refusal leaving the currents as they were.
- **Benches** (medians of three at a load of 2.4–3.6, the `hpa_tick` control at 332–342 ns): the twins
  `spiking_network_100n_300syn_tick_0_5ms` 5,402 ns against Rust's 350.39 ns (15.4×) and
  `spiking_network_100n_active_tick_0_5ms` 8,993 ns against 850.04 ns (10.6×). The quiet network is its neuron steps:
  ~4.7 µs of 5.4. In the driven one, the 40 LIF neurons share one `exp` argument a tick (−0.05), so the open `exp`
  cache would save 39 of its 40 calls, ~1.7 µs.
- **Gates:** `scripts/gates.sh` exits 0 in 356 s: 90,929 rows ok and 16 accepted on ELF, `--bounds`, PE and aarch64,
  one parity summary across them, warning-free; function coverage 99% (436 of 438); surface parity 0 missing
  (spiking stays scheduled until part 2 adds the network's serde and Debug), the ledger 237 of 325 with every due
  test ported. The run before it failed only the PE probe P8: wine wrote no output at a load of ~6. Rerun alone it
  was identical to the reference (22,241 doubles, 12,444 f32 texts, 0 differences), and the whole run then passed.

### 4.22 spiking, part 3: the network's serde and Debug (M5b part 2, 2026-12-03; M5 done)

- **Rows:** 86 more, all ok (spiking now 5,210: C 3,176, B 1,736, A 156, T 142).
  - **`to_json` and `debug`** (class A, 9 each): the empty network; Rust's in-flight test network; an external
    current; a spread of delays with several spikes in flight; the driven 20-neuron network after 200 ticks; a pushed
    neuron with a negative raw synapse index (written as its u64); NaN weights, +inf delays and a NaN clock (serde_json
    writes `null`); −0 values and an odd STDP rule.
  - **Reloads** (class T, 9 runs): the network written and read back mid-run, then run on. Rust's three serde tests
    are among them. For each that reads back, the model asserts that the run ends exactly as the same run without the
    reload, so the JSON carries the whole state (`spiked` aside, which the next tick rebuilds). Two are refused: an
    +inf arrival and a NaN clock are written as `null`, which no f64 reads, and the network is kept.
  - **Documents read, then ticked once** (class T, 59): three the port wrote and 56 hand-made.
    - The clock: mirror equal (`2e7 + 0.25` against `2e7` reads the f64 clock); edited (`1234.5` against `0.0`, a
      reset, reads the mirror; `2e7 + 1.5` rounds to another f32); absent (`-0.0` and `1e-50` give +0.0, as 1.3.0's
      default 0.0 clock does); and the f32 overflow midpoint, whose f32 is +inf.
    - The defaults (no `external`, no `in_flight`, no `clock_ms`, `stdp` absent or `null`), the 10-entry sequence
      form and its 9- and 11-entry refusals, events in sequence form, and a heap rebuilt from an unordered array.
    - Mismatched lengths and out-of-range indices, which the tick brings into step and skips. Unknown keys,
      `spiked` among them. Integers as f64s. 28 refusals.
- **The clock rule is pinned.** A build whose reader takes `clock_ms` whenever it is present, D13's first wording,
  fails 5 rows: the reset, the other-f32 mirror, both absent cases and the overflow midpoint.
- **Tests:** spiking.rs's three serde tests, so 32 of 32 are ported (the ledger 240 of 325). Added: the clock through
  serde, a byte-identical rewrite, Debug's tail, and refused allocations (the reader refused at each of its seven
  buffers in turn, -1 each time, then read).
- **P5, the network half** (`scripts/probes/p5_soak.cyr`, ELF in the gates): Rust's active bench network warmed up for
  10⁴ ticks on the freelist, then 10⁶ ticks on a test allocator that refuses everything. Every tick Ok, 0 allocations
  attempted, 0 bytes of global-heap growth, all eight capacities unchanged. 1,100,678 spikes, at most 120 in flight
  against a heap capacity of 600 events; 9.1 µs a tick. ~18 s on this machine. BrainState's half comes at M6.
- **Fuzz:** the network reader on every input: 389 of 50,000 read, each with valid kinds, presence words, a finite
  clock and a valid heap, and each ticked Ok with its buffers brought into step.
- **Surface parity:** spiking 53 of 53. `SpikingNeuron` and its variants are MAPPED to the tagged struct, the kind
  enum's members and the constructors (ADR 002 row 10).
- **Benches** (no Rust twins; medians of three at a load of 2.5–2.7, the `hpa_tick` control at 331–337 ns): Rust's
  active 100-neuron network, settled, written as JSON in 1.967 ms (1.942–1.977) and read back in 1.487 ms
  (1.462–1.494). The document holds ~1,600 doubles, ~1.2 µs each on average for the write (most are short, as `-65.0`). The tick
  twins measured 5,337 and 8,915 ns, within noise of part 1's 5,402 and 8,993.
- **Gates:** `scripts/gates.sh` exits 0 in 368 s on its first run: 91,015 rows ok and 16 accepted on ELF, `--bounds`,
  PE and aarch64, one parity summary across them, warning-free; function coverage 99% (441 of 443); P5 on ELF with 0
  allocations attempted; surface parity 0 missing (spiking 53 of 53), the ledger 240 of 325 with every due test
  ported.

### 4.23 coupling (M6 part 1, 2026-12-03)

- **Rows:** 15,555, all ok (C 12,899, B 2,532, A 106, T 18). Each row carries only the fields its function reads, and
  reports the fields it moves.
  - **One step** (class C where an `exp` is taken: the sleep, circadian, DMN and region couplings; class B for
    `compute_circuit_gain`, the composites and the amygdala → HPA coupling): every function over its inputs' edges.
    These are NaN, ±inf, −0, subnormal and huge values; `dt` of 0, −0, −1, NaN, ±inf, a subnormal and 10³⁰; rumination
    at the threshold and one ulp past it; maturation outside 0–1; default, extreme and random states.
  - **Sampled grids.** The full product of each function's edge values would have been 53,731 rows. `cp_grid`
    keeps the first combination and draws the rest with a fixed seed, at most 2,000 per function. Every factor's edge
    values still appear, in fewer pairings.
  - **Repeated steps** (class T): the Rust tests' loops (100 REM steps, 50 morning and 100 midnight circadian steps,
    10 and 100 DMN steps), and longer runs: 3,750 steps at 16 ms, 600 rumination steps, the PFC at 1 s and 16 ms.
  - **The arousal coupling** through circuit op streams: Rust's test circuit, NaN and refused `dt`, and Rust's
    four-population bench circuit for 300 steps at 16 ms.
  - **The three structs:** Defaults, JSON, Debug, and 77 documents. Among them are a save without
    `max_step_seconds` (1.0), nested structs in sequence form, and the sequence forms of 9 to 11 entries.
- **The model** reads every statement it transcribes from coupling.rs's text (`CP_TEXTS`: 41 statements, the operators
  in the source's order), and checks the 20 tests' assertions at f64.
- **A stage outside SleepStage** gets five 0.0 targets (the `_` arm, ADR 002 row 9), so the sleep coupling draws the
  baselines toward 0; composite arousal reads it as asleep and not REM (0.05).
- **Tests:** coupling.rs's 20, and 31 more assertions: refused `dt` leaves every state's bits unchanged (the arousal
  coupling's gain and TRACE event come first, then the circuit's tick refuses), the sleep coupling changes exactly
  five words of the profile, bit-exact round trips, refused writers, the events' text.
- **Fuzz:** the three parameter readers, 1,028 of 50,000 inputs read, every word finite.
- **Surface parity:** coupling 30 of 30; the ledger 260 of 325.
- **Benches** (medians of three at a load of 2.5–3.2, the `hpa_tick` control at 336–340 ns): the twins
  `composite_arousal` 46 ns against Rust's 2.98 ns (15.4×) and `composite_stress` 17 ns against 1.13 ns (15.0×).
  Both are a few flops that Rust inlines, while here the awake branch of `composite_arousal` makes eight calls and
  `composite_stress` two, at ~3 ns each (the empty call is 3 ns). The five region couplings at dt 1 s (no twin)
  take 655 ns, ~300 ns of it six correctly rounded `exp` calls.
- **Gates:** `scripts/gates.sh` exits 0 in 369 s on its first run: 106,570 rows ok and 16 accepted on ELF, `--bounds`,
  PE and aarch64, one parity summary across them, warning-free; function coverage 99% (473 of 476); P5 on ELF with 0
  allocations attempted; surface parity 0 missing (coupling 30 of 30), the ledger 260 of 325 with every due test
  ported.

### 4.24 brain's leaf types (M6 part 2, 2026-12-03)

- **Rows:** 3,798, all ok (C 1,921, B 1,590, A 272, T 15).
  - **Class C** where an `exp` is taken: InteroceptiveState's `update_from_autonomic` over 10 states × 120 argument
    pairs (ten balances, 0.5, ±0, 1, 0.7, 0.2, 2, −1, NaN and inf, by twelve `dt`s from −inf to 10³⁰, a subnormal
    among them), AgeProfile's
    `pfc_maturation` over 101 ages, OpponentProcess's `tick` over 31 states × every `dt` edge. Neither method checks
    `dt` in Rust, so a negative or non-finite `dt` is computed, not refused, and the rows hold what IEEE gives.
  - **Class B:** the actions (`update`, `trigger`), readings (`anxiety_contribution` at an error of 2/3 and one ulp
    either side, `dopamine_capacity` and `deep_sleep_capacity` either side of 40, 20 and their floors, `net_hedonic`),
    `td_error` over 20 states × 24 pairs, and the private `scale_odds` over 300 level and factor pairs (a NaN factor is
    0 through `max`, so it gives 0.0; a −0 level stays −0).
  - **Class A:** the Defaults, the six types' JSON and Debug, 136 documents (AppliedModulation read without
    `serotonin_baseline_offset` by name and as a 3-entry sequence; 5 entries refused), and `lc_resting_tonic` per
    stage and for 5, 6, −1, 99 and 2⁶² (0.0, the `_` arm).
  - **Class T:** 15 runs: the interoceptive prediction learning at 1 s, 16 ms and 60 s and through a NaN `dt`; TD
    updates to both clamps and through NaN; the opponent process's decay and tolerance over 20 triggers.
- **The model** reads every statement it transcribes from brain.rs's text (`BR_TEXTS`, 17 groups), the LC's arms
  from `lc_resting_tonic`'s `match` (refusing a `_` arm, which the source has not), and the six types' fields and
  serde attributes (`plain_default`, which now accepts private fields and PLAIN_SERDE's per-field defaults).
- **Tests:** brain.rs's `test_scale_odds` and the integration file's five leaf-type tests (15 assertions), and 46 more:
  the Defaults by name, each method's limits (maturation exactly 0.5 at 18; the dopamine floor at 90, the deep-sleep
  floor at 107.5; `trigger` capping all three fields), the LC for a stage outside the enum, bit-exact round trips,
  Debug's two forms, refused writers, the TD event's text.
- **The ledger's due list:** `rust_test_ledger.py` listed modules through circuit as ported, so spiking's and
  coupling's tests were not checked as due. Both are now listed; the check found `test_serde_coupling_params` due and
  unported since M6 part 1, now ported. The ledger reads 267 of 325.
- **Fuzz:** the six readers, 975 of 50,000 inputs read, every word finite.
- **Surface parity:** brain stays scheduled until BrainState; with brain counted as ported, 41 of its 51 items are
  present and the 10 missing are BrainState's (the struct, its serde and Debug, `tick`, `wake_up`, `fall_asleep`,
  `administer_drug`, `arousal`, `stress`).
- **Benches** (no Rust twins: Rust benches brain.rs only through BrainState's tick; medians of three at a load of
  2.4–4.9, the `hpa_tick` control at 336–358 ns): `update_from_autonomic` at dt 1 s 114 ns and the opponent
  process's `tick` 122 ns, each two correctly rounded `exp` calls (~50 ns each) and a few flops; `pfc_maturation`
  61 ns, one `exp` and a division. The coupling twins measured 48 and 18 ns at this load, within noise of part 1's
  46 and 17.
- **Gates:** `scripts/gates.sh` exits 0 in 402 s on its first run: 110,368 rows ok and 16 accepted on ELF, `--bounds`,
  PE and aarch64, one parity summary across them, warning-free; function coverage 99% (519 of 522); P5 on ELF with 0
  allocations attempted; surface parity 0 missing, the ledger 267 of 325 with every due test ported (spiking and
  coupling now among the checked modules).

### 4.25 BrainState's struct and small methods (M6 part 3a, 2026-12-03)

- **The layout:** `MskBrainState` holds Rust's 28 fields by value in declaration order, 2,760 bytes; P2 measured the
  same shape before any module existed (§3). Each field's offset is a constant checked at compile time against the
  sum of the sizes before it, and the accessors `msk_brain_state_<field>(p)` return those addresses typed. At 6.7.18
  a nested field reads and writes through a pointer (`p.coupling.region.amygdala_hpa_gain = …`, two levels down),
  checked in `tests/brain.tcyr`; only a field's address cannot be taken.
- **Rows:** 57, all ok at 0 ulp.
  - **Class A:** `BrainState::default`, the whole state (313 values): the derive's Default is each field's, the
    circadian state's after its `update_rhythms`.
  - **Class B:** 56 states built from the Default by the small methods and word sets, each row its arousal, stress
    and whole state. They cover the three Rust tests that need no tick, every sleep stage and two integers outside
    the enum (7 reads as asleep: arousal 0.05; wake_up wakes it and anchors the CAR), the CAR left alone when
    already awake, Rust's test circuit and its bench's circuit with two drugs, doses of 2, NaN and −1 (stored as 1,
    0 and 0), a synapse refused on an empty circuit, a population named with escapes, NaN and ±inf inputs to the
    composites, and 30 seeded states of eight word sets each.
  - **The row form** is every field in order: the profile's 49 words, the circuit with its populations named, the
    sleep state, the HPA, DMN, circadian and coupling words (47), the pharmacology exactly as its reader rows write it
    (the absorption cache, serde-skipped, left out), and the 74 words after it.
- **The model** (`bs_check`) reads BrainState's field names and types, its serde attributes (the first seven
  without, the other 21 `#[serde(default)]`), its derived Default and the small methods' statements from the source.
- **Tests:** brain.rs's three tick-free BrainState tests (6 assertions), and 17 more: the accessors' offsets, nested
  stores through a field and an accessor, a deep Clone (each buffer its own; the original kept when the copy's
  population changes), a double drop, Default refused by a refusing allocator and Clone refused when its absorption
  cache cannot be allocated (each leaving its destination's first word as it was), and the sleep methods' guards.
- **Surface parity:** with brain counted as ported, 47 of 51 items are present; the 4 missing are the tick and the
  serde and Debug writers (parts 3b and 3c).
- **Coverage:** the first gates run passed at 95% (536 of 559): 20 accessors were entered by no run. The harness now
  writes a state field by field through the accessors, so every BrainState row checks all 28 addresses against the
  model's order, and coverage is back to 99% (556 of 559).
- **Benches** (no Rust twins; medians of three at a load of 2.4–3.8, the `hpa_tick` control at 337–342 ns): a
  BrainState's clone and drop, Rust's test brain (two named populations, two synapses) 3,312 ns (3,302–3,322) and
  with the bench's fluoxetine and diazepam 3,956 ns (3,925–3,991). A clone copies the 2,760-byte state, the
  1,544-byte absorption cache and the pharmacology through a 1,264-byte staging copy, and allocates the circuit's
  two buffers and two names, the cache, and the drug buffer with each drug's profile; the drop frees them. Rust's
  `brain_state_tick` (534 ns) includes its clone, so part 3b's twins will show how much of the gap is the copy.
- **Gates:** `scripts/gates.sh` exits 0 in 390 s on the final tree: 110,425 rows ok and 16 accepted on ELF,
  `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (556 of 559); P5
  on ELF with 0 allocations attempted; surface parity 0 missing, the ledger 270 of 325 with every due test ported.

### 4.26 BrainState's tick (M6 part 3b, 2026-12-03)

- **The step** is transcribed stage by stage from `BrainState::step`; the model (`bs_step`) composes the modules'
  own models in the same order, and `BS_TICK_TEXTS` pins the 43 statement groups the brain computes itself (the
  modulation ledger, the inline couplings, the EEG targets, the sub-step split). Each nested tick takes the checked dt
  (or dt / 3600), so none refuses; a large circuit's first tick could still refuse its scratch buffer, and that error
  would end the step as Rust's `?` does.
- **Rows:** 217, class T, all ok at 0 ulp on the first run.
  - **Single ticks:** 20 states × 9 dts (0, −0, 16 ms, 1 s, 2.5 s split in three, −1, NaN, inf, a subnormal). The
    states: the default and test brains, the drugged bench brain, each sleep stage and 7 outside the enum, high
    stress, an infection, estradiol 0.9 with testosterone 0.1, sickness with cytokines and a diverse microbiome, a
    burst with a threat, a NaN amygdala, a zero synthesis rate (apply_modulation's `underlying > 0` false), winter
    near midnight, a modulation record set by hand (applied ratio 2 and −1, offsets including NaN: the removal's
    guards), an age of 75 and a NaN EEG band.
  - **The split:** dt at max_step (one step) and one ulp past it (two), a split into 1 + 2⁻⁴⁰, 60 s at 1 s,
    sub-stepping off at max_step 0, −1, NaN and inf, max_steps of 0.75, 0.3 (ceil(3.33) = 4) and 10, a dt of
    10⁷ split into 10, and MAX as one step with sub-stepping off. The cap itself (1,209,600 steps) is P1's (§2b),
    not a row: a capped tick is 1.2 M model steps.
  - **Runs:** the Rust tests' runs up to an hour (circadian → HPA, REM, rumination, the sub-stepping test's three
    brains, the TD burst at 16 ms, 0.25 s and 1 s, an hour of REM with fluoxetine), a night (fall asleep, 30 s, wake,
    10 min), and the dt-independence scenario of `test_outputs_independent_of_tick_rate` over 600 s at 0.1, 1, 60 and
    600 s.
- **The model's speed:** a step took 3.9 ms, 98% of it re-reading neurotransmitter.rs (each split and join of the
  profile called `nt_profile_fields`). Cached, and with the transmitters' `exp` through the memo (MPFR's value, keyed
  by the argument), a step takes 200 µs, and the whole corpus generates in 17 s instead of 60. No other row changed.
- **Tests:** brain.rs's 16 tick tests and the integration file's 11 BrainState tests, as written, with the day-long
  runs (six of 86,400 steps) and the 21-day SSRI course: the suite takes 5.3 s. Seven more assertions: each refused
  dt (NaN, ±inf, −1, −SUB) leaves every word of the brain unchanged, and the sub-step and step TRACE events.
- **Fixed:** eleven suites ran `main` twice (no exit after the first run); each now runs once.
- **Still to port:** brain.rs's three serde tests and the integration round trip (part 3c), and the two tests that
  call `bridge::brain_mood_modifiers` (M7; state.md asks the maintainer).
- **Surface parity:** brain counted now has 48 of 51 items; the 3 missing are the serde and Debug writers.
- **Benches** (Rust's five twins; medians of three at a load of 2.5–3.3, the `hpa_tick` control at 335–339 ns):
  `brain_state_tick` 9,936 ns against 534.23 ns (18.6×), `brain_state_tick_with_drugs` 12,657 ns against 785.70 ns
  (16.1×), `brain_state_tick_inplace` 6,422 ns against 458.33 ns (14.0×), `brain_state_tick_with_drugs_inplace`
  8,713 ns against 651.72 ns (13.4×), `brain_state_tick_60s_substepped` 390,224 ns against 27,045 ns (14.4×). The
  clone (3.27 µs, 3.89 µs with drugs) is a third of the cloned twins. A 16 ms step makes 79 correctly rounded `exp`
  calls, 31 distinct (60 calls share 12 arguments), about 3.6 µs at ~45 ns each; the rest is ~25 nested ticks and
  couplings, each a call with its own dt check, where Rust inlines f32 arithmetic. The exp cache (state.md) is the
  measured lever.
- **Gates:** `scripts/gates.sh` exits 0 in 428 s on its first run: 110,642 rows ok and 16 accepted on ELF,
  `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (557 of 560); P5
  on ELF with 0 allocations attempted; surface parity 0 missing, the ledger 297 of 325 with every due test ported.
  gen.py's two runs took 17 s each (31 before); `cyrius test --aarch64` 73 s (28 before), the day-long tests under
  emulation.

### 4.27 BrainState's serde and Debug (M6 part 3c, 2026-12-03)

- **The codec** composes the 28 fields' own codecs through one table (`_msk_bs_field`: each field's kind, offset, and
  for a struct of f64 fields its count, names and type name). The writer writes each field under its name in order;
  the reader fills the Default, then reads each present field over it (the pharmacology's Default cache freed first,
  as its reader allocates its own), and on a refusal drops whatever owns buffers. Debug nests each field at the next
  depth. Circuit and CouplingParams gained depth-taking writers; their own Debug rows are unchanged.
- **Rows:** 72, all ok.
  - **Class A, written:** 7 states, each its JSON and both Debug forms. They are the default and test brains, the
    drugged brain after two minutes (its absorption cache in Debug), REM after 30 s, NaN, inf and −0 fields (`null`,
    `null`, `-0.0`), a population named `odd "name"` with a newline and an é, and NREM2 with a set cycle count and
    `post_nrem3`.
  - **Class A, read:** 52 documents. They cover six states' own text; each of the 28 fields missing (7 refused);
    Rust's save from before `modulation` and `max_step_seconds`; the seven required fields alone; sequences of 6, 7,
    28 and 29; and an unknown key. The refusals are a `null` and a string where the profile goes, populations as an
    object, an unknown stage, a `null` age, a duplicate key, and `{}`, `[]`, `null`, `"x"`, `[[0.5]]`.
  - **Class T:** 6 runs that write the brain and read it back mid-run, once or twice, then tick on.
- **Tests:** brain.rs's `test_serde_roundtrip`, `test_loads_state_saved_before_modulation_field` (Rust edits the
  `serde_json::Value`; the port cuts the two keys out of the text) and
  `test_non_finite_dt_rejected_without_side_effects` (the JSON before and after compared), and the integration round
  trip; 6 more assertions: a drugged brain an hour in, written, read and written again, gives the same text, and the
  two copies tick on to the same text; Debug's head; a refused document; both writers refused.
- **Fuzz:** BrainState's reader on every input, 377 of 50,000 read; each read brain has a stage in the enum and a
  finite profile, ticks a second Ok, and drops. The seeds are the default and test brains' saves cut after their
  seven required fields (the full save is 6,652 bytes, past the fuzzer's 4,096).
- **Surface parity:** brain moves to PORTED, 51 of 51. The ledger reads 301 of 325; brain.rs's
  `test_outputs_independent_of_tick_rate` and the integration bridge test wait on `bridge::brain_mood_modifiers`
  (M7), and the ledger keeps brain scheduled so the one does not fail the gate until that is decided.
- **Benches** (no Rust twins; medians of three at a load of 2.4–3.6, the `hpa_tick` control at 339–341 ns): the
  drugged bench brain, 8,160 bytes holding 356 numbers, written as JSON in 346,670 ns (341,913–347,135) and read
  back in 353,456 ns (349,483–353,720): about 1 µs a number either way, the shortest-digit printer and the
  correctly rounded reader, as for the spiking network (§4.22). The tick twins measured within 1% of part 3b's.
- **Gates:** `scripts/gates.sh` exits 0 in 461 s on its first run: 110,714 rows ok and 16 accepted on ELF,
  `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (562 of 565); P5
  on ELF with 0 allocations attempted; surface parity 0 missing (brain 51 of 51), the ledger 301 of 325 with every
  due test ported.

### 4.28 The reference sessions and P5's BrainState half (M6 part 3d, 2026-12-04)

- **The sessions** (plan §6.2), 6 rows, class T, all ok at 0 ulp: the model's composed tick and the port's agree on
  every word over about 167,000 steps. A row's `snap` op appends a 22-value digest (arousal, stress, the serotonin,
  dopamine, NE and ACh levels, the NE baseline, the serotonin synthesis rate, the sleep stage, adenosine, sleep debt,
  cortisol, allostatic load, the circadian phase, melatonin, the amygdala's activation, sympathetic tone, the EEG's
  delta, the TD value, sickness behavior, the modulation multiplier, the 5-HT1A availability); the whole brain follows
  at the end. A whole state per snapshot would overrun a row's 8,448 output tokens.
  - **A day and night at the consumer's defaults:** the test circuit, 07:00, 16 h awake, `fall_asleep`, 8 h, `wake_up`,
    at 60 s ticks sub-stepped to 1 s (86,400 steps), a snapshot each hour.
  - **Stress:** rumination 0.8 and a threat of 0.9 for three days, then three days without, snapshots every 12 h.
  - **Infection:** 0.9, two days, every 6 h. **SSRI:** a daily sertraline dose of 0.6 for 21 days, daily (the course
    `test_ssri_therapeutic_lag` asserts on). **Amphetamine:** 0.5, every hour for 12 h, then a week of washout at
    600 s steps, daily. These four sub-step at 60 s.
  - **dt-independence at 16 ms:** Rust's scenario for 600 s (37,500 steps), with 0.1, 1, 60 and 600 s (§4.26).
- **gen.py** takes 48 s for the corpus (30 s of it these sessions, at ~180 µs a model step).
- **P5's BrainState half:** Rust's bench brain with the pharmacology bench's three drugs (amphetamine, sertraline,
  alprazolam, 0.5 each), 10⁴ ticks of 16 ms on the freelist, then the circuit's and pharmacology's owner set to a
  test allocator that refuses everything, and 10⁶ more (4.4 h simulated, the drugs active throughout): every tick Ok,
  0 allocations attempted, 0 bytes of global heap growth, no buffer's capacity changed. The tick took 10.4 µs there
  on a loaded machine (printed, not gated). `run.sh` gates both halves.
- **The ledger** keeps brain scheduled: brain.rs's `test_outputs_independent_of_tick_rate` and the integration bridge
  test call `bridge::brain_mood_modifiers` (M7; state.md asks the maintainer). Every other brain test is ported.
- **Gates:** `scripts/gates.sh` exits 0 in 516 s: 110,720 rows ok and 16 accepted on ELF, `--bounds`, PE and
  aarch64, one parity summary across them, warning-free; function coverage 99% (562 of 565); P5 on ELF with 0
  allocations attempted in both halves; surface parity 0 missing, the ledger 301 of 325 with every due test ported.
  The first run, at a load rising to 8, lost `tests/debug.tcyr`'s summary under wine (exit 0, output cut: the known
  truncation; the suite is unchanged here); `cyrius test --win` then passed alone twice, and the rerun passed whole.

### 4.29 bridge (M7 part 1, 2026-12-04)

- **The model** checks each of the 30 single-state functions' bodies against bridge.rs's text (comments stripped,
  whitespace folded), BrainMoodEffect's fields (28 f64s, no serde attribute, no Default), brain_mood_modifiers'
  struct literal field by field, and that bridge.rs has no other public function, before it writes a row.
- **Rows:** 792, all ok (B 715, A 74, T 3).
  - **Each function** over its state's edges, the state's other words its Default's: the field read at 0, ±0, the
    clamps' bounds and one ulp either side, values past them, NaN, ±inf, subnormal and MAX; GABA and glutamate over an
    8 × 8 grid (zero, `f32::EPSILON`, NaN and inf among them, the inhibition ratio's guard); the stage over each
    variant, 7 and −1 (0.0, ADR 002 row 9); the region readings over 26 states each; the EEG band over ties and NaN.
  - **brain_mood_modifiers** over 10 brain states: the default, test and drugged brains, the integration test's
    hour of infection, threat and rumination, REM, NREM3, a stage outside the enum, NaN and inf fields, a zero
    GABA and glutamate, and a winter brain with a burst.
  - **bhava's call shape** (`BrainState::default()`, ticked, then `brain_mood_modifiers`; plan §2 item 10) as three
    sessions with op 14's 28 values along the way: a minute of 60 Hz frames, an hour at 1 s with a threat and a drug,
    and Rust's dt-independence scenario at 1 s for 1,800 s.
  - **BrainMoodEffect:** 10 JSON and Debug texts and 48 documents (each field missing, the sequence form, 1.x f32
    text, refusals).
- **Tests:** bridge.rs's 15 and the integration bridge test as written, and the composite's fields checked word for
  word against the functions they come from. brain.rs's `test_outputs_independent_of_tick_rate` (in
  `tests/brain.tcyr`) compares the 28 values of four tick rates over 1,800 s, skipping a non-finite one as
  serde_json's `null` makes Rust's `as_f64` skip it. It was brain's last test: the ledger marks brain and bridge
  ported, 318 of 325.
- **Fuzz:** BrainMoodEffect's reader joins the six leaf readers: 1,084 reads of 50,000 inputs, every word finite.
- **Surface parity:** bridge 35 of 35; 0 missing.
- **Benches** (median of three at a load of 2.1–2.9, the `hpa_tick` control at 335–341 ns): the twin
  `brain_mood_modifiers` 221 ns (217–222) against Rust's 18.13 ns (12.2×). It fills 28 fields, each a bridge
  function's call with a region's reading or a clamp under most: about 40 calls at ~5 ns where Rust inlines all of
  them into straight-line f32 loads and clamps.
- **Gates:** `scripts/gates.sh` exits 0 in 542 s on its first run: 111,512 rows ok and 16 accepted on ELF,
  `--bounds`, PE and aarch64, one parity summary across them, warning-free; function coverage 99% (598 of 601); P5
  on ELF with 0 allocations attempted in both halves; surface parity 0 missing (bridge 35 of 35), the ledger 318 of
  325 with every due test ported (brain and bridge among the checked modules).

### 4.30 biochemistry and `[lib.biochemistry]` (M7 part 2, 2026-12-04)

- **The bundle:** `[lib.biochemistry]` is `[lib]` plus `src/biochemistry_data.cyr` and `src/biochemistry.cyr`
  (`dist/mastishk-biochemistry.cyr`, 48 modules). It does not carry rasayan: a consumer includes rasayan 2.0.1's
  bundle ahead of it, as P9 did. A consumer's program of the two builds warning-free (1.95 MB unstripped; `[lib]`
  alone 1.58 MB), and P9's name check still finds none of rasayan's 1,442 names among mastishk's 1,693.
- **The model of rasayan:** the flux is six of rasayan's bridges, which rasayan 2.0.1 ports from its own Rust with
  input guards (NaN, infinite or negative inputs read as 0; the clearance rates floored at 0.01). gen.py transcribes
  them, their Michaelis-Menten core, the guards and `_ry_max` from `lib/rasayan.cyr` (tag-pinned in `cyrius.lock` and
  tracked), read as text: `RY_TEXTS` holds each function whole, comments stripped and whitespace folded, so a moved
  tag fails gen.py before any row is written. biochemistry.rs's own statements are pinned as every module's are.
- **Rows:** 1,258, all ok (B 1,164, A 94): compute_biochem_flux over 28 precursor sets and each of the 7 fields over 14
  edges; apply_biochem_flux over 3 profiles (the default, a seeded one, one with NaN synthesis rates) × 10 fluxes (a
  GABA / glutamate ratio of exactly 0.5 and one ulp past it, values under the floors, NaN, inf) × 9 blends (0, −0,
  1.5 and −1 clamped, NaN, inf); the kinetic wrappers over 8 × 8 × 6 inputs each; both structs' codecs.
- **A second harness:** with lib/rasayan.cyr in `tests/parity.tcyr`, that harness's static data was 147,120 bytes,
  past the compiler's 128 KiB advisory (a warning, which the gates treat as a failure). `tests/parity_biochemistry.tcyr`
  replays biochemistry on its minimal includes (the numerics, logging, JSON, Debug, the transmitter profile, rasayan,
  biochemistry) and skips every other module; `tests/parity.tcyr` skips biochemistry. Both share
  `tests/parity_core.cyr`. `scripts/gates.sh` now compares each target's set of summaries and requires every one to
  read 0 failing. Fuzz and benches split the same way (`tests/biochemistry.fcyr`, `tests/biochemistry.bcyr`).
- **Tests:** biochemistry.rs's 7 (8 assertions) and 12 more: apply_biochem_flux's branches, floors and clamp, the
  flux as rasayan's values, round trips, refused writers, the TRACE event. **The ledger reads 325 of 325**, and
  surface parity has no module left scheduled.
- **Fuzz:** 5,571 inputs read as a PrecursorState (each then run through both functions) and 6,250 as a BiochemFlux,
  of 50,000; every accepted word finite.
- **Benches** (no Rust twins; medians of three at a load of 2.5–3.0, the `hpa_tick` control at 335–336 ns):
  `compute_biochem_flux` 149 ns (148–149), six rasayan calls at the default precursors; `apply_biochem_flux` 86 ns
  (85–86), six blends on a profile; `cortisol_kinetic` 48 ns and `melatonin_kinetic` 33 ns, one rasayan call each.
- **Gates:** `scripts/gates.sh` exits 0 in 536 s on its first run: on ELF, `--bounds`, PE and aarch64 the main
  harness reads 111,512 rows ok and 16 accepted and the biochemistry harness 1,258 ok, one set of two summaries
  across the targets, warning-free; function coverage 99% (613 of 616); both fuzz files pass; P5 on ELF with 0
  allocations attempted in both halves; P9 identical on all three targets; surface parity 0 missing
  (biochemistry 13 of 13), the ledger 325 of 325.

### 4.31 The example and the nested fields' addresses (M8 part 1, 2026-12-04)

- **`docs/examples/basic.cyr`**, the port of `examples/basic.rs`, includes `dist/mastishk.cyr` as a consumer does.
  Its 23 lines of output (18 values at three decimals) are `docs/examples/basic.expected`. gen.py writes that file by
  reading `basic.rs`'s statements from the Rust text and evaluating them on the f64 model. Any statement it cannot
  model stops the generator.
- **Fixed-precision text.** The expected text is each value's exact rounding (Rust's `{:.3}`). The example prints
  with the stdlib's `fmt_float_buf`, which rounds `(x − ⌊x⌋) · 1000` to binary64 before rounding it to an integer, so
  a value within an ulp of a midpoint can print the other digit: `0.1235` at three decimals gives `0.124` (Rust
  `0.123`), and `0.15` at one gives `0.2` (Rust `0.1`). Measured at 6.7.18, five of six such values differ. A model
  of that path differs on 494 of the 1,000 values 0.0005…0.9995 at three decimals.
  - gen.py's `fixed3` stops on any printed value whose exact thousandths lie within 10⁻⁹ of a midpoint. That margin is
    far above the product's error (< 2⁻⁴⁴), and none of the 18 values comes near it.
  - The gap is drafted as an addendum to cyrius's open issue (`docs/development/issues/`).
- **Three targets:** the gates build the example for ELF, PE and aarch64 and run each. All three outputs are
  `basic.expected` byte for byte.
- **The nested fields' addresses** (ADR 002 row 25). Rust's `profile.dopamine.stimulate(0.4)` calls a method through
  a public field. In Cyrius a field's address cannot be taken, and the profile's offsets were private, so the example
  found a gap.
  - 17 accessors now give those fields as typed pointers into their struct, as BrainState's 28 do (row 22): the
    profile's twelve transmitters, HpaState's kinetics, CouplingParams' `circuit_gain` and `region`, ActiveDrug's
    profile and PharmacologyState's receptors.
  - ReceptorMap's 19 receptor states come through Rust's own `get_mut(subtype)`.
  - `scripts/surface_parity.py` derives the rule from the Rust text (a `pub` field whose type is a public struct) and
    checks 36 more items: neurotransmitter 31 of 31, receptor 70 of 70, pharmacology 50 of 50, hpa 17 of 17, coupling
    32 of 32; 0 missing.
- **Tests:** each of the four suites checks its accessors' offsets and that a call or store through one lands in the
  struct (10 assertions). Function coverage is 99% (630 of 633).
- **Gates:** `scripts/gates.sh` exits 0 in 555 s on its second run. The first failed only `cyrius audit`: the new
  tests had been inserted between four suites' `main` and its doc comment. The audit step's filter now shows an
  `undocumented` line, and the stale example `SKIP` is gone. On ELF, `--bounds`, PE and aarch64 the two harnesses
  read 111,512 ok with 16 accepted and 1,258 ok, one set of summaries; the example matches `basic.expected` on
  ELF, PE and aarch64; warning-free; coverage 99% (630 of 633); P5 zero growth; surface parity 0 missing, the
  ledger 325 of 325.

### 4.32 The docs' code (M8 part 2, 2026-12-04)

- **The check:** `scripts/doc_examples.py` (pravash 2.0.1's, with mastishk's two bundles) takes every
  ```` ```cyrius ```` block in the README, `docs/guides/` and `docs/architecture/`. A block with `fn main` is a whole
  program, written as a consumer includes the bundle (`lib/mastishk.cyr`, `lib/mastishk-biochemistry.cyr` after
  rasayan's `lib/rasayan.cyr`), pointed at `dist/`; any other is the body of `main` after the `[lib]` bundle. Each is
  formatted (`cyrius fmt --check`), lint-clean, built warning-free and run to exit 0 on x86_64. The example stays in
  step 3b, on three targets.
- **The blocks:** 22 in 6 docs (README 1, getting started 1, usage 12, migration 8; the overview and the
  architecture index have none), one on `[lib.biochemistry]`. They cover the brain's default, tick, clone, drop and
  JSON round trip; every stimulus of 1.3.0's usage guide; the six presets administered; the bridge; a spiking network
  with STDP under a current clamp (neuron 0 spikes at 4.0, 26.5 and 74.0 ms; the last interval is 21 Hz, as 1.3.0's
  comment says for I = 10); the coupling parameters, three levels deep; the HPA kinetics in place; a refused `dt`
  and its code; the standalone pharmacology loop; Debug; the error Display writer; and the biochemistry flux.
- **Negative control:** a scratch page with four bad blocks fails all four, each with its reason: an undefined name
  (the build refuses), an f64 arithmetic warning (the build warns), `return 1` (the exit) and a misindented line
  (fmt).
- **What it caught while the docs were written:** two lint failures (code lines past 120 columns) and two missing
  final newlines in the checker's own whole programs; two wrong claims, found by reading the code the text
  described (each bridge field having a brain-level function; five owning types, where there are seven).
- **Three-level nested writes** (`brain.coupling.circuit_gain.k_ne = 0.5`, `brain.hpa.kinetics.cortisol_half_life_s`)
  were checked first in a scratch program against the row-25 accessors' pointers: each store lands in its field.
- **Gates:** `scripts/gates.sh` exits 0 in 930 s (a load that rose to 14 partway through, from another
  process; part 1 took 555 s): the parity corpus unchanged on ELF, `--bounds`, PE and aarch64 (111,512 ok and 16
  accepted; 1,258 ok), the example identical on three targets, step 3c's 22 docs blocks built and run (57.7 s),
  warning-free; function coverage 99% (630 of 633); fuzz ok; P5 zero growth in both halves; surface parity 0
  missing; the ledger 325 of 325; `cyrius audit` clean.

### 4.33 The release (M8 part 3, 2026-12-04)

- **Parity at 2.0.0:** the corpus is unchanged since M7 (112,786 rows): 111,512 ok and 16 accepted (ADR 004) in
  `tests/parity.tcyr`, 1,258 ok in `tests/parity_biochemistry.tcyr`, on x86_64 ELF, `--bounds`, PE and aarch64, with
  0 failed, 0 measured and 0 pending. `gen.py --check` regenerates every row with 0 differences, and `mpfr_ref.py
  --check` re-verifies the 2,680 class C and T rows against MPFR. The cross-checks against rasayan's and pravash's
  recordings of Rust (logging, serde_json, rustc's Debug) find 0 differences.
- **The surface and the tests:** 593 of 593 public items mapped, 325 of 325 Rust tests ported, the example identical
  on three targets, and 22 docs blocks built and run.
- **Speed** (`docs/benchmarks-rust-v-cyrius.md`, "At the release"): all 17 twins in one build, the median of five
  runs, 10.0× to 18.6× Rust's time, each within 2.3% of its milestone's figure.
- **The spec's text after the port:** `rust-old/src/` and `rust-old/examples/` equal the tag `1.3.0`'s `src/` and
  `examples/` byte for byte (every file compared with `git show 1.3.0:<path>`). The generators can read the spec from
  the tag once the directory is deleted (state.md, "Next").
- **Gates:** `scripts/gates.sh` exits 0 in 616 s, warning-free; function coverage 99% (630 of 633); fuzz ok; P5 zero
  growth in both halves; `cyrius audit` clean.

## 5. 2.1.0: cyrius 6.7.24 and the stdlib's functions (2026-12-24)

**What changed underneath.** `exp`, `ln`, `pow` and `cos` are ganita 1.5.1's `ganita_f64_*_cr`, the f64 text is
`lib/float_text.cyr`'s, the exact remainder is `f64_rem_euclid`, and the JSON tree is bayan 1.11.7's. No golden value
changed. 62 reader rows are new.

| Check | Result |
|---|---|
| the golden corpus | 111,588 ok and 2 accepted, and 1,258 ok in the biochemistry harness: the same summaries on x86_64 ELF, `--bounds`, PE and aarch64. 2.0.2 had 111,512 ok and 16 accepted. 14 of those 16 are plain matches now: bayan reads them as serde_json does |
| the accepted rows left | two reader rows (ADR 004): a member serde skips that holds a lone surrogate, and one that holds a string that is not UTF-8 |
| the correctly rounded functions | `cr_verify.py`, the full sweep: 5,161,242 arguments on each of ELF, aarch64 and PE against MPFR, 0 mismatches, the same bits on the three. `tests/rounding.tcyr` keeps 60 of the hardest |
| the stdlib's own `f64_max`, `f64_min` and `f64_clamp` | 0 differences from Rust on the golden rows, where §0 found a NaN second operand wrong: `f64_max(1, NaN)` is 1 since cyrius 6.7.21 |
| probe 0 | §0's output, but for those NaN lines: three of 116 |
| probe 8 | the stdlib's serde_json form and Display form equal the models' text on every double of its sweep, and 1.x's texts read to the same bits, on three targets |
| probe 10 | 10 diagnostics where §3 has 8: 6.7.20 warns about a truth test of an f64, and 6.7.23 about `%` on one |
| probe 7 | the plain tick 418 ns; a raw `sakshi_span_enter` filtered out +214, sakshi's own level-gated span +8, the gated helper +9 (the fastest of three runs, on a loaded machine) |
| execution coverage | 633 of 633 functions, as at 2.0.2 |
