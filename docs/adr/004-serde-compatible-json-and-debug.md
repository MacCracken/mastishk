# 004 — JSON byte-identical to serde_json, and Rust's Debug text

**Status**: Accepted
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
   `src/fmtf.cyr`, vendored from rasayan 2.0.1 (impetus's digit core). The spike heap is written as its backing array
   in index order. That array is the same as 1.x's because the heap transcribes std's algorithm (D9).
3. **1.x documents load.** Their f32 decimal text is read as the nearest f64 of that text (ADR 002 row 11). A 1.x
   document's `clock_ms` wins over `time_ms` (ADR 002 row 5).
4. **`Debug` is carried** (D11) as `msk_<type>_debug(sb, alternate)`, on `fmtf.cyr`'s Debug form, in each module's
   milestone beside its codecs.
5. **Golden comparison:**
   - JSON text is class A against serde_json's text of the reference values, as the Python model writes it;
   - reader rows record the value each document decodes to;
   - Debug text is class A against Rust's `{:?}` / `{:#?}` rendering of the f64 values.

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
