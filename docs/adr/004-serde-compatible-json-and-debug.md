# 004 — JSON byte-identical to serde_json, and Rust's Debug text

**Status**: Accepted; amended for 2.1.0 (the stdlib's printer and reader, at the end)
**Date**: 2026-12-02

## Context

mastishk 1.3.0 derives serde on 60 types and `Debug` on 64. Consumers save and exchange states as JSON, and a 1.x save
must load in 2.0. The serde surface carries semantics that must be reproduced:

- 33 `#[serde(default)]` fields and 18 `#[serde(default = "fn")]` fields, which supply values for fields added since
  1.0;
- 2 `#[serde(skip)]` fields (the absorption cache and the per-tick `spiked` flags);
- the 1.1 migration field `#[serde(default, rename = "clearance_snapshot", skip_serializing)]`, which is read but never
  written;
- unknown keys ignored, since no type sets `deny_unknown_fields`;
- the data-carrying `SpikingNeuron` in externally tagged form;
- the spike `BinaryHeap` serialised as its backing array.

At 6.7.18, `#derive(Serialize)` covers none of `default`, `skip`, `rename`, fixed arrays, `Option` or data-carrying
variants. It writes f64 by Grisu2, which round-trips but is not always shortest. Its decoders have open High-severity
defects. The stdlib has no shortest-digit printer and no `Debug` derive.

## Decision

1. **Hand-written codecs for all 60 types** (D6), written in each type's module milestone.
   - Readers work on bayan's value tree with serde's derive semantics: every default and default function, the skips,
     unknown keys ignored, the `clearance_snapshot` migration, the externally tagged `SpikingNeuron`, and in-flight
     spikes pushed one by one (serde's `BinaryHeap` reader).
   - Every decoder runs the type's validation where Rust's constructor validates.
2. **The writers produce serde_json's text byte for byte**, f64 values in serde_json's shortest form, from
   `src/fmtf.cyr`, vendored from impetus (`809ea0f`, by `scripts/vendor_fmtf.py`, as rasayan and ushma vendor it;
   corrected in 2.0.1, audit T4). The spike heap is written as its backing array
   in index order. That array is the same as 1.x's because the heap transcribes std's algorithm (D9).
3. **1.x documents load.** Their f32 decimal text is read as the nearest f64 of that text (ADR 002 row 11). A 1.x
   document's `clock_ms` wins over `time_ms` (ADR 002 row 5; as built at M5b part 2, 1.3.0's own resync: `clock_ms`
   when its f32 rounding equals `time_ms`'s, else `time_ms`).
4. **`Debug` is carried** (D11) as `msk_<type>_debug(sb, alternate)` (as built: `(a, sb, alt, depth, p)`, M1 part
   3b), on `fmtf.cyr`'s digit core, in each module's
   milestone beside its codecs.
5. **Golden comparison:**
   - JSON text is class A against serde_json's text of the reference values, as the Python model writes it;
   - reader rows record the value each document decodes to;
   - Debug text is class A against Rust's `{:?}` / `{:#?}` rendering of the f64 values.

## As built (M1 part 3a, 2026-12-02)

`src/json.cyr` is rasayan 2.0.1's helpers (its ADR 0004 and amendment) with mastishk's names, plus a bool and a Vec
length.

- **Writers never abort.** fmtf's and lib/str.cyr's puts exit the process when a builder cannot grow (`_sb_die`).
  Each writer helper therefore takes the builder's allocator and reserves its own worst case through the
  non-aborting `_sb_grow_a` first: an f64 32 bytes, a string 6 per byte plus 2, an integer 20. Only then does it
  write, so the puts underneath never grow the builder. A refused reserve returns -1 with nothing written, and a codec
  answers `Err(MSK_ERR_OUT_OF_MEMORY)`.
- **Readers** apply serde's derive rules on bayan's tree:
  - a struct reads by name (unknown members ignored, however deep; a repeated known field refused) or as a sequence
    of exactly its field count;
  - an f64 takes any finite JSON number, correctly rounded (until 2.1.0, but for a 7-digit exponent in a number of
    about 100 KB or more: 2.0.1 part 3, below), never `null` and never one bayan reads as ±inf;
  - an integer takes integers in range only;
  - a bool takes `true` / `false`;
  - a string read, or a key, must be UTF-8;
  - a raw control byte in any string refuses the document.

  An absent field reads as 0 from `_msk_jr_at`, so a codec applies its serde default there.
- **The model is serde_json's own.** `tests/golden/json.tsv` (20,429 rows) comes from gen.py's Python model: rasayan's
  model, written against serde_json's decisions. `scripts/oracle/json_xcheck.py` runs that model over 19,943 of
  rasayan's rows, which hold serde_json 1.0.154's and Rust's actual output (the same serde_json and serde both crates
  pin): 9,262 doubles in serde and Display form, string escapes, integers, Option, arrays and 1,231 reader
  decisions. It finds 0 differences.
- **Mapped divergences.** Each is a filed bayan issue, accepted only when bayan reports that reason (the harness reads
  `bayan_json_last_error()`). bayan is the same file as rasayan's (the lock hash matches):

  | serde_json | the port (bayan, as locked) | bayan issue |
  |---|---|---|
  | an integer `-0` is −0.0 for an f64, a refusal for an integer | +0.0, or the integer 0 | json-integer-negative-zero-loses-its-sign |
  | integers outside i64: at or past 2⁶³ (to an f64, or a usize up to u64::MAX), or below −2⁶³ (to an f64; 2.0.1, audit J8) | the document is refused | json-integer-above-i64-max-refuses-the-document |
  | a repeated key in a member serde ignores | refused | json-duplicate-key-has-no-opt-in-for-ignored-members |
  | a lone surrogate escape in a string serde ignores | refused | the same issue's family |
  | nesting past 128 levels in a member serde ignores | refused | json-nesting-cap-of-128-refuses-what-serde-skips |

  None appears in a document serde_json writes; 16 of mastishk's 1,238 reader rows hit them.
- **Cost** (x86_64): one 17-digit f64's text 3.35 µs (impetus's exact printer; recorded, not changed here); a
  four-field TransmitterState written 2.15 µs and read back 3.18 µs.

