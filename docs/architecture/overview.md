# Architecture overview

> **Mastishk** (Sanskrit: मस्तिष्क, brain): computational neuroscience engine

mastishk 2.x's layout and data flow. This is 1.3.0's architecture overview, for the Cyrius port.

## Module map

`src/` holds one file per Rust module. A module's generated constants, defaults and name tables sit beside it as
`src/<module>_data.cyr`. No file includes another: `cyrius.cyml`'s `[lib]` list is the concatenation order, and
`cyrius distlib --all` bundles it into `dist/mastishk.cyr` (`[lib.biochemistry]` into
`dist/mastishk-biochemistry.cyr`).

```
mastishk/
├── src/                        — in [lib] order
│   │  ── Foundations ──
│   ├── constants.cyr           — every 1.3.0 const, generated from scripts/oracle/spec_values.py
│   ├── mathx.cyr               — Rust's min, max, clamp and `as u64`, inlined where a tick calls them;
│   │                             f64 π and ln 2, the f32::EPSILON guard
│   ├── str_debug_data.cyr      — the characters rustc's {:?} escapes (vendored from pravash 2.0.1; a const literal)
│   ├── error.cyr               — MSK_ERR_* codes, their names and messages, Rust's Display writers
│   ├── logging.cyr             — MASTISHK_LOG and the level-gated event helpers (sakshi)
│   ├── json.cyr, debug.cyr     — the JSON and Debug primitives every type's codec is built from
│   ├── owned.cyr               — freelist-owned buffers: grow, clone, drop
│   │
│   │  ── Core neuroscience ──
│   ├── neurotransmitter.cyr    — 12 transmitters: monoamines, GABA/glutamate, neuropeptides,
│   │                             ACh, histamine, endocannabinoid, orexin, BDNF. Tonic + phasic DA
│   ├── hpa.cyr                 — CRH→ACTH→cortisol cascade, allostatic load, sensitization/kindling
│   ├── chronobiology.cyr       — SCN pacemaker, melatonin, asymmetric cortisol CAR,
│   │                             temperature, photoperiod/seasonal effects
│   ├── sleep.cyr               — Borbély two-process model, NREM/REM ultradian cycles,
│   │                             adenosine, automated stage transitions
│   ├── dmn.cyr                 — DMN/TPN anticorrelation, rumination, meditation
│   │
│   │  ── Pharmacology ──
│   ├── receptor.cyr            — 19 receptor subtypes; desensitization (agonist) and
│   │                             upregulation (antagonist) ODE, solved exactly per step
│   ├── pharmacology.cyr        — drug profiles, PK lifecycle, Hill equation, transporters
│   │                             (SERT/DAT/NET), 6 preset drugs, removable effect ledger
│   │
│   │  ── Body systems ──
│   ├── inflammation.cyr        — microglia, cytokines, sickness behavior, IDO pathway
│   ├── gut_brain.cyr           — enteric serotonin, vagal tone, microbiome
│   ├── autonomic.cyr           — sympathetic/parasympathetic, HRV proxy
│   │
│   │  ── Brain regions ──
│   ├── regions.cyr             — PFC (executive/WM), amygdala (threat/fear),
│   │                             hippocampus (memory), basal ganglia (Go/NoGo/habits),
│   │                             cerebellum (motor/timing), VTA/NAc reward circuit,
│   │                             locus coeruleus (sleep-gated NE), raphe, ACC, insula
│   │
│   │  ── Advanced ──
│   ├── eeg.cyr                 — delta/theta/alpha/beta/gamma band powers
│   ├── circuit.cyr             — rate-model neural populations, synapses, Hebbian plasticity
│   ├── spike_heap.cyr          — std's BinaryHeap, transcribed, for the in-flight spikes
│   ├── spiking.cyr             — Izhikevich + LIF neurons, SpikingNetwork, STDP, BCM rule
│   │
│   │  ── Integration ──
│   ├── coupling.cyr            — cross-module coupling functions + parameter structs
│   ├── brain.cyr               — BrainState (sub-stepped tick), AgeProfile, InteroceptiveState,
│   │                             SexHormoneState, TdLearner, OpponentProcess
│   ├── bridge.cyr              — f64 outputs for bhava/kiran/joshua (the 28-field
│   │                             BrainMoodEffect composite)
│   └── biochemistry.cyr        — rasayan precursor kinetics ([lib.biochemistry] only)
│
├── tests/
│   ├── <module>.tcyr           — the 325 Rust tests ported (the 36 integration tests among the modules'
│   │                             suites), each naming its Rust test (`# rust <file>: <test>`)
│   ├── parity.tcyr, parity_biochemistry.tcyr — replay the golden corpus (tests/golden/, generated)
│   ├── mastishk.bcyr, biochemistry.bcyr — the 17 Rust benchmarks' twins, and more
│   └── mastishk.fcyr, biochemistry.fcyr — fuzz harnesses
├── scripts/
│   ├── oracle/                 — the Python reference: gen.py writes the golden corpus and the generated
│   │                             files from spec_values.py (1.3.0's values), on MPFR
│   ├── probes/                 — the M0 probes (sub-stepping, heap, solve, soak, JSON, rasayan, …)
│   ├── gates.sh, hygiene.sh    — every gate, on x86_64 ELF, PE and aarch64; fmt, lint, doc, the bundles
│   └── upstream_ledger.py, doc_examples.py — the stand-ins' ledger and the docs' code
├── docs/
│   ├── architecture/overview.md — this file
│   ├── guides/                 — getting started, usage, migration from 1.3.0
│   ├── examples/basic.cyr      — 1.3.0's examples/basic.rs, with its expected output
│   ├── adr/                    — the decisions (001–005)
│   └── development/            — the port plan, state, roadmap, parity record, test ledger
```

Nothing here reads Rust. 1.3.0's values are in `scripts/oracle/spec_values.py` (frozen at 2.0.1), and the reference
is accuracy: each function's value in binary64 with correctly rounded primitives.

## BrainState tick order

`msk_brain_state_tick(&brain, dt)` checks `dt` first: a NaN or ±∞ is refused, and so is a negative one. It then
splits `dt` into equal sub-steps of at most `coupling.max_step_seconds` (default 1 s). Each sub-step
(`_msk_brain_state_step` in `src/brain.cyr`) runs the steps below. They carry the source's own numbers, half steps
included, as the step's comments do:

```
 0.  Remove last step's modulations (brain-level, then drug effects)
 1.  Circadian tick (master clock)
 2.  Circadian → HPA (cortisol baseline from wake-anchored CAR)
 3.  Sleep → NT (stage-driven baselines: ACh, 5-HT, histamine, orexin)
 4.  Source nuclei: LC (resting tonic gated by sleep stage) sets NE baseline;
     raphe autoreceptor tracks 5-HT, scaled by 5-HT1A availability
 5.  Pharmacology (PK, net agonist/antagonist receptor adaptation, drug effects)
 6.  Brain-level modulation: one smoothed serotonin-synthesis multiplier
     (raphe × gut × photoperiod × IDO depletion × estradiol) scales synthesis
     rate and shifts the steady-state baseline (odds mapping); sickness → DA
 7.  NT tick (relaxation toward baselines); phasic DA delivered → TD RPE
 7.5 Testosterone → amygdala
 8.  NT → amygdala
 9.  NT → hippocampus
10.  NT → PFC (age scales the WM target)
11.  Amygdala → HPA
12.  DMN → HPA
12.5 Inflammation → HPA
13.  HPA tick
14.  Gut-brain → inflammation
15.  Inflammation tick, gut-brain tick
16.  NT → basal ganglia
17.  NT → cerebellum
18.  Region ticks (amygdala, hippocampus, PFC, BG, cerebellum, reward, DMN),
     TD learning, opponent process, ACC, insula
19.  Autonomic coupling
20.  Autonomic tick
21.  Interoceptive prediction error
22.  Arousal → circuit (NE×glutamate gain + GABA PAM)
23.  Sleep tick (Borbély adenosine + stage transitions, carrying over time)
24.  EEG target derivation + smooth transition
```

The tick is a transcription: the same operation order, sub-step count and clamps as 1.3.0's. Single-step rows and
trajectories in the golden corpus check it at the bit.

### Modulation without accumulation

Drug effects (`MskPharmacologyState`'s effect ledger) and brain-level modulations (`MskBrainState.modulation`, an
`MskAppliedModulation`) are recorded as they are applied, removed at the start of the next step, and recomputed from
the current state. So they don't compound per tick, and they vanish when their cause does. Values a consumer sets
directly, such as a character's dopamine baseline, persist underneath.

## How the port is checked

```
spec_values.py ──► scripts/oracle/gen.py ──► tests/golden/*.tsv (each function's accurate value, MPFR)
(1.3.0's values)          │                              │
                          └──► src/*_data.cyr, src/constants.cyr, docs/examples/basic.expected
                                                         ▼
     src/*.cyr (the port) ──► dist/mastishk.cyr ──► tests/parity.tcyr on ELF, PE, aarch64
```

- **The reference:** each golden value is the spec's formula, in the source's operation order, evaluated in binary64
  with correctly rounded primitives. No Rust runs anywhere (ADR 001).
- **Tolerance classes:** a row is compared within its class. A is exact, B arithmetic, C transcendental (0 ulp
  against MPFR) and T a trajectory. A class is never widened to make a row pass.
- **Bookkeeping:** surface parity maps every Rust public item to its Cyrius name, the test ledger maps all 325 Rust
  tests, and `scripts/doc_examples.py` builds and runs every code block in the README and the guides.

## Downstream consumers

```
mastishk (this) → src/bridge.cyr → f64 outputs
  ├─→ bhava     — emotion/personality (BrainMoodEffect → MoodVector/StressState)
  ├─→ bodh      — psychology (cognition, perception, learning)
  ├─→ kiran     — game engine (NPC neurochemistry, provides dt)
  ├─→ joshua    — agent characters (personality grounded in neuroscience)
  └─→ agnosai   — agent orchestration (cognitive state modeling)
```

bhava's Cyrius port consumes this one under its `neuroscience` feature: its bridge reads `MskBrainMoodEffect`'s 28
fields, and its tests, benches and examples call `msk_brain_state_default` and `msk_brain_mood_modifiers`. bhava 2.x
on crates.io stays on the Rust crate 1.x, and kiran takes that crate as an optional dependency. The other three consume
neither yet ([`state.md`](../development/state.md) keeps the current list).

## Design principles

- **No clock ownership**: mastishk accepts `dt` from the caller. The game engine or agent system owns the clock.
- **Biologically grounded**: parameters from the neuroscience literature, validated by external domain review.
- **Composable**: use `MskBrainState` for the full system, or the modules' own states with `src/coupling.cyr`'s
  functions.
- **Tickable**: every model advances with `msk_<type>_tick(&state, dt)`. A tick that checks its `dt` returns a
  `Result` whose `Err` is an `MSK_ERR_*` code, wherever 1.3.0's returned `Result<(), MastishkError>`.
- **Tick-rate independent**: results agree at 60 fps, 1 Hz and coarse ticks, through sub-stepping, exact
  exponential updates and f64 state (ADR 005).
- **Accurate**: correctly rounded transcendentals, the same bits on every target (ADR 003).
- **Serializable**: every serde type of 1.3.0 reads and writes serde_json's documents, and 1.x saves load (ADR 004).
- **Extensible**: enums are append-only integers whose values are never renumbered.
- **Observable**: `src/bridge.cyr` exposes the 28-field `MskBrainMoodEffect` for downstream consumers.
- **No aborts**: library code never exits the process. Errors are values, and a refused allocation is
  `Err(MSK_ERR_OUT_OF_MEMORY)` with the state unchanged.
- **Two timescales**: BrainState at seconds, SpikingNetwork at milliseconds (standalone).
- **Stdlib first**: the correctly rounded functions are ganita's, the f64 text is `lib/float_text.cyr`'s, and the exact
  remainder is `lib/math.cyr`'s. mastishk keeps its own spike heap, because std's layout is part of the JSON and the
  stdlib's heap costs more a pop.
- **Small static data**: every `var` in the bundle is static data in each consumer's program, whatever it calls (a
  default build keeps every global and warns past 131,072 B in a program; `CYRIUS_DCE=1` drops the ones no reachable
  code uses). A large constant table is therefore a `const` string literal, which counts as no static data: the Debug
  escape set. `scripts/static_data.sh` holds the rest to a budget (2.0.2).
