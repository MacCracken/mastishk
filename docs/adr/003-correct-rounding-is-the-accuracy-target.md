# 003 — Correct rounding is the accuracy target

**Status**: Accepted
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

1. **Every transcendental mastishk calls is correctly rounded and target-independent**, as private functions in
   `src/mathx.cyr` (with `src/mathx_data.cyr`):
   - `_msk_cr_exp`, `_msk_cr_ln` and `_msk_cr_pow`, vendored from rasayan 2.0.1's `src/mathx.cyr` (ushma's and
     kimiya's lineage);
   - `_msk_cr_cos`, from kimiya 2.0.1's.

   `cr_verify.py` (rasayan's, cut to these four and mastishk's call sites) sweeps them against MPFR on three targets.
2. **Rust's semantics where they are load-bearing:**
   - `_msk_min`, `_msk_max` and `_msk_clamp` follow Rust's NaN rules;
   - `_msk_is_finite` and `_msk_is_nan` are bit tests;
   - `powi(2)` is `x * x`;
   - `_msk_fmod` is exact, transcribed from hisab 3.5.0's `f64_fmod`. It is a stand-in (`UPSTREAM(L1)`) until the
     stdlib's `f64_fmod` ships (`cyrius/docs/development/proposals/2026-12-02-exact-f64-fmod-and-rem-euclid.md`).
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
