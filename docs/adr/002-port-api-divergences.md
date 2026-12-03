# 002 — API divergences from Rust 1.3.0

**Status**: Accepted
**Date**: 2026-12-02

## Context

The Cyrius API follows the Rust API, but some Rust shapes have no Cyrius equivalent:
- f32 state, under the accepted f64 decision (ADR 005);
- `String` error payloads;
- owned `Vec`s, a `BinaryHeap` and a data-carrying enum;
- array fields.

Some spec behaviour may also turn out to be wrong, and must not be copied. The Rust code is frozen (ADR 001), so
every such difference is made in the port only. Each one is named here, so that the parity harness can still compare
the function rather than exempt it.

## Decision

Each row differs from the spec on purpose; its last column says how the golden corpus still compares it. Rows 1–14
are the port plan's §4.3 list and the D-decisions that shape the API. Further rows are appended one per function
family as the port finds them, with **As built** notes as modules land. Anything that moves results noticeably goes
to the maintainer first, and the decision is quoted here.

| # | Rust 1.3.0 | Cyrius 2.0.0 | Golden comparison |
|---|---|---|---|
| 1 | f32 state, parameters, `dt` and returns throughout; f64 only in the bridge outputs, biochemistry's rasayan calls and the spiking clock | f64 throughout (D1, ADR 005) | the accurate f64 value (classes A–T); Rust's f32 path measured as class F, not gated |
| 2 | `MastishkError`: `LevelOutOfRange { name, value, min, max }`, `InvalidCircuit(String)`, `InvalidSleepTransition { from, to }`, `NegativeTimeDelta(f32)`, `InvalidDrugParameter(String)`, `NonFiniteTimeDelta(f32)`, with thiserror's Display text | `MSK_ERR_*` codes, append-only, numbered at M1 in variant order, plus Cyrius-only `MSK_ERR_OUT_OF_MEMORY`, `MSK_ERR_DESERIALIZE` and `MSK_ERR_BUFFER_TOO_SMALL` (D7). `msk_error_name(code)` and `msk_error_message(code)` exist. The payload values go to a level-gated sakshi event at the failure site. **As built (M1 part 1):** a caller holding a payload writes thiserror's whole Display text with `msk_error_display_f` (the two time-delta variants), `msk_error_display_text` (InvalidCircuit, InvalidDrugParameter), `msk_error_display_level` and `msk_error_display_transition`. Each writes into the caller's str_builder as far as it fits, never growing it, and returns the whole length, so a cut text is detectable; the failure events are built by the same writers | the error **code**, class A; every variant's Display text (`error::MastishkError::display_*`, 256 rows), class A |
| 3 | methods on types; `impl Default for T` | free functions `msk_<type>_<method>(p, …)` taking `p: *T`; `msk_<type>_default(out)`, filled from constants generated from the `Default` literal (rasayan ADR 0002 row 10's pattern) | per function, by its class |
| 4 | owned `Vec`s in `SpikingNetwork` (7), `Circuit` (2), `DrugProfile` (2), `PharmacologyState` (1) and the absorption cache (1); a `BinaryHeap<SpikeEvent>`; `Clone` deep-copies them | freelist-owned strided buffers with reserved capacity; `msk_<type>_drop` and a deep `msk_<type>_clone(dst, src)`. No allocation in a steady-state tick (D8). `last_spikes() -> &[usize]` is a (pointer, count) view, valid until the next mutating call | element-wise, class A / B |
| 5 | `SpikingNetwork.time_ms` is a public f32 mirror of a private f64 `clock_ms`, re-synced when the mirror is edited | one public f64 `time_ms`; no mirror and no resync (D13). On reading a 1.x document, `clock_ms` wins over `time_ms` when present | reader rows, class A |
| 6 | four `f32::EPSILON` guards: `autonomic` total, `hpa` half-saturation floor, `neurotransmitter` glutamate, LIF `tau_m` floor; `f32::consts::PI` in chronobiology's ramp | the guard value kept, `_MSK_GUARD_EPSILON` = 2⁻²³, so each guard behaves as in 1.3.0; f64 π (D12). **As built (M2b part 1):** pharmacology's `core::f32::consts::LN_2` (the elimination rate ke = ln 2 / t½) is the f64 constant `_MSK_LN_2`, as π is | rows at each guard ±1 ulp, class A on the branch taken |
| 7 | `tracing` events and spans (64 sites) | sakshi events under Rust's target names through level-gated helpers `_msk_trace` / `_msk_debug` / `_msk_warn`; spans through gated helpers only (sakshi's raw spans have no level check) (D10). **As built (M1 part 2):** 1.3.0 has 39 `trace!` and 25 `debug!` sites, and no `warn!` and no span, so there is no `_msk_warn` and no span helper. A site tests `_msk_trace_on()` / `_msk_debug_on()` first: 5 ns a site with the event filtered out, against 3 ns for an empty call. Its event is `<target>: <message> <key>=<value> …` (an f64 in Display form, a `%` text as Display writes a String, a `?` enum as its Debug name), built on the stack and never allocating. The f64-only sites (1–4 fields) call `_msk_trace_f1`…`_f4` / `_msk_debug_f1`…`_f3`, which keep the event buffer out of the tick's frame; the rest build with `_msk_ev` and the `_msk_ev_*` appenders | not compared (sakshi's line format); each helper's text pinned in its module's tests (`tests/logging.tcyr` for the helpers) |
| 8 | `EnvFilter` directives in the `logging` feature's subscriber | `MASTISHK_LOG` via `getenv`: level names and `mastishk=<level>`; other syntax refused with a warning (rasayan ADR 0002 row 8's grammar; details as built at M1). **As built (M1 part 2)**, rasayan's reading with mastishk's name. The port reads a comma-separated list of level words (a name in any ASCII case, or a decimal 0–5 with leading zeros, `0` off; after `mastishk=` an optional `+`) and `mastishk`, `mastishk=` (every level) and `mastishk=<word>` items. The last mastishk item wins over the last level word. A list with no item is OFF for the variable and ERROR for the default. Anything else is refused with one warning, and the default applies (a refused default is ERROR). Rust reads some refused forms as directives the port doesn't carry: a misspelled or blank-padded level is a target (mastishk goes OFF), a prefix such as `mastish=` or `m=` matches every mastishk target, `mastishk::hpa=…` sets one module, other crates' directives apply to them. It rejects the rest itself, and then both use the default | 196 parsing rows, class A, the port's level for each form (`logging.tsv`). `logging_xcheck.py` compares the same forms with what Rust's own filter gave them for rasayan 2.0.1 (the same statement and tracing-subscriber 0.3.23): 98 read and identical, 37 refused with Rust's level anyway, 61 refused where Rust's differs (port-parity §4.2) |
| 9 | `#[non_exhaustive]` unit enums `EegBand`, `TransporterType`, `ReceptorSubtype`, `SleepStage`, `DrugMechanism` | integer enums with `MSK_` members and explicit, never-renumbered values; a function returns one as an i64 (Cyrius enums cannot be a return type). **As built (M2a part 2):** a member's value is its variant's declaration index, `MSK_<ENUM>_COUNT` follows the last, and `msk_<enum>_name(k)` gives the variant's name. An integer outside the enum, which Rust cannot hold, is defined: its name is `Unknown` (Debug and serde write it; no reader takes it), `msk_receptor_occupancies_get` reads 0.0 for it, `msk_receptor_occupancies_add` changes nothing, and `msk_receptor_map_get` / `get_mut` return 0 (a null `*MskReceptorState`; Rust's two references are one pointer here) | class A: each variant's name and serde text, its documents read (the read value compared as an integer); the outside values in `tests/receptor.tcyr` |
| 10 | the data-carrying `SpikingNeuron { Izhikevich(IzhikevichNeuron), Lif(LifNeuron) }` | a tagged struct, a kind plus both payloads (port plan §8.3), until the `enum E: union` proposal ships (`cyrius/docs/development/proposals/2026-12-02-data-carrying-enum-variants.md`). **As built (M2b part 1):** pharmacology's private `Absorption` (four variants of one to three f64s) takes the same form, `_MskAbsorption { kind; a; b; c }`, its unused payload words 0.0; its Debug writes the variant as Rust's derive does (`Bateman { ka: …, ke: …, norm: … }`) | serde's externally tagged JSON (`{"Izhikevich":{…}}`) byte for byte, class A |
| 11 | 1.x JSON documents hold f32 values as serde_json's shortest f32 text | read as the nearest f64 of the decimal text, not rounded through f32 first (D6) | reader rows over 1.x documents, class A |
| 12 | `derive(PartialEq)` on 7 types | `msk_<type>_eq` for the public ones | class A |
| 13 | `[f32; N_TRANSMITTERS]` arrays in the private `AppliedDrugEffects` and `PendingEffects` ledgers | 12 consecutive f64 fields and an index helper (array fields are a syntax error at 6.7.18), until the inline-array-field proposal ships (`cyrius/docs/development/proposals/2026-12-02-inline-fixed-array-struct-fields.md`) | the ledger's effect through every pharmacology row; its JSON as the one 12-element array serde writes, class A |
| 14 | `spike_times: Vec<Option<f64>>` | an f64 per neuron plus a presence byte | JSON `null` for an absent time, class A |
| 15 | `x as u64` from a float: brain's `(dt / max_step).ceil() as u64` and Izhikevich's `(dt_ms / MAX_STEP_MS) as u64`. Rust saturates at 2⁶⁴ − 1 | `_msk_f64_to_u64` saturates at i64::MAX (2⁶³ − 1), because the port's integers are i64. Below 2⁶³ it is Rust's cast exactly: NaN and negatives give 0, and it truncates inside. Neither site can tell the difference: brain clamps to `MAX_SUBSTEPS`, and Izhikevich's loop is unbounded at such a `dt` in both (M0 part 2a, port-parity §0.2) | the golden `f64::as_u64` rows: Rust's value below 2⁶³, this row's at and past it (noted), class A |
| 16 | a `String` payload (`LevelOutOfRange.name`, `InvalidCircuit`, `InvalidSleepTransition`'s `from` and `to`; at M2b and M4 the `name` of `DrugProfile` and `Population`) is UTF-8 by type. Its `{:?}` escapes the chars rustc's `char::escape_debug_ext` marks, from rustc's own Unicode tables | a text is bytes. Display and Debug read it as `String::from_utf8_lossy` does: each maximal ill-formed subpart becomes one U+FFFD (`_msk_utf8_next`). **As built (M1 part 3b):** Debug escapes exactly the code points rustc 1.99.1 escapes (Unicode 17.0.0), as pravash's Rust generator recorded them char by char: `src/str_debug_data.cyr`, 910 ranges, vendored by `scripts/vendor_str_debug.py`. Part 1 had rebuilt the set from the general category and Grapheme_Extend instead, and that rule is wrong on 6 code points: rustc escapes the four Hangul fillers (Lo) and writes U+FF9E–U+FF9F (Lm, Grapheme_Extend) as they are. A Rust toolchain on another Unicode version may differ on code points assigned between the two | `error::str::debug` (170 rows, each kind of char rustc treats its own way, the six among them) and the lossy `display_text` rows, class A |

## Consequences

- **Positive**
  - Every difference is named, with how it is still compared, so no row is exempted silently.
  - Consumers get one migration list (`docs/guides/migration-2.0.md`, M8) drawn from this table.
- **Negative**
  - The 2.0 API differs from 1.x in type (f64) and shape (free functions, codes, out-pointers). Consumers migrate.
- **Neutral**
  - Rows 10 and 13 are stand-ins; each becomes an ordinary port detail when its Cyrius proposal ships.

## Alternatives considered

- **Mirror Rust's shapes literally**, e.g. f32 fields, a `Vec` of pointers to allocated structs, and error strings.
  Rejected: each fights the language (§1.2 of the port plan) or the bump heap, and none is how a Cyrius library is
  built.
- **Leave differences undocumented and exempt their rows.** Rejected: a row that is not compared is not checked.