## As built (M1 part 3b, 2026-12-02)

`src/debug.cyr` holds Debug's primitives. A type's writer is `msk_<type>_debug(a, sb, alt, p): Result` over a
nestable `_msk_<type>_dbg(a, sb, alt, depth, p)` that returns 0 or -1 for a containing type's writer to OR (M2a
part 1: `msk_transmitter_state_debug`, `msk_neurotransmitter_profile_debug`). It takes the builder's allocator, as
the JSON writers do, so it can reserve first and never abort. Point 4's `(sb, alternate)` gains the allocator.

- **An f64:** `_msk_fmt_f64_debug` is core's `float_to_general_debug`, on fmtf's digit core. It writes the shortest
  digits with an exact tie rounded up, as Display does: exponent form `d.ddde<k>` when x is not 0 and |x| < 1e-4 or
  |x| ≥ 1e16, positional with `.0` otherwise, and `NaN`, `inf`, `-inf`, `-0.0`.
- **The layout:** `_msk_dbg_field` / `_msk_dbg_struct_end` (DebugStruct), `_msk_dbg_tfield` / `_msk_dbg_tuple_end`
  (DebugTuple, `Some` included) and `_msk_dbg_item` / `_msk_dbg_list_end` (DebugList) write what core's builders
  write. Each level indents its own lines from its depth, which gives the same text as core's PadAdapter.
  `_msk_dbg_opt_f64`, `_msk_dbg_f64_list` and `_msk_dbg_f64_fields` are the composites most types are made of.
- **A String:** `_msk_debug_str` escapes what rustc escapes: `src/str_debug_data.cyr`, rustc 1.99.1's own set as
  pravash recorded it (ADR 002 row 16).
- **Checked against rustc:** `tests/golden/debug.tsv` (9,544 rows) comes from gen.py's models, and
  `scripts/oracle/debug_xcheck.py` runs those models over pravash's recordings of rustc: 6,871 doubles and 44 struct
  rows in both forms. It finds 0 differences.

## As built (M2a part 2, 2026-12-02)

A unit-only enum (`TransporterType`, `ReceptorSubtype`; from M2b `DrugMechanism`, then `SleepStage`, `EegBand`) has
one NUL-separated list of its variant names in value order, generated from the source into
`src/<module>_data.cyr`. `_msk_name_at` gives a value's name (`Unknown` outside the enum). serde writes it in quotes
(`_msk_jw_unit`) and Debug writes it bare in both forms (`_msk_dbg_text`). `_msk_jr_unit` reads it as serde_json does:
the name as a string, or as the only entry of an object whose value is `null` (`{"Sert":null}`), and nothing else (no
index, no other case). `json_xcheck.py` runs that rule over pravash's 20 recordings of serde_json reading unit enums
and finds 0 differences. Each enum's codec is `msk_<enum>_to_json(_a)(sb, k)` and `msk_<enum>_from_json(_a)(buf, n,
out)`, with the variant's value in the word at `out`.

A struct whose field-name list would pass lint's 120 columns as a literal gets its list from the generated data file
too (`_MSK_RECEPTOR_OCCUPANCIES_FIELDS`, 19 names), as a table of the literal's bytes, which the name-list helpers read
at its address. Cyrius has no literal concatenation and no string in an array initializer.

## As built (M5b part 2, 2026-12-03)

SpikingNetwork's codec (`src/spiking.cyr`) is the first with a skipped field, an `Option` of a struct, a defaulted
field read but folded away, and a `BinaryHeap`:

- **The skipped `spiked`** is absent from the JSON and from the sequence form, which therefore has 10 entries. A
  `spiked` key in a document is an unknown key, ignored. Debug prints it (serde's skip does not touch Debug).
- **`stdp: Option<StdpRule>`** has no `#[serde(default)]`. By name, serde's derive reads an absent Option as None
  (its missing-field path visits `none`). In the sequence form a missing element is `invalid_length`, so the array
  must hold all 10 entries. `null` is None in both forms.
