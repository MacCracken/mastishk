# Issues — mastishk

mastishk's issues folder, as every project in the ecosystem keeps one. It holds what mastishk raises in other
repositories, drafted here in the target repository's own format, for the maintainer to file. mastishk's own issues
are added here in the same format.

## Drafted from the M0 probes (2026-12-02), not yet filed

Each draft names, in its first line, the file it is appended to. All three add mastishk's measurements to issues
that are already open. None is new, and no open issue already carries a mastishk section.

| Draft | Target | What it adds |
|---|---|---|
| [field-store-of-call](2026-11-09-field-store-of-struct-call-copies-a-field-argument.addendum.md) | cyrius `docs/development/issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md` | still reproduces at 6.7.18 in a tick's shape (probe 2); the array-field stand-in lands on it too |
| [memcpy byte loops](2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.addendum.md) | cyrius `docs/development/issues/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md` | a 2.7 KB state: `memcpy` 4.47 µs, struct assignment 62 ns (probe 2) |
| [span level check](2026-11-11-span-enter-has-no-level-check.addendum.md) | sakshi `docs/development/issues/2026-11-11-span-enter-has-no-level-check.md` | a raw filtered span costs +170–210 ns on a ~360 ns tick; gated, +3–13 ns (probe 7) |

## Drafted at M8 part 1 (2026-12-04), not yet filed

| Draft | Target | What it adds |
|---|---|---|
| [fmt_float_buf midpoints](2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.addendum.md) | cyrius `docs/development/issues/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.md` | in-range values next to a midpoint print the other digit (`0.15` at 1 decimal → `0.2`, Rust `0.1`); about half of the short decimals ending in 5; the example's guard |

## Drafted at M8 part 3 (2026-12-04), not yet filed

| Draft | Target | What it adds |
|---|---|---|
| [inline refuses helpers](2026-11-11-inline-refuses-small-numeric-helpers.addendum.md) | cyrius `docs/development/issues/2026-11-11-inline-refuses-small-numeric-helpers.md` | four of the 17 benchmark twins are mostly calls `#inline` refuses (10–15× Rust's); Rust's NaN-correct `min` / `max` / `clamp` must branch, at 205 call sites; M2b's hand-inlining as the measured payoff |

## Drafted at 2.0.1 part 3 (2026-12-05), not yet filed

| Draft | Target | What it adds |
|---|---|---|
| [f64 parse exponent digits](2026-11-17-f64-parse-drops-exponent-digits-past-six.addendum.md) | cyrius `docs/development/issues/2026-11-17-f64-parse-drops-exponent-digits-past-six.md` | mastishk as a third consumer (audit J7): through a public reader, a token worth exactly 1.0 reads as 0.0, and another is refused; leading zeros in the exponent are harmless |

## Withdrawn at M1 part 3b (2026-12-02)

A draft asking cyrius for a Grapheme_Extend property in `lib/unicode` (for Rust's `{:?}` of a str) was withdrawn
unfiled. pravash's recording of rustc showed that rustc's escape set is not the category-and-Grapheme_Extend rule, and
mastishk now vendors rustc's own set (`src/str_debug_data.cyr`), so it no longer needs the property.

Already in cyrius, or in flight:
- the four language and stdlib proposals of 2026-12-02 (`cyrius/docs/development/proposals/`);
- the two silent miscompiles: a payload pattern in `match`, and `%` on f64 (probe 10, trap 12). Those are a separate
  task, which writes them as cyrius issues.

Checked and not drafted:
- a local array's initializer list being refused;
- a global struct needing an initializer.

The guide documents both: array initializers are module-scope only, and the handle rule governs global structs.
