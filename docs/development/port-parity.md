# mastishk port parity — measured baselines and probe results

The record of what the port's checks measured, milestone by milestone: the math check, the harness baselines on three
targets, the probes, then each module's parity. The port plan
([`mastishk-port-plan.md`](mastishk-port-plan.md)) says what to measure, and this file says what was found.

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
documents cover this: the fmod proposal (`cyrius/docs/development/proposals/2026-12-02-exact-f64-fmod-and-rem-euclid.md`)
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
