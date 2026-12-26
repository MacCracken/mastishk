# Issues — mastishk

mastishk's issues folder, as every project in the ecosystem keeps one. It holds mastishk's own issues, and what
mastishk raises in other repositories, written in the target repository's format. A closed one moves to
[`archived/`](archived/) with a note on what closed it.

**Open: none.** Everything the port met in the toolchain and its libraries is fixed in the ones 2.1.0 is pinned to
(cyrius 6.7.24, sakshi 2.7.1).

## Raised for other repositories, all closed

Between 2026-12-02 and 2026-12-05 mastishk drafted six addenda, its measurements for issues that other projects had
already filed. None was sent before its issue was closed. Each was run again for 2.1.0, on 6.7.18 and on 6.7.24.

| Addendum (target) | Closed in | In mastishk 2.1.0 |
|---|---|---|
| [A field store of a struct call copies the argument](archived/2026-11-09-field-store-of-struct-call-copies-a-field-argument.addendum.md) (cyrius) | 6.7.19 | nothing in `src/` had the shape; the rule against it is gone from CLAUDE.md |
| [`memcpy` / `memset` are byte loops](archived/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.addendum.md) (cyrius) | 6.7.19 | the stdlib's, in place of `_msk_copy` and `_msk_zero` |
| [The f64 parse drops exponent digits past six](archived/2026-11-17-f64-parse-drops-exponent-digits-past-six.addendum.md) (cyrius) | 6.7.20 | such a number is read as the number it is; four rows in `tests/json.tcyr` |
| [`fmt_float_buf` is not Rust's fixed precision](archived/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.addendum.md) (cyrius) | 6.7.23 | the example prints with it, unchanged |
| [`#inline` refuses small numeric helpers](archived/2026-11-11-inline-refuses-small-numeric-helpers.addendum.md) (cyrius) | 6.7.23 | the minimum, the maximum, the clamp and the receptors' at-rest check are inlined |
| [`sakshi_span_enter` has no level check](archived/2026-11-11-span-enter-has-no-level-check.addendum.md) (sakshi) | sakshi 2.6.0 | mastishk opens no span |

## Raised without a file here

- **Four language and stdlib proposals of 2026-12-02** (cyrius, now in its `docs/development/proposals/archived/`), all
  shipped: the exact `f64_fmod` / `f64_rem_euclid` and `lib/heap.cyr` in 6.7.21, inline fixed-size array fields in
  6.7.22, enum variants that carry data in 6.7.23. The port plan's §10 says what mastishk took from each.
- **Two silent miscompiles** the probes found: a payload pattern in `match`, and `%` on two f64 operands. 6.7.24
  diagnoses both. The `match` that never bound its payload is a compile error, and `%` on an f64 warns (since 6.7.23;
  probe 10 expects it).
- **A Grapheme_Extend property in `lib/unicode`**, for Rust's `{:?}` of a str, was withdrawn on 2026-12-02 and never
  sent. pravash's recording of rustc showed that rustc's escape set is not the category-and-Grapheme_Extend rule, and
  mastishk vendors rustc's own set (`src/str_debug_data.cyr`).

Checked at the port and not raised, because the guide documents both: a local array's initializer list is refused, and
a global struct needs an initializer.
