# scripts/oracle — mastishk's reference: golden rows, generated data, and their checks

The reference is **accuracy** (ADR 001): each golden value is its function evaluated in binary64 with correctly
rounded primitives (MPFR), in the operation order of mastishk 1.3.0's source. 1.3.0 is the **functional spec**: its
values (every const, Default literal, preset and name) are in `spec_values.py`, frozen at 2.0.1, and these tools read,
compile and run no Rust. The parity harness (`tests/parity.tcyr`) replays every row against the Cyrius port, the
second implementation. Python 3 (stdlib only) and MPFR (`libmpfr.so.6`, through ctypes).

```sh
python3 -I -B scripts/oracle/gen.py --write .        # write tests/golden/ (never committed) and the generated files
python3 -I -B scripts/oracle/gen.py --check .        # regenerate in memory: golden digests and generated files agree
python3 -I -B scripts/oracle/gen.py --digests .      # rewrite digests.txt, after a reviewed change only
python3 -I -B scripts/oracle/mpfr_ref.py             # the MPFR binding's self-checks
python3 -I -B scripts/oracle/mpfr_ref.py --check .   # every class-C row against MPFR
python3 -I -B scripts/oracle/rounding_cases.py --check   # tests/rounding_data.cyr is what MPFR gives
python3 -I -B scripts/oracle/cr_verify.py --quick    # ganita's exp, ln, pow and cos against MPFR, 1/10 of 5 million
```

| File | What it is |
|---|---|
| `golden.py` | Format 1: the token codec and the file writer. Vendored from rasayan 2.0.1, with class F added |
| `mpfr_ref.py` | The MPFR binding: correctly rounded `exp`, `log`, `pow` and `cos` in binary64, and in binary32 for class F's model of 1.3.0's f32 path; the self-checks; `--check` |
| `spec_values.py` | 1.3.0's values, frozen at 2.0.1 when the generators stopped reading the Rust text (audit T7): each spec function's value, as a Python literal. A change edits a value here |
| `textform.py` | Rust's text forms of a value, modelled in Python: serde_json's and Display's f64 text and Debug's rendering, for the JSON and Debug rows (until 2.0.1, `rustsrc.py`, which also held the readers of the Rust text) |
| `gen.py` | The generator: each module's input vectors, accurate outputs and generated files |
| `rounding_cases.py` | Writes `tests/rounding_data.cyr`: the 60 hardest published arguments and thresholds of `exp`, `ln`, `cos` and `pow` with MPFR's results, for `tests/rounding.tcyr` |
| `cr_verify.py` | ganita's four correctly rounded functions, as the pinned toolchain ships them, against MPFR on ELF, aarch64 and PE: about 10⁶ arguments each, mastishk's call sites among them (`--quick`: a tenth) |
| `digests.txt` | One sha256 per golden file (D2): `--check` requires the corpus to match it, on any host |

## Format 1

One row per call: `fn <TAB> class <TAB> inputs <TAB> outputs <TAB> note`.
- **Inputs and outputs** are space-separated typed tokens, or `-` when empty:
  - `f:<16 hex>` is an f64's bits;
  - `i:<decimal>` is an integer;
  - `s:<pct>` is percent-encoded text;
  - `e:<Enum>.<Variant>` is an enum value;
  - `n:` is None;
  - `E:<Variant>` is an error;
  - `v:<len>` is a sequence.
- **The note** is for people; the harness ignores it.
- **Classes** follow port plan §6.1:
  - A: exact;
  - B: arithmetic, ≤ 2 ulp, expected 0;
  - C: transcendental, 0 ulp;
  - D: iterative;
  - T: trajectory;
  - F: functional, measured, never gated.

## What's generated (M0 part 2, then M1)

