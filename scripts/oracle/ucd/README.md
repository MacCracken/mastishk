# scripts/oracle/ucd — Unicode data the generators read

Extracts of the Unicode Character Database, committed so `gen.py --check` needs no network and gives the same result
on every host. Each one keeps its source file's header (copyright and the terms-of-use link,
https://www.unicode.org/terms_of_use.html) and names the source URL, the line range and the whole file's sha256.

| File | Source | Read by |
|---|---|---|
| `GraphemeExtend-17.0.0.txt` | the Grapheme_Extend section of [DerivedCoreProperties-17.0.0.txt](https://www.unicode.org/Public/17.0.0/ucd/DerivedCoreProperties.txt), unchanged (419 ranges, 2,232 code points) | `rustsrc.py` (`is_grapheme_extended`, the model of Rust's `{:?}` of a str) and `gen.py` (`src/ucd.cyr`: the 49 ranges outside Mn and Me) |

Why it is here: Rust's `{:?}` of a str escapes every Grapheme_Extend char. The stdlib's `lib/unicode` (Unicode
17.0.0) has the general category but no Grapheme_Extend, and Python's `unicodedata` has neither that property nor
Unicode 17. This is the stand-in `UPSTREAM(L3)` (port plan §10), until `lib/unicode` carries the property
(`docs/development/issues/2026-12-02-unicode-has-no-grapheme-extend.md`).

To refresh for a new Unicode version: download the new `DerivedCoreProperties.txt`, replace the extract (header, the
Grapheme_Extend section, the URL and sha256 lines), update the counts `rustsrc.grapheme_extend_ranges` checks, and run
`gen.py --write` and `--digests` after review.
