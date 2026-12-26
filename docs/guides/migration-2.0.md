# Migrating from mastishk 1.3.0 (Rust) to 2.0.0 (Cyrius)

mastishk 2.0.0 is the Cyrius port of the Rust crate 1.3.0. It has the same models, defaults, validation rules and
tick order, and every public function has a counterpart. This guide maps the Rust API onto the Cyrius one. It is
current for 2.1.0, which changed no public name or signature.

How the port was verified:
- **Surface:** all 214 of 1.3.0's public functions and methods have a counterpart.
- **Tests:** all 325 of 1.3.0's tests are ported (`docs/development/rust-test-ledger.md`).
- **Values:** the golden corpus holds each function's accurate value and passes on x86_64, Windows (PE) and aarch64.

[ADR 002](../adr/002-port-api-divergences.md) lists every deliberate difference, row by row, with how the corpus
still compares it. The sections below cite its rows.

The Rust crate stays on crates.io as 1.3.x for Rust consumers. There is no Rust 2.0 (ADR 001), and whether a 1.3.1
ships is the maintainer's call (D14).

## Getting the library

Declare mastishk in your `cyrius.cyml`. 2.1.0 needs cyrius 6.7.23 or later. `cyrius deps` vendors the bundle into
`lib/`, with the stdlib modules it needs:

```toml
[deps.mastishk]
git = "https://github.com/MacCracken/mastishk.git"
tag = "2.1.0"
modules = ["dist/mastishk.cyr"]
```

| Profile | Bundle | Holds | Rust 1.3.0 features |
|---|---|---|---|
| `[lib]` | `dist/mastishk.cyr` | every module, and logging through `MASTISHK_LOG` | `default` (`std`), `logging` |
| `[lib.biochemistry]` | `dist/mastishk-biochemistry.cyr` | `[lib]`, plus precursor-driven synthesis on rasayan 2.1.0 | `biochemistry`, `full` |

`[lib]` holds both Rust's default feature (`std`) and `logging` (port plan §4.2):
- Cyrius has no `std` / `no_std` split.
- An event that is filtered out costs a few nanoseconds, because each one tests the level before it formats anything.

