<!-- Draft for cyrius: docs/development/issues/2026-12-02-unicode-has-no-grapheme-extend.md (new issue) -->

# `lib/unicode` has no Grapheme_Extend property

**Filed by:** mastishk (M1 part 1, 2026-12-02) · **Toolchain:** 6.7.18 · **Area:** stdlib, `lib/unicode`

## What is missing

`lib/unicode/categories.cyr` gives the Unicode 17.0.0 general category (`unicode_category`), but no binary property.
Any port of Rust's `{:?}` text needs **Grapheme_Extend**: `core::fmt`'s `impl Debug for str` escapes every
Grapheme_Extend char as `\u{…}` (`char::escape_debug_ext` with `escape_grapheme_extended: true`), before its
`is_printable` test. Grapheme segmentation (UAX #29) needs the same property.

Grapheme_Extend is Mn + Me + Other_Grapheme_Extend, so the category gives most of it. In Unicode 17.0.0, 160 code
points in 49 ranges are Grapheme_Extend without being Mn or Me (DerivedCoreProperties.txt):

- 61 Mc, for example U+0BBE TAMIL VOWEL SIGN AA and U+1D165 MUSICAL SYMBOL COMBINING STEM;
- 2 Lm: U+FF9E and U+FF9F, the halfwidth katakana sound marks;
- 97 Cf: U+200C ZWNJ and the tags U+E0020..E007F.

The 63 Mc and Lm code points are printable by category, so a Debug writer that uses Mn | Me writes them raw where Rust
escapes them.

## What mastishk does meanwhile

`src/ucd.cyr` holds the 49 ranges, generated from a committed extract of DerivedCoreProperties-17.0.0.txt
(`scripts/oracle/ucd/`), and `_msk_is_grapheme_extended` tests Mn and Me with `unicode_category`, then that table. It is
marked `UPSTREAM(L3)`. Its parity check is 166 golden rows of Rust's `{:?}` of a str, which an independent Python
model built from the same extract agrees with.

## Proposal

`unicode_is_grapheme_extend(cp)` in `lib/unicode`, generated from DerivedCoreProperties.txt alongside the category
table. It could be a 49-range table on top of `unicode_category`, as mastishk's is, or the full 419-range table
(2,232 code points) if the stdlib prefers no dependence between its tables. mastishk would then drop `src/ucd.cyr`.

## Also measured: `unicode_category` costs about 1 µs

On x86_64 at 6.7.18, `unicode_category(0x4E2D)` takes 1.03 µs (`cyrius bench`, 100,000 calls). The binary search
decodes the hex text of the range records (`_uc_u24`, `_uc_hex2`) at every probe. A Debug writer makes one lookup
per non-ASCII char: 12 chars with 6 non-ASCII took 6.20 µs, nearly all of it lookups. Tables of integer words, as
mastishk's `src/ucd.cyr` and kimiya's generated tables use, would avoid the decoding.