| Output | Rows / lines | What it is |
|---|---|---|
| `tests/golden/constants.tsv` | 53 | Every scalar const of the spec's library code (49 f64, 4 integers; one tuple as two values), class A. Under D1 an f32 const is the nearest f64 of its decimal text, and an expression is evaluated in binary64. The one non-scalar item, `TransmitterTarget::ALL`, is excused to pharmacology's enum rows (M2b); `gen.py` proves the coverage |
| `tests/golden/math.tsv` | 5,823 | Each std method the library calls (port plan §8.1): `abs`, `neg`, `is_finite`, `is_nan`, `min`, `max`, `clamp`, `ceil`, `as_u64` (A); `powi(2)`, `rem_euclid(24)` (B); `exp`, `ln`, `cos`, `powf` (C, MPFR). It covers special values, mastishk's ranges and seeded draws (xorshift64*) |
| `tests/golden/error.tsv` | 660 | error.rs (M1 part 1), class A: `validate_dt` (228); each variant's message from its `#[error]` text (6); thiserror's Display of every variant (256), read from the spec's format strings (`gen.display_variant`); Rust's `{:?}` of a str (170, `textform.debug_str`), every escape branch and ill-formed UTF-8 read as `from_utf8_lossy` reads it |
| `tests/golden/logging.tsv` | 196 | logging.rs (M1 part 2), class A: the level `init` and `init_with_level` give mastishk's 16 event targets for each `MASTISHK_LOG` form and default (ADR 002 row 8's grammar; a refused form takes the default, noted). `logging_xcheck.py` compares the forms with Rust's own filter through rasayan 2.0.1's measurement |
| `tests/golden/json.tsv` | 20,436 | M1 part 3a, class A: serde_json 1.0.154's text of 9,498 doubles (60 exact ties among them) and Rust's Display of each; a String, u32, usize, bool, Option<f64>, `Vec<f64>`, `[f64; 12]` and TransmitterState written; 1,245 documents read as those kinds, the value correctly rounded. The reader model is rasayan's, and `json_xcheck.py` runs it over rasayan's 19,943 rows of serde_json's own output |
| `tests/golden/debug.tsv` | 9,544 | M1 part 3b, class A: Rust's `{:?}` of the json doubles, and the derived Debug of each shape mastishk's types are made of (a TransmitterState, `Option<f64>`, `Vec<f64>`, an Option and a Vec of TransmitterStates, `Vec<Option<f64>>`, `Option<Vec<f64>>`), `{:?}` and `{:#?}` per row. `debug_xcheck.py` runs both models over pravash's recordings of rustc |
| `tests/golden/neurotransmitter.tsv` | 2,098 | M2a part 1: every public method of TransmitterState and NeurotransmitterProfile over each field's edges and seeded states (ticks class C at 0 ulp: `exp` by MPFR), the profile's Default, five trajectories (class T), the serde documents (2.0's, a 1.x save without the three later transmitters, sequence forms of 9 to 14 entries, serde's refusals) and the Debug text in both forms |
| `src/neurotransmitter_data.cyr` | 37 consts | `NeurotransmitterProfile::default()`'s values, read from its literal and its three serde default functions |
| `tests/golden/receptor.tsv` | 7,637 | M2a parts 2 and 3: TransporterType and ReceptorSubtype (each variant's Debug and serde text, 78 documents read, cross-checked by `json_xcheck.py` against pravash's 20 serde_json recordings of unit enums), ReceptorState's `new` and `tick` with `relax`, `time_to_reach` and the EMA factor alone (class C at 0 ulp: `exp` and `ln` by MPFR), seven trajectories (class T), ReceptorOccupancies' Default, `get`, `add` and `net_of`, ReceptorMap's Default, `get`, `get_mut`, `is_quiescent` and `tick_all` (class C) with three trajectories, and every type's documents and Debug text |
| `src/receptor_data.cyr` | 4 lists, 77 consts | receptor.rs's variant and field names, read from the source, as tables of a string literal's bytes; ReceptorMap::default()'s 76 values from its literal and its ten serde default functions, and the count of its required fields |
| `tests/golden/pharmacology.tsv` | 4,995 | M2b: `hill_equation` (class C: `pow` by MPFR), DrugMechanism, ReceptorBinding and TransporterBinding (serde and Debug), the private Absorption (`new`, `relative_concentration`, Debug) and `solve_rate_ratio` with its iteration count (class C: `exp` and `ln` by MPFR), the private transmitter maps and `mean_availability`; the six DrugProfile presets (read from the source's constructors), DrugProfile's and ActiveDrug's documents and Debug, ActiveDrug's `new`, PK step (class C) and courses (class T), `is_negligible` and occupancies, and the absorption cache's hits, eviction and Debug; PharmacologyState scenarios (class T), each a course of administer, run, remove_effects and 1.1-snapshot ops from a default state, the whole state after; PharmacologyState's documents written and read (1.1 saves among them, the serde attributes read from the source) and its Debug text |
| `src/pharmacology_data.cyr` | 14 lists, 5 tables, the presets | pharmacology.rs's variant and field names, and its private `match` maps (`receptor_to_transmitter`, `transmitter_receptors`, `transporter_to_transmitter`) as tables, each checked to cover its enum |
| `tests/golden/hpa.tsv` | 1,881 | M3 part 1: HpaKinetics' and HpaState's Defaults, `scale_load_timescales` (class B), the derived PartialEq, the private `per_second` and `rate` (class B), `decay` (class C: `exp` by MPFR) and the two load rates; `stress` (class B), `is_stressed`, `is_chronic`, `tick` over seeded states and every `dt` edge (class C); 27 scenarios (class T): each Rust test's run, the 66 min cortisol half-life, ten days to chronic and thirty to recover, the acute peak's height and minute, dt-independence of a stressor's first ten minutes; both types' documents written and read (HpaKinetics' container `#[serde(default)]`, 1.x saves without `sensitization` and `kinetics`; the serde attributes read from the source) and Debug text |
| `src/hpa_data.cyr` | 2 lists, 17 consts | hpa.rs's field names, and HpaKinetics::default()'s and HpaState::default()'s values from their literals |
| `tests/golden/chronobiology.tsv` | 6,281 | M3 part 2: CircadianState's Default (class C: its literal, then `update_rhythms`), `tick` over seeded states and every `dt` edge, `update_rhythms`, the setters, `serotonin_photoperiod_modifier` and `alertness` (class B); the private waveforms: `wrap_24` (every range edge, the Rust test's grid, the `rem_euclid` fallback) and `wrapped_offset` (class B), `smooth_ramp` and the melatonin, cortisol and temperature curves over 24 h at 1 min (class C: `cos` and `exp` by MPFR, π the f64 nearest), the light factor (class B); the Rust tests' max_by_hour extremes and 13 scenarios (class T); documents written and read (1.x saves without the two `default = "…"` fields) and Debug text |
| `src/chronobiology_data.cyr` | 1 list, 7 consts | CircadianState's field names, and its Default's literal (before `update_rhythms`), the two serde default functions' values among it |
| `tests/golden/sleep.tsv` | 2,274 | M3 part 3: SleepStage's Debug and serde (each variant, serde_json's refusals); SleepState's Default, `is_asleep` and the two per-stage maps (class A), `sleep_pressure` (class B), `tick_adenosine` over seeded states and every `dt` edge (class C: `exp` by MPFR), `fall_asleep` and `wake_up` (class A); the private `nrem3_duration` and `rem_duration` (the 1-min NREM3 threshold, the pressure floor, the caps) and `next_transition` at each threshold and one ulp either side (class B); `tick_stage_transitions` with the transitions it made, from a night's states and at the 64-transition cap ±1 ulp (class B); 31 scenarios (class T): the Rust tests' runs and full nights at 1 s to 8 h steps, with transition counts, each stage's hours, NREM3's and REM's by cycle and the stage sequence; documents written and read (1.x saves without `post_nrem3`, the u32 range) and Debug text |
| `src/sleep_data.cyr` | 2 lists, 17 consts | SleepStage's variant names, SleepState's field names, its Default's literal, and the arms of `recovery_multiplier` and `consolidation_rate`, one const per stage |
| `tests/golden/inflammation.tsv` | 868 | M3 part 4: InflammationState's Default, `tick` over seeded states and every `dt` edge (class C: four `exp`s by MPFR), `infect` and `tryptophan_depletion` (class B), 14 scenarios (class T: the Rust tests' runs, the 72 h time course with the cytokine and sickness peaks, a 6 h course at steps from 1 s to 6 h), documents written and read, Debug text |
| `tests/golden/gut_brain.tsv` | 720 | M3 part 4: GutBrainState's Default, `tick` (class C: two `exp`s), the two modifiers (class B), 9 scenarios (class T), documents and Debug text |
| `tests/golden/autonomic.tsv` | 734 | M3 part 4: AutonomicState's Default, `tick` (class C: one `exp`), `balance` with its f32::EPSILON guard ±1 ulp (class B), 9 scenarios (class T), documents and Debug text |
| `src/inflammation_data.cyr`, `src/gut_brain_data.cyr`, `src/autonomic_data.cyr` | 1 list and 4, 4 or 3 consts each | each state's field names and its Default's literal |
| `tests/golden/regions.tsv` | 16,233 | M4 parts 1 and 2: the ten region states — each Default, `tick` over seeded states and every `dt` edge (class C: the `exp`s by MPFR), each action over states × its argument's edges and each reading over the states (class B; `is_habitual` and `is_craving` class A), the multi-argument ticks (`tick_toward`, the raphe's `tick` and `tick_with_autoreceptor`, the insula's unchecked `update_from_body`) over their arguments' edges (class C), 56 scenarios (class T: the Rust tests' runs, 60 fps runs, refused steps), documents written and read, Debug text |
| `src/regions_data.cyr` | 10 lists, 42 consts | each region state's field names and its Default's literal |
| `tests/golden/dmn.tsv` | 2,000 | M4 part 3: DmnState's Default, `tick` (class C: the fade's `exp`, skipped at a zero depth), `meditate` and `update_rumination` over their arguments' edges (class C), `engage_task`, `rest` and `self_referential` (class B), 10 scenarios (class T: the Rust tests' runs), documents and Debug text |
| `tests/golden/eeg.tsv` | 606 | M4 part 3: EegBand's Debug and serde; EegState's Default, `tick_toward` over five target states × nine `dt` (class C), `dominant_band` on ties and NaNs (class A), `total_power` (class B), 4 scenarios (class T), documents and Debug text |
| `src/dmn_data.cyr`, `src/eeg_data.cyr` | 1 list and 4 consts; 2 lists and 5 consts | DmnState's field names and Default; EegBand's variants, EegState's field names and Default |
| `tests/golden/circuit.tsv` | 2,820 | M4 part 4: NeuralPopulation's `new` (names with escapes), `tick` over 24 states × 10 inputs × 11 `dt` (class C: the `exp` by MPFR; τ ≤ 0 and NaN take the instant path) and `activation`; InvalidCircuit's reason text; 22 circuits built and run (class T: every Rust test's, both Rust benches' circuits, the 33- and 40-population heap path, Hebbian runs, gains, hand-built synapses); the three types' documents written and read and their Debug text |
| `src/circuit_data.cyr` | 3 lists | NeuralPopulation's, Synapse's and Circuit's field names |
| `tests/golden/spiking.tsv` | 5,226 | M5a: the four Izhikevich presets and the Defaults (class A); `euler_step` over 24 neurons × 6 inputs × 5 steps and Izhikevich's `tick` over 12 neurons × 4 inputs × 20 `dt` across the fast path and the sub-step counts, with the steps taken (class B); LIF's `tick` over 28 neurons × 6 inputs × 17 `dt` at the refractory boundaries and the τ floor, and BCM's `update_threshold` (class C: the `exp` by MPFR); BCM's `weight_change` (class B); 38 firing runs (class T); the six types' documents written and read and their Debug text; M5b part 1: SpikingNetwork's refusal reasons (class A) and 36 networks built and run from op streams (class T: every Rust test's, both Rust benches' 100-neuron networks for 10⁴ ticks, delivery at the 1e-9 tolerance, negative, NaN, −0 and +inf delays, heap ties, NaN and +inf clocks, STDP's window edges and a clock that stands still, directly pushed neurons and synapses), each with the full state, the heap's array in index order and a digest of every tick's spike indices; M5b part 2: nine networks' JSON and Debug text (class A), nine runs that write the network out and read it back mid-run (class T: Rust's serde tests, and reloads the model asserts change nothing), and 70 documents read, each then ticked once (class T: the port's own, 1.x ones with the f32 clock mirror equal, edited and absent, the defaults, both forms, an unordered heap, mismatched lengths, unknown keys and refusals) |
| `src/spiking_data.cyr` | 8 lists and 38 consts | the seven types' field names (SpikingNetwork's 11 as Debug lists them; serde skips `spiked`) and SpikingNeuron's variants; the four Izhikevich presets and the LIF, STDP and BCM Defaults |
| `tests/golden/coupling.tsv` | 15,558 | M6 part 1: the three parameter structs' Defaults and the sleep stage's targets (class A); every coupling over its inputs' edges, one step, sampled deterministically from each function's product of edge values (class C where an `exp` is taken, else B); the Rust tests' loops and longer runs (class T); the arousal coupling through circuit op streams; the structs' JSON, Debug and documents |
| `src/coupling_data.cyr` | 3 lists and 44 consts | the three parameter structs' field names, their Defaults (max_step_seconds through `default_max_step_seconds()`) and sleep_neurotransmitter_targets's arms, one const per stage and transmitter |
| `tests/golden/brain.tsv` | 4,155 | M6 part 2: brain.rs's six leaf types — each Default, `to_json`, `debug` and documents (an AppliedModulation without `serotonin_baseline_offset` among them); InteroceptiveState's `update_from_autonomic` over 120 argument pairs and AgeProfile's `pfc_maturation` (class C: the `exp`s by MPFR); OpponentProcess's `tick` over every `dt` edge (class C); the actions, readings and `td_error` (class B); runs (class T); and the private `scale_odds` (class B) and `lc_resting_tonic` (class A, an outside stage included). M6 part 3a: BrainState's Default whole (class A), and 56 states built by its small methods and word sets, each with its arousal and stress (class B). M6 part 3b: the tick (class T): single ticks over 20 states × 9 dts, the sub-step split's boundaries, the Rust tests' runs of up to an hour, dt-independence over 600 s. M6 part 3c: BrainState's JSON and Debug (7 states), 57 documents read (25 refused), 6 runs reloaded mid-run. M6 part 3d: 6 reference sessions (class T), a 22-value digest at each snapshot and the whole brain at the end |
| `src/brain_data.cyr` | 7 lists and 40 consts | the six leaf types' field names and their Defaults' literals, lc_resting_tonic's four sleep-stage arms, BrainState's 28 field names and the step's EEG targets for the four sleep stages |
| `tests/golden/bridge.tsv` | 792 | M7 part 1: each of bridge.rs's 30 single-state functions over its state's edges (class B; the EEG band class A), `brain_mood_modifiers` over 10 brain states (class B), bhava's call shape as three sessions (class T), BrainMoodEffect's JSON, Debug and 48 documents (class A) |
| `src/bridge_data.cyr` | 1 list | BrainMoodEffect's 28 field names |
| `tests/golden/biochemistry.tsv` | 1,258 | M7 part 2: PrecursorState's Default, JSON, Debug and documents; `compute_biochem_flux` over seeded precursors and each field's edges, `apply_biochem_flux` over profiles × fluxes × blends, the two kinetic wrappers over their inputs' edges (class B); BiochemFlux's JSON, Debug and documents (class A). rasayan's bridges modelled from `lib/rasayan.cyr`'s text; replayed by `tests/parity_biochemistry.tcyr` |
| `src/biochemistry_data.cyr` | 2 lists, 7 consts | PrecursorState's and BiochemFlux's field names, PrecursorState's Default |
| `tests/golden/modules.txt` | 24 | The module list the harnesses read (each skips the other's) |
| `docs/examples/basic.expected` | 23 lines | M8 part 1: `examples/basic.rs`'s output on the f64 model, its statements read from the Rust text; every printed value checked clear of a rounding midpoint (`fixed3`). The gates run `docs/examples/basic.cyr` on three targets against it |
| `src/constants.cyr` | 54 consts | Every scalar const as a Cyrius const: `MSK_<MODULE>_[<SCOPE>_]<NAME>` for a public one, `_MSK_…` for a private one, under its Rust doc comment |
| `tests/parity_const.cyr` | — | The harness's `const` dispatcher, one comparison per constant |

Rust 1.100's semantics for `min`, `max`, `clamp`, `ceil` and the casts are rasayan's recorded ones (its probe 0 and
port-parity §0). mastishk's probe 0 reproduced rasayan's byte for byte on cyrius 6.7.18 (`docs/development/
port-parity.md` §0).
