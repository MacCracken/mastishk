<!-- Draft addendum: to be appended to cyrius/docs/development/issues/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.md -->

**Status:** ✅ **RESOLVED** in cyrius 6.7.23 (closed here with mastishk 2.1.0).

**How it was closed.** `fmt_float_buf` prints the exact value rounded half to even. The six rows below, printed for
2.1.0: 6.7.24 gives `0.1`, `0.1`, `0.03`, `0.005`, `0.123` and `2.67`, Rust's text for each; 6.7.18 gives the third
column. This addendum was not sent: the issue was closed first. Rust's layout (no forced point, every integer digit)
is `lib/float_text.cyr`'s `fmt_float_fixed_buf`; the example needs neither difference and is unchanged.

## Also measured: mastishk (2026-12-04, cyrius 6.7.18): in-range values next to a midpoint

The issue's summary says `fmt_float_buf` gives Rust's digits inside its range, from 2 × 10⁵ random values at 1 and 2
decimals. Random values are almost never within an ulp of a midpoint. Short decimals one place longer than
`decimals`, ending in 5, are always that close, and those are the values people type:

| Value, decimals | exact value | `fmt_float_buf` | Rust's `{:.N}` |
|---|---|---|---|
| 0.15, 1 | 0.1499999999999999944… | `0.2` | `0.1` |
| 0.05, 1 | 0.0500000000000000027… | `0.0` | `0.1` |
| 0.025, 2 | 0.0250000000000000013… | `0.02` | `0.03` |
| 0.0055, 3 | 0.0054999999999999996… | `0.006` | `0.005` |
| 0.1235, 3 | 0.1234999999999999986… | `0.124` | `0.123` |
| 2.675, 2 | 2.6749999999999998223… | `2.67` | `2.67` |

Each row was printed by `fmt_float_buf` at 6.7.18 on x86_64, and Rust's text is the exact value rounded half to even.
The product `(x − ⌊x⌋) × 10^decimals` is rounded to binary64 before `f64_round` sees it, and for these values it
rounds onto the midpoint itself (0.1235 × 1000 = 123.49999999999999867 becomes 123.5), so the tie rule decides a digit
the exact value had already decided. A Python model of that path counts the values of this shape that differ: 6 of the
10 at 1 decimal (0.05, 0.15, …, 0.95), 46 of the 100 at 2 decimals, and 494 of the 1,000 at 3. Rounding the exact
value, as the ask describes (N = m × 2^e × 10^decimals rounded half to even), removes this class too.

mastishk's consumer case: its port of `examples/basic.rs` (`docs/examples/basic.cyr`) prints 18 values with `{:.3}`
through `fmt_float_buf`. Its expected text comes from the f64 model, and the generator (`scripts/oracle/gen.py`'s
`fixed3`) refuses any printed value whose exact thousandths lie within 10⁻⁹ of a midpoint. None of the 18 does, so
`fmt_float_buf` prints the exact rounding for every one, on ELF, PE and aarch64. The library itself prints no
fixed-precision text.