- **The in-flight heap** is written as its backing array in index order, and read by pushing each event in document
  order, serde's `BinaryHeap` reader. An array the port or 1.3.0 wrote reads back as the same array; any other order
  is rebuilt into a heap.
- **`clock_ms`** is read (default 0.0) and folded into the one f64 clock by 1.3.0's resync rule; the writer writes
  the clock under both names (ADR 002 row 5).
- **Integers** (`last_spiked`, a synapse index, an event's synapse) read from 0 to 2⁶³ − 1, bayan's range, as the
  circuit's indices do; a raw synapse pushed with a negative index writes as its u64 and does not read back (the
  mapped divergence above), so no row reloads one.

Its rows are model-checked as before: 9 `to_json` and 9 `debug` texts (class A), 9 runs with mid-run reloads and 59
documents read and ticked (class T).

## As built (M6 part 2, 2026-12-03)

brain.rs's six leaf types are structs of f64 words on the shared helpers (`_msk_jw_f64_fields`,
`_msk_jr_f64_fields`, `_msk_dbg_f64_fields`). `AppliedModulation` has private fields; serde's and Debug's derives
write them all the same, so the port does too (ADR 002 row 21). Its `serotonin_baseline_offset` carries
`#[serde(default)]`: an object without it reads 0.0, and so does the 3-entry sequence form, because serde's derive takes
a missing tail element's default (`_msk_jr_f64_fields_opt`, as CouplingParams' `max_step_seconds`). Each type's rows
come from gen.py's plain-state model, which now takes a type's per-field serde defaults (`PLAIN_SERDE`): 10 `to_json`
and 10 `debug` texts each (class A), and 22–24 documents each.

## As built (M6 part 3c, 2026-12-03)

BrainState's codec composes its 28 fields' own, through one table (`_msk_bs_field`: each field's kind and offset).
The writer writes each field under its name in declaration order; the pharmacology's absorption cache stays out, as
its `#[serde(skip)]` keeps it. The reader takes the first seven fields as required and the other 21, all
`#[serde(default)]`, as their type's Default when absent (a 1.2 save without `modulation` reads, as Rust's test
checks); by name, or the sequence form of 7 to 28 entries. It fills the Default first, then reads each present
field over it. A field that owns buffers (the circuit, the pharmacology) is read on the freelist, and a refusal
drops whatever was read. Debug nests each field's writer at the next depth, so Circuit and CouplingParams gained
depth-taking writers.

The rows are model-checked as before: 7 `to_json` and 7 `debug` texts (class A), 52 documents (class A, 20 refused)
and 6 runs that reload the brain mid-run (class T). Writing a brain, reading it and writing it again gives the same
text; the read copy ticks on identically (`tests/brain.tcyr`).

## As built (2.0.1 part 3, 2026-12-05)

The P(-1) audit's text-layer findings (`docs/development/audit-2.0.1.md`, J1, J3, J7, J8):

- **A refused tree is OutOfMemory** (J1). `_msk_jr_doc` parses with bayan's reentrant form
  (`bayan_json_v_parse_ctx_a`), its state a stack local. A tree the caller's allocator refuses part of is
  `Err(MSK_ERR_OUT_OF_MEMORY)`: bayan words every such refusal "out of memory …". Anything else bayan refuses, and
  the pre-pass's raw control bytes, stay `Err(MSK_ERR_DESERIALIZE)`. 2.0.0 answered DESERIALIZE for both, so an arena
  too small for a valid document read as a malformed document. Each of the 53 readers refuses with the parse's code
  before it reads a field.
- **A read writes none of bayan's globals** (J3). 2.0.0's readers used the form that copies its error into
  `bayan_json_last_error()`'s two process-wide slots. The parity harness, which accepts a mapped row only when bayan
  reports that reason, now parses the row's document again by bayan's recording form to read it; the 16 rows are the
  same.