`[lib.biochemistry]` is covered [below](#the-biochemistry-profile-d5-row-24).

```cyrius
include "lib/mastishk.cyr"

# A default brain, ticked for one second.
fn main(): i64 {
    alloc_init();
    var brain: MskBrainState;
    if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
    if (is_ok(msk_brain_state_tick(&brain, 1.0)) == 0) { return 1; }
    var arousal: f64 = msk_brain_state_arousal(&brain);   # Rust: brain.arousal()
    msk_brain_state_drop(&brain);
    return 0;
}

var r = main();
sys_exit_group(r);
```

[`docs/examples/basic.cyr`](../examples/basic.cyr) is 1.3.0's `examples/basic.rs`, and the
[usage guide](usage.md) is 1.3.0's guide, both in Cyrius.

## What stays the same

- **The models:** every formula in the source's operation order, every iteration cap and termination test, the tick
  order and the sub-stepping.
- **The defaults and constants:** generated from 1.3.0's source text, never typed by hand. This includes the six drug
  presets.
- **Validation:** the same checks in the same order, refusing the same inputs.
- **The documents:** JSON is serde_json's text, byte for byte, and 1.x saves load. Debug writes Rust's `{:?}` and
  `{:#?}` text.
- **The events:** the 64 `tracing` events, under the same targets.

## Names (D4; ADR 002 row 3)

| Rust | Cyrius |
|---|---|
| a type, `BrainState` | `MskBrainState`, with the same fields in the same order |
| a method, `brain.tick(dt)` | `msk_brain_state_tick(&brain, dt)`: the type's name in snake case, then the method's |
| `T::default()` | `msk_<t>_default(&out)`, which fills your struct |
| a module function, `coupling::apply_sleep_neurotransmitter_coupling(…)` | `msk_apply_sleep_neurotransmitter_coupling(…)` |
| a constant, `brain::MAX_SUBSTEPS` | `MSK_BRAIN_MAX_SUBSTEPS` |
| an associated constant, `LocusCoeruleusState::WAKE_RESTING_TONIC` | `MSK_REGIONS_LOCUS_COERULEUS_STATE_WAKE_RESTING_TONIC` |
| an enum variant, `SleepStage::Rem` | `MSK_SLEEP_STAGE_REM`, an integer |

Private helpers are `_msk_*`. A method that takes `&self` or `&mut self` takes a pointer, `p: *T`, called with `&x`.
A by-value builder that returns `Self` changes `*p` in place: `HpaKinetics::scale_load_timescales(self, f)` is
`msk_hpa_kinetics_scale_load_timescales(&k, f)`.

Every one of 1.3.0's 593 public items has its Cyrius name. Through 2.0.0, `scripts/surface_parity.py` checked the
mapping in the gates, and 2.0.1 retired it with the Rust text.

## f64 everywhere (D1; ADR 005; row 1)

1.3.0 kept state, parameters, `dt` and returns in f32, and used f64 only for the bridge outputs, biochemistry's rasayan
calls and the spiking clock. 2.0 is f64 throughout: every field, parameter, `dt` and result.

Results therefore differ from 1.3.0's beyond the f32 rounding wherever f32 went wrong. 1.3.0 is not tick-rate
independent at frame rates: a slow process's increment per tick falls below half an f32 ulp of its state and rounds
away. ADR 005's probe found 17 update statements that stall or drift at 60 fps, for example:
- **Allostatic load** stops at 0.5, so `is_chronic` never becomes true.
- **Receptor availability** freezes over most of its range.
- **The PK clock** stops at 6.07 days, so a long-lived drug's plasma level freezes.
- **The circadian clock** runs a simulated day in 25.4 h.

In 2.0 each of these follows its formula at every `dt`, down to the spiking network's 0.5 ms. Rust's f32 path is
measured against 2.0 (parity class F) and not reproduced.

## Errors are codes, and nothing aborts (D7; row 2)

`Result<T, MastishkError>` becomes a value-form `Result`: `Ok(payload)`, or `Err(code)` with an `MSK_ERR_*` code.

| `MastishkError` | Code |
|---|---|
| `LevelOutOfRange { name, value, min, max }` | `MSK_ERR_LEVEL_OUT_OF_RANGE` |
| `InvalidCircuit(String)` | `MSK_ERR_INVALID_CIRCUIT` |
| `InvalidSleepTransition { from, to }` | `MSK_ERR_INVALID_SLEEP_TRANSITION` |
| `NegativeTimeDelta(f32)` | `MSK_ERR_NEGATIVE_TIME_DELTA` |
| `InvalidDrugParameter(String)` | `MSK_ERR_INVALID_DRUG_PARAMETER` |
| `NonFiniteTimeDelta(f32)` | `MSK_ERR_NON_FINITE_TIME_DELTA` |

2.0 adds three codes:
- `MSK_ERR_DESERIALIZE`, for a refused JSON document (Rust's `serde_json::Error`);
- `MSK_ERR_OUT_OF_MEMORY`, for a refused allocation, where Rust aborts the process;
- `MSK_ERR_BUFFER_TOO_SMALL`, which is reserved: no 2.0 function returns it.

The codes are append-only and never renumbered. A function that fails leaves its state as it was. The library never
exits the process: there is no panic, no `unwrap` and no aborting allocation in `src/`.

The values Rust formats into an error go to a DEBUG event at the failure site. A caller holding them writes Rust's
Display text with one of four writers into a `str_builder`. Each writes as far as the builder's room allows, never
growing it, and returns the whole length, so a cut-off text can be detected:
- `msk_error_display_f`: the two time-delta variants;
- `msk_error_display_text`: `InvalidCircuit` and `InvalidDrugParameter`;
- `msk_error_display_level`: `LevelOutOfRange`;
- `msk_error_display_transition`: `InvalidSleepTransition`.

```cyrius
var nt: MskNeurotransmitterProfile;
msk_neurotransmitter_profile_default(&nt);
var t, code = msk_neurotransmitter_profile_tick_all(&nt, -1.0);   # Rust: nt.tick_all(-1.0)
if (is_err_result(t) == 0 || code != MSK_ERR_NEGATIVE_TIME_DELTA) { return 1; }
var name = msk_error_name(code);                # "NegativeTimeDelta", the variant's name
var sb = str_builder_new();
var n = msk_error_display_f(sb, code, -1.0);    # Rust's Display: "negative time delta: -1"
```

## Nested states: fields and their addresses (rows 22, 25)

A public field reads and writes in place, however deep it is: `brain.sleep.stage`, `profile.dopamine.level`,
`brain.coupling.circuit_gain.k_ne = 0.5`. A field's address can't be taken in Cyrius. To call a function on a nested
state, as Rust's `profile.dopamine.stimulate(0.4)` does, an accessor returns the field as a typed pointer:
- **BrainState:** `msk_brain_state_<field>(p)` for each of its 28 fields.
- **The transmitter profile:** `msk_neurotransmitter_profile_<transmitter>(p)` for each of its 12 transmitters.
- **The other nested structs:** `msk_hpa_state_kinetics`, `msk_coupling_params_circuit_gain` and `_region`,
  `msk_active_drug_profile` and `msk_pharmacology_state_receptors`.
- **ReceptorMap:** its 19 receptor states are reached with `msk_receptor_map_get_mut(map, subtype)`, as in Rust.

```cyrius
var profile: MskNeurotransmitterProfile;
msk_neurotransmitter_profile_default(&profile);
var dopamine: *MskTransmitterState = msk_neurotransmitter_profile_dopamine(&profile);
msk_transmitter_state_stimulate(dopamine, 0.4);   # profile.dopamine.stimulate(0.4)
var level: f64 = profile.dopamine.level;          # profile.dopamine.level

var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
msk_hpa_state_stress(msk_brain_state_hpa(&brain), 0.7);   # brain.hpa.stress(0.7)
brain.coupling.dmn_hpa_gain = 0.6;                        # brain.coupling.dmn_hpa_gain = 0.6
msk_brain_state_drop(&brain);
```

## Memory: owned buffers, clone and drop (D8; row 4)

Seven types own buffers, where Rust owned a `Vec` or a `String`:
- `MskBrainState`;
- `MskCircuit` and its `MskNeuralPopulation`;
- `MskSpikingNetwork`;
- `MskPharmacologyState`, `MskDrugProfile` and `MskActiveDrug`.

For these types:
- **Clone** with `msk_<type>_clone(&dst, &src)`, never by struct assignment, which would share the buffers.
- **Drop** with `msk_<type>_drop(&x)`, which frees the buffers and empties the value, so a second drop does nothing.
- **Moves:** a Rust move empties the source. `msk_brain_state_administer_drug(&brain, &profile, dose)`,
  `msk_pharmacology_state_administer`, `msk_active_drug_new` and `msk_circuit_add_population` take the value over
  and leave it empty.
- **Emptied values:** a dropped or moved-from value is the empty value. It clones to an empty value and grows on the
  freelist. Rust refuses a use after a move at compile time; here administering an emptied profile again is refused
  with `MSK_ERR_INVALID_DRUG_PARAMETER`.
- **An element of the same buffer:** a push or add may take one of the value's own elements, as Rust's
  `v.push(v[0].clone())` does. It is read after the buffer grows.
- **Allocators:** the buffers come from the freelist. The `_a` forms take another allocator, which the value
  remembers.
- **Refusals:** a refused allocation returns `Err(MSK_ERR_OUT_OF_MEMORY)` with everything unchanged. That includes a
  brain tick: it reserves its circuit's scratch before its first step.
- **Steady ticks:** a tick allocates nothing at a steady size. A spiking network's tick reserves up front, and a
  circuit past 32 populations keeps its scratch buffer.

```cyrius
var a: MskBrainState;
if (is_ok(msk_brain_state_default(&a)) == 0) { return 1; }   # BrainState::default() allocates its absorption cache
var b: MskBrainState;
if (is_ok(msk_brain_state_clone(&b, &a)) == 0) { return 1; }  # let b = a.clone();
msk_brain_state_drop(&b);
msk_brain_state_drop(&a);
```

Every other type holds no buffer: its `_default` fills your struct and cannot fail, and a struct assignment copies
it.

## Wide results through out-pointers (rows 20, 23, 24)

A function that returned a struct or a tuple fills the caller's instead:

| Rust | Cyrius |
|---|---|
| `bridge::brain_mood_modifiers(&brain) -> BrainMoodEffect` | `msk_brain_mood_modifiers(&brain, &effect)` |
| `coupling::sleep_neurotransmitter_targets(stage) -> (f32, f32, f32, f32, f32)` | `msk_sleep_neurotransmitter_targets(stage, out)`: five f64s in the tuple's order |
| `biochemistry::compute_biochem_flux(&p) -> BiochemFlux` | `msk_compute_biochem_flux(&p, &flux)` |

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
var effect: MskBrainMoodEffect;
msk_brain_mood_modifiers(&brain, &effect);   # let effect = brain_mood_modifiers(&brain);
var mood: f64 = effect.mood_offset;
msk_brain_state_drop(&brain);
```

## Vectors and slices (rows 4, 18, 19)

| Rust | Cyrius |
|---|---|
| `net.last_spikes() -> &[usize]` | `msk_spiking_network_last_spikes(&net, &count)`: a pointer to `count` i64 words, valid until the next call that changes the network |
| `net.neurons[k]`, `net.synapses[k]` | `msk_spiking_network_neuron(&net, k)`, `msk_spiking_network_synapse(&net, k)`: a pointer, or 0 out of range |
| `net.neurons.push(n)`, `net.synapses.push(s)` | `msk_spiking_network_push_neuron`, `msk_spiking_network_push_synapse` |
| `net.add_neuron(n) -> usize` | `msk_spiking_network_add_neuron(&net, &n)`: `Ok(index)`, or `Err(MSK_ERR_OUT_OF_MEMORY)` |
| `circuit.populations[k]` | `msk_circuit_population(&c, k)` |
| `circuit.synapses.push(s)` | `msk_circuit_push_synapse(&c, from, to, weight)`, unchecked as in Rust: a tick skips a synapse out of range |

The `Vec`s' other operations (truncate, remove, insert) are not offered, because no Rust test, benchmark or example
uses them. An index is an i64 read as unsigned, so a negative one is out of range.

## Enums (rows 9, 10, 14)

- **Unit enums** (`SleepStage`, `EegBand`, `ReceptorSubtype`, `TransporterType`, `DrugMechanism`) are integers with
  explicit values that are never renumbered: Cyrius's form of `#[non_exhaustive]`. `msk_<enum>_name(k)` gives the
  variant's name, as Debug writes it.
  - An integer outside the enum, which Rust cannot hold, is defined everywhere. Its name is `Unknown`, a `match`
    takes its `_` arm, and a lookup by it finds nothing (`msk_receptor_map_get_mut` returns 0). ADR 002 row 9 lists
    each case.
- **`SpikingNeuron`** is a tagged struct: a `kind` (`MSK_SPIKING_NEURON_IZHIKEVICH` or `MSK_SPIKING_NEURON_LIF`) and
  both payloads. `msk_spiking_neuron_izhikevich(&out, &izh)` and `msk_spiking_neuron_lif(&out, &lif)` build one.
- **`Option`s:**
  - `net.stdp = Some(rule)` becomes `msk_spiking_network_set_stdp(&net, &rule)`, and `None` is a 0 rule.
  - The network's private `spike_times: Vec<Option<f64>>` is a presence word and an f64 per neuron. JSON writes an
    absent time as `null`, as serde does.

## Text is bytes (rows 16, 18)

A drug's or a population's name is a pointer and a byte length, copied in:
`msk_neural_population_new(&pop, "excitatory", 10, …)`. A name that is not UTF-8 is refused with
`MSK_ERR_INVALID_CIRCUIT` or `MSK_ERR_INVALID_DRUG_PARAMETER`, because Rust's `String` could not hold it. Display and
Debug read text as Rust does, and Debug escapes exactly the characters rustc 1.99.1 escapes.

## The spiking clock (D13; row 5)

1.3.0 kept a private f64 `clock_ms` with a public f32 mirror `time_ms`, re-synced when the mirror was edited. 2.0 has
one public f64 `time_ms`. A 1.x document's two clocks are read as 1.3.0's own next tick would have resolved them, and
2.0 writes the one clock under both keys, so either version resumes a save from the other.

## JSON (D6; ADR 004; rows 5, 11)

| Rust | Cyrius |
|---|---|
| `serde_json::to_string(&x)` | `msk_<t>_to_json(sb, &x)`, appending to a `str_builder` |
| `serde_json::from_str::<T>(s)` | `msk_<t>_from_json(buf, n, &out)`: `Err(MSK_ERR_DESERIALIZE)` when refused, `Err(MSK_ERR_OUT_OF_MEMORY)` when an allocation is; `out` untouched either way |
| (an allocator) | `msk_<t>_to_json_a(a, sb, &x)`, `msk_<t>_from_json_a(a, buf, n, &out)`: the reader's value tree on `a` (an arena reset per document keeps repeated reads from growing the heap) |

- **The text:** writers produce serde_json's text byte for byte, each f64 in serde_json's shortest form.
- **The readers** apply serde's derive rules: defaults for missing fields, unknown fields ignored, a repeated known
  field refused, the sequence form accepted, and each type's validation where Rust's constructor validates.
- **1.x documents:** they load, their f32 text read as the nearest f64 of the decimal (row 11).
- **Three rare inputs** that serde_json reads are refused (ADR 004's amendment), all in a member the type does not
  have: a lone surrogate escape, a string or a key that is not UTF-8, and nesting past 512 levels. serde_json writes
  none of them. 2.0.x also refused or misread the integer `-0`, integers outside i64's range, a repeated key in such a
  member, and a number of about 100 KB or more whose exponent has seven or more digits; 2.1.0 treats them as serde_json
  does.

```cyrius
var nt: MskNeurotransmitterProfile;
msk_neurotransmitter_profile_default(&nt);
var sb = str_builder_new();
if (is_ok(msk_neurotransmitter_profile_to_json(sb, &nt)) == 0) { return 1; }   # serde_json::to_string(&nt)?
var text = str_builder_build(sb);
var back: MskNeurotransmitterProfile;
# serde_json::from_str(&text)?
var t, e = msk_neurotransmitter_profile_from_json(str_data(text), str_len(text), &back);
if (is_err_result(t) == 1 || back.dopamine.level != nt.dopamine.level) { return 1; }

var broken = "{\"serotonin\": }";
var t2, e2 = msk_neurotransmitter_profile_from_json(broken, strlen(broken), &back);
if (is_err_result(t2) == 0 || e2 != MSK_ERR_DESERIALIZE) { return 1; }
```

## Debug (D11)

`format!("{:?}", x)` and `format!("{:#?}", x)` are `msk_<t>_debug(a, sb, alt, &x)`, with `alt` 0 or 1. The text is
Rust's, float digits included. The writer takes the builder's allocator, so a refused growth is
`Err(MSK_ERR_OUT_OF_MEMORY)`, never an abort.

```cyrius
var nt: MskNeurotransmitterProfile;
msk_neurotransmitter_profile_default(&nt);
var sb = str_builder_new();
var t, e = msk_neurotransmitter_profile_debug(default_alloc(), sb, 1, &nt);   # format!("{:#?}", nt)
if (is_ok(t) == 0) { return 1; }
```

## Equality (row 12)

`HpaKinetics`'s derived `PartialEq` is `msk_hpa_kinetics_eq(&a, &b)`: NaN equals nothing, and −0.0 equals +0.0, as
the derive does. The five public enums are integers, compared with `==`.

## Logging (D10; rows 7, 8)

| Rust 1.3.0 | Cyrius |
|---|---|
| `logging::init()` | `msk_log_init()`, which returns the level applied |
| `logging::init_with_level("debug")` | `msk_log_init_with_level("debug")` |
| `EnvFilter` from `MASTISHK_LOG` | `MASTISHK_LOG`: level names, 0–5, and `mastishk=<level>`; other filter syntax is refused with one warning, and the default applies |
| 39 `trace!`, 25 `debug!` events | sakshi events under the same targets (`mastishk::brain`, …), each gated on the level before any field is formatted |

Rust's subscriber was the process's, and so is sakshi's level: every library that logs through sakshi shares it.
sakshi's default level is INFO, so mastishk prints nothing until its level is raised.

## Accuracy and speed (ADRs 001, 003)

- **Accuracy:** every transcendental is correctly rounded and gives the same bits on every target. Rust used the
  platform's `expf`. The golden corpus holds each function's accurate value, the formula evaluated in binary64 with
  MPFR, and the port matches it on x86_64, Windows (PE) and aarch64.
- **Speed:** 2.0 is slower. On 1.3.0's 17 benchmarks the Cyrius twins take about 10 to 19 times as long, including
  twins that call no transcendental. Correctly rounded `exp` adds to the ticks that call it often.
  [`docs/benchmarks-rust-v-cyrius.md`](../benchmarks-rust-v-cyrius.md) records each benchmark against its twin, with
  how it was measured.

## The biochemistry profile (D5; row 24)

Declare rasayan 2.1.0 beside mastishk's biochemistry bundle, and include rasayan's bundle first:

```toml
[deps.rasayan]
git = "https://github.com/MacCracken/rasayan.git"
tag = "2.1.0"
modules = ["dist/rasayan.cyr"]

[deps.mastishk]
git = "https://github.com/MacCracken/mastishk.git"
tag = "2.1.0"
modules = ["dist/mastishk-biochemistry.cyr"]
```

```cyrius
include "lib/rasayan.cyr"
include "lib/mastishk-biochemistry.cyr"

# Precursor-driven synthesis: a well-fed resting state's fluxes, blended into a profile's baselines.
fn main(): i64 {
    alloc_init();
    var precursors: MskPrecursorState;
    msk_precursor_state_default(&precursors);
    var flux: MskBiochemFlux;
    msk_compute_biochem_flux(&precursors, &flux);   # let flux = compute_biochem_flux(&precursors);
    var profile: MskNeurotransmitterProfile;
    msk_neurotransmitter_profile_default(&profile);
    msk_apply_biochem_flux(&profile, &flux, 0.5);
    return 0;
}

var r = main();
sys_exit_group(r);
```

1.3.0 narrowed rasayan's six f64 results to f32. 2.0 keeps them as f64.

## Edge cases that differ (rows 6, 15, 17, 21, 26, 27)

- **The four `f32::EPSILON` guards** keep their value, 2⁻²³, so each behaves as in 1.3.0. π and ln 2 are f64.
- **`x as u64` from a float** saturates at 2⁶³ − 1 rather than 2⁶⁴ − 1, because Cyrius integers are i64. Neither of
  its two sites can tell the difference.
- **`SleepState.cycles_completed`** wraps to 0 past 2³² − 1, as 1.3.0's release build does. Its debug build
  panicked there.
- **`AppliedModulation`'s four fields** are ordinary fields, since Cyrius has no field privacy. They are BrainState's
  bookkeeping: writing one changes what the next tick removes.
- **Light past about 10¹⁵⁴ lux** (2.0.1). 1.3.0's melatonin light factor computes inf/inf there, and melatonin and
  alertness stay NaN until the light changes. 2.0.1 gives the factor's limit, 90% suppression.
- **A saved `applied` drug-effect ledger with `active: false` and an effect in it** (2.0.1) is refused with
  `MSK_ERR_DESERIALIZE`. 1.3.0 reads it, and its next tick subtracts an offset nothing added. Neither version writes
  one.
