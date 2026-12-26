# 003 — Correct rounding is the accuracy target

**Status**: Accepted; amended for 2.1.0 (where the functions live, at the end)
**Date**: 2026-12-02

## Context

mastishk 1.3.0 calls these through Rust std, which calls glibc:

- `exp` at 81 sites (every exact integrator, Bateman PK, the waveforms);
- `ln` at 3 (the absorption Newton solve and receptor `time_to_reach`);
- `cos` at 1 (`smooth_ramp`);
- `powf` at 1 (the Hill equation).

glibc is not correctly rounded everywhere. The Cyrius 6.7.18 builtins are within 1 ulp but not correctly rounded,
and `exp` / `ln` give different bits on x86 (x87) and aarch64 (a polyfill). The stdlib has no `fmod`, and its
`f64_min` / `f64_max` ignore a NaN only as the first operand, where Rust ignores it in either position. mastishk has
215 `min` / `max` / `clamp` sites.

The maintainer's standing policy, shared by kimiya, ushma, rasayan and pramana, is to be better than glibc. Under
ADR 001 the golden values are correctly rounded, so the port's primitives must be correctly rounded too.

## Decision

1. **Every transcendental mastishk calls is correctly rounded and target-independent:** `_msk_km_cr_exp`,
   `_msk_km_cr_ln`, `_msk_km_cr_pow` and `_msk_km_cr_cos`, in `src/crmath.cyr` with its tables in
   `src/crmath_data.cyr`.
   - They are vendored from kimiya 2.0.2 (tag `2.0.2`, `a4e70e2`; 2.0.1 until mastishk 2.0.2) by
     `scripts/vendor_crmath.py`, pramana's and soorat's tool. It copies the dependency closure of the four (45
     functions, 6 tables and 33 scalars, with their `_fast` and `_acc` paths), renamed `_km_` → `_msk_km_`.
     `--check` re-derives both files from the tag.
   - Since kimiya 2.0.2 the 6 tables are `const` string literals, each line copied byte for byte with only its name
     renamed (kimiya's `docs/architecture/001-vendored-mathx.md`). A const has no storage, so they are no static
     data in a consumer's program, and the compiler stores identical literals once: kimiya's copy and every other
     vendor's share one copy of the bytes. A NaN argument gives a quiet NaN (a signaling one is quieted, as glibc
     does); every non-NaN result is 2.0.1's.
   - One source, kimiya, rather than rasayan's `mathx`, which is itself a kimiya subset without `cos`.
   - `UPSTREAM(L2)` until ganita's correctly rounded tier lands.
   - The parity harness compares them at 0 ulp against MPFR on x86_64 ELF, PE and aarch64 (M0 part 2c,
     port-parity.md §2a).
   - `scripts/oracle/cr_verify.py` (rasayan's, with kimiya's `cos` families) sweeps 5.16 million arguments against
     MPFR: 0 mismatches, the accurate path forced on about 403,000, the same bits and fast-path flags on all three
     targets (M0 part 3a, port-parity.md §2b).
2. **Rust's semantics where they are load-bearing**, in mastishk's own `src/mathx.cyr`:
   - `_msk_min`, `_msk_max` and `_msk_clamp` follow Rust's NaN rules;
   - `_msk_is_finite` (`(x − x) == 0`) and `_msk_is_nan` (`x != x`) give the bit tests' answers on every pattern;
   - `powi(2)` is `x * x`;
   - `_msk_fmod` is exact, transcribed from hisab 3.5.0's `f64_fmod`. It is a stand-in (`UPSTREAM(L1)`) until the
     stdlib's `f64_fmod` ships (`cyrius/docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md`).
3. **Class C compares at 0 ulp against the MPFR-evaluated reference.** There is no "accepted where glibc misrounds"
   category. A port value that matches glibc's misrounding on a row is a failure.
4. **Functional parity is unchanged.** Results, error codes, check order and branches follow the spec. If a correctly
   rounded primitive changes a branch, the reference takes the other branch, and so must the port.

## Consequences

- **Positive**
  - Results are the best a double can hold, and identical on x86_64 ELF, PE and aarch64.
- **Negative**
  - mastishk carries another private copy of the primitives, after impetus, kimiya, ushma, rasayan, pramana and
    soorat, until ganita's correctly rounded tier lands. It joins that issue as a consumer.
  - A correctly rounded `exp` costs several times glibc's `expf`. This is measured (probe P11), not gated.
- **Neutral**
  - Bit-identical speedups, such as caching `exp(−dt/τ)` per (`dt`, τ), stay in scope.

## Alternatives considered

- **The stdlib builtins (≤ 1 ulp).** Rejected: not correctly rounded, and not the same bits on every target.
- **ganita's f64 functions.** Rejected: also ≤ 1 ulp, not correctly rounded.
- **Matching glibc's bits.** Rejected: it defines correct as one implementation's output, which ADR 001 rules out.

## Amendment — 2.1.0 (2026-12-24): the functions are the stdlib's

The decision stands, and every golden row keeps its bits. The shared copy that the *Negative* consequence waits for
exists:

- **exp, ln, pow and cos are ganita's** `ganita_f64_exp_cr`, `ganita_f64_ln_cr`, `ganita_f64_pow_cr` and
  `ganita_f64_cos_cr` (ganita 1.5.1 in cyrius 6.7.24's stdlib). `src/crmath.cyr`, `src/crmath_data.cyr` and
  `scripts/vendor_crmath.py` are gone. ganita keeps its tables in initialised globals where kimiya's were string
  literals, so they count as static data; `CYRIUS_DCE=1` drops them from a program that does not call them.
- **The exact remainder is the stdlib's** `f64_rem_euclid` (cyrius 6.7.21), and `_msk_fmod` is gone.
- **`_msk_min`, `_msk_max` and `_msk_clamp` stay**, as three inlined functions. The stdlib's `f64_min`, `f64_max` and
  `f64_clamp` follow Rust in both operands since 6.7.21, so `tests/parity.tcyr` finds no difference between them and
  Rust on the golden rows (it counted three kinds before); but they are calls, and a tick clamps nearly every value it
  writes.
- **What checks the functions here.** The class-C golden rows compare exactly, as before. `tests/rounding.tcyr` holds 60
  results from MPFR at arguments chosen to be hard to round or at a branch's edge
  (`scripts/oracle/rounding_cases.py`), and `scripts/oracle/cr_verify.py` compares ganita's four functions with MPFR
  over a sweep on three targets. A ganita that stopped rounding correctly fails mastishk's gates and not only its own.