- **A seventh mapped divergence** (J7). It sits under bayan, in the stdlib's float parse, which keeps six digits of an
  exponent. It is the one mapped row that reads a value instead of refusing the document:

  | serde_json | the port (bayan, as locked) | issue |
  |---|---|---|
  | a number of about 100 KB or more whose exponent has 7 or more significant digits. One in range takes about 1 MB: `0.` + 10⁶ zeros + `1e1000001` is 1.0. One past the largest double is refused: `0.` + 10⁵ zeros + `1e1000000` | read as if the exponent were cut to its first 6 digits: the first reads as 0.0, `1` + 10⁶ zeros + `e-1000000` (also 1.0) as ∞, so refused, and the last as 0.1 | cyrius f64-parse-drops-exponent-digits-past-six (open; mastishk's addendum drafted) |

  No document serde_json writes has one: it writes an exponent of at most three digits, after one leading digit. No
  golden row has one either. pramana and bodh carry a pre-pass that rewrites such a token. mastishk keeps it
  documented instead (the maintainer's decision, 2026-12-05): the issue's fix repairs it with no change here.
- **The −2⁶³ edge** (J8). bayan's integer range is i64's, so an integer below −2⁶³ in an f64 field is refused, as one
  at or past 2⁶³ is. The table's row says so now. −2⁶³ itself reads.

## Consequences

- **Positive**
  - Saves move between 1.x and 2.0, and 2.0's JSON is what serde_json would write for the same values.
  - No dependency on the derive's open defects.
- **Negative**
  - 60 hand-written codec pairs and 64 Debug writers. This is the largest share of the per-module work.
  - The derive's eventual fixes don't help until a later refactor adopts them.
- **Neutral**
  - The `enum E: union` proposal's stage 2 (a tagged derive) and the derive issues are the path to retiring some
    hand codecs after 2.0.

## Alternatives considered

- **`#derive(Serialize)`.** Rejected: no serde defaults, skips or renames; defects in its decoders; f32 written
  widened.
- **JSON compared by parsed value, not text.** Rejected: pramana's probe found serde_json's text and Grisu2's differ on
  about 3% of doubles, and consumers diff saved states as text.
- **Drop `Debug`.** Rejected: it is part of the 1.3.0 surface, and pramana and pravash carried it.

## Amendment — 2.1.0 (2026-12-24): the stdlib's printer and reader, and what is still read differently

The decision stands. Most of what it had to work around is fixed upstream, so this replaces the *As built* notes above
where the two differ:

- **The printer is the stdlib's**, `lib/float_text.cyr` (cyrius 6.7.23): its serde_json form for JSON, its Debug form
  for `{:?}` and its Display form for the error texts and events. `src/fmtf.cyr` and `scripts/vendor_fmtf.py` are gone,
  and with them the count of values written as `null`, which nothing read. Probe 8 finds no difference on its 22,241
  doubles, as before.
- **A write asks for the room it needs.** The helpers call the stdlib's `_a` forms, which refuse instead of ending the
  process: an f64 needs at most 24 bytes where 2.0 reserved 32, and a string its own length and escapes where 2.0
  reserved six bytes for each byte.
- **The reader** parses with bayan 1.11.7 (`bayan_json_v_parse_opts_a`), keeping a repeated key and a number past the
  largest double in the tree, and allowing 512 levels of nesting. The field readers then refuse the first two where
  serde_json does: in a member the type reads. bayan checks every string for UTF-8 and for raw control bytes, so
  mastishk's own scan for the latter is gone.
- **Every mapped row above but the lone surrogate is closed.** Read as serde_json reads them now:
  - an integer of any size, by an f64 field, and one to 2⁶⁴ − 1 by a `usize` field (a synapse's two ends, the last
    spikes, a spike in flight);
  - the integer `-0`: −0.0 for an f64 field, a refusal for an integer one;
  - a repeated key in a member serde ignores;
  - nesting in a member serde ignores, to 512 levels in all;
  - an exponent of seven or more digits (fixed in cyrius 6.7.20).

What serde_json reads and mastishk refuses, all of it in a member the type does not know:

| serde_json | the port (bayan 1.11.7) |
|---|---|
| a lone surrogate escape in a string or a nested key it skips | refused |
| a string or a nested key it skips that is not UTF-8 | refused (2.0 read it) |
| nesting past 512 levels in all | refused: each level costs up to about 1 KiB of the calling thread's stack |

2 of the 1,245 reader rows hit the first two (16 of 1,238 were refused or read otherwise at 2.0). No document
serde_json writes holds any of them.
