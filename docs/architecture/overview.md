# Architecture Overview

> **Mastishk** (Sanskrit: मस्तिष्क — brain) — computational neuroscience engine

## Module Map (20 modules)

```
mastishk/
├── src/
│   ├── lib.rs                — public API, module re-exports
│   ├── error.rs              — MastishkError enum
│   │
│   │  ── Core Neuroscience ──
│   ├── neurotransmitter.rs   — 12 transmitters: monoamines, GABA/glutamate, neuropeptides,
│   │                           ACh, histamine, endocannabinoid, orexin, BDNF. Tonic + phasic DA
│   ├── circuit.rs            — rate-model neural populations, synapses, Hebbian plasticity
│   ├── sleep.rs              — Borbely two-process model, NREM/REM ultradian cycles,
│   │                           adenosine, automated stage transitions
│   ├── hpa.rs                — CRH→ACTH→cortisol cascade, allostatic load, sensitization/kindling
│   ├── dmn.rs                — DMN/TPN anticorrelation, rumination, meditation
│   ├── chronobiology.rs      — SCN pacemaker, melatonin, asymmetric cortisol CAR,
│   │                           temperature, photoperiod/seasonal effects
│   │
│   │  ── Brain Regions ──
│   ├── regions.rs            — PFC (executive/WM), amygdala (threat/fear),
│   │                           hippocampus (memory), basal ganglia (Go/NoGo/habits),
│   │                           cerebellum (motor/timing), VTA/NAc reward circuit,
│   │                           locus coeruleus (sleep-gated NE), raphe, ACC, insula
│   │
│   │  ── Pharmacology ──
│   ├── receptor.rs           — 19 receptor subtypes; desensitization (agonist) and
│   │                           upregulation (antagonist) ODE, solved exactly per step
│   ├── pharmacology.rs       — drug profiles, PK lifecycle, Hill equation, transporters
│   │                           (SERT/DAT/NET), 6 preset drugs, removable effect ledger
│   │
│   │  ── Body Systems ──
│   ├── inflammation.rs       — microglia, cytokines, sickness behavior, IDO pathway
│   ├── gut_brain.rs          — enteric serotonin, vagal tone, microbiome
│   ├── autonomic.rs          — sympathetic/parasympathetic, HRV proxy
│   │
│   │  ── Advanced ──
│   ├── spiking.rs            — Izhikevich + LIF neurons, SpikingNetwork, STDP, BCM rule
│   ├── eeg.rs                — delta/theta/alpha/beta/gamma band powers
│   │
│   │  ── Integration ──
│   ├── coupling.rs           — cross-module coupling functions + parameter structs
│   ├── brain.rs              — BrainState (sub-stepped tick), AgeProfile, InteroceptiveState,
│   │                           SexHormoneState, TdLearner, OpponentProcess
│   ├── bridge.rs             — f64 output functions for bhava/kiran/joshua (28-field
│   │                           BrainMoodEffect composite)
│   ├── biochemistry.rs       — optional rasayan precursor kinetics (`biochemistry` feature)
│   └── logging.rs            — optional MASTISHK_LOG tracing init
│
├── benches/benchmarks.rs     — criterion benchmarks (17 benches)
├── tests/integration.rs      — cross-module integration tests (36 tests)
└── docs/
    ├── architecture/overview.md  — this file
    ├── development/roadmap.md    — completed + backlog
    └── guides/usage.md           — patterns, examples, philosophy
```

## BrainState Tick Order

`tick(dt)` validates `dt` (finite, non-negative), then splits it into equal
sub-steps of at most `coupling.max_step_seconds` (default 1 s). Each sub-step:

```
 0. Remove last step's modulations (brain-level, then drug effects)
 1. Circadian tick (master clock)
 2. Circadian → HPA (cortisol baseline from wake-anchored CAR)
 3. Sleep → NT (stage-driven baselines: ACh, 5-HT, histamine, orexin)
 4. Source nuclei: LC (resting tonic gated by sleep stage) sets NE baseline;
    raphe autoreceptor tracks 5-HT, scaled by 5-HT1A availability
 5. Pharmacology (PK, net agonist/antagonist receptor adaptation, drug effects)
 6. Brain-level modulation: one smoothed serotonin-synthesis multiplier
    (raphe × gut × photoperiod × IDO depletion × estradiol) scales synthesis
    rate and shifts the steady-state baseline (odds mapping); sickness → DA
 7. NT tick (relaxation toward baselines); phasic DA delivered → TD RPE
 8. Testosterone → amygdala
 9. NT → Amygdala, Hippocampus, PFC (age scales the WM target)
10. Amygdala → HPA, DMN → HPA, inflammation → HPA, HPA tick
11. Gut-brain → inflammation, inflammation tick, gut-brain tick
12. NT → Basal Ganglia, Cerebellum
13. Region ticks (amygdala, hippocampus, PFC, BG, cerebellum, reward, DMN)
14. TD learning, opponent process, ACC, insula
15. Autonomic coupling + tick, interoceptive prediction error
16. Arousal → circuit (NE×glutamate gain + GABA PAM)
17. Sleep tick (Borbély adenosine + stage transitions, carrying over time)
18. EEG target derivation + smooth transition
```

### Modulation without accumulation

Drug effects (`PharmacologyState`) and brain-level modulations
(`BrainState::modulation`) are recorded as they are applied and removed at the
start of the next step, then recomputed from current state. This keeps them
from compounding per tick and makes them vanish when their cause does, while
values a consumer sets directly (e.g. a character's dopamine baseline) persist
underneath.

## Downstream Consumers

```
mastishk (this) → bridge.rs → f64 outputs
  ├─→ bhava     — emotion/personality (BrainMoodEffect → MoodVector/StressState)
  ├─→ bodh      — psychology (cognition, perception, learning)
  ├─→ kiran     — game engine (NPC neurochemistry, provides dt)
  ├─→ joshua    — agent characters (personality grounded in neuroscience)
  └─→ agnosai   — agent orchestration (cognitive state modeling)
```

## Design Principles

- **No clock ownership**: mastishk accepts `dt` from the caller. The game engine or agent system owns the clock
- **Biologically grounded**: Parameters from neuroscience literature, validated by external domain review
- **Composable**: Use `BrainState` for the full system, or individual modules with `coupling.rs` functions
- **Tickable**: All models advance via `tick(dt)` → `Result<(), MastishkError>`
- **Tick-rate independent**: results agree at 60 fps, 1 Hz, and coarse ticks (sub-stepping + exact exponential updates)
- **Serializable**: All types implement `Serialize + Deserialize` with `#[serde(default)]` for backward compatibility
- **Extensible**: `#[non_exhaustive]` on all enums
- **Observable**: `bridge.rs` exposes 28-field `BrainMoodEffect` for downstream consumers
- **Two timescales**: BrainState at seconds, SpikingNetwork at milliseconds (standalone)
