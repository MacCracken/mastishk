# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.0] - 2026-11-20

Toolchain and dependency refresh plus a P(-1) audit. Most changes fix wrong
results: drug effects ratcheted transmitter baselines, several couplings
depended on tick rate, and some state collapsed to clamp bounds. Expect
different numbers from 1.1.0 for the same inputs; see **Fixed**.

### Breaking

- **MSRV raised to Rust 1.100** (from 1.89); edition 2024. Required by
  `rasayan` 1.2.
- New public fields `BrainState::modulation` and
  `CouplingParams::max_step_seconds` (both `#[serde(default)]`). Code that
  builds these structs with exhaustive struct literals must add them or use
  `..Default::default()`. Saved states load unchanged.
- `BrainState::tick` sub-steps any `dt` above `coupling.max_step_seconds`
  (default 1 s), so a 60 s tick now costs about 60 fine ticks. Set
  `max_step_seconds = 0.0` to restore single-step behavior.
- Non-finite `dt` (NaN, ±∞) now returns the new
  `MastishkError::NonFiniteTimeDelta` from every `tick` instead of being
  accepted. Negative `dt` still returns `NegativeTimeDelta`.

**Migration:** states saved by 1.1 may carry a serotonin `synthesis_rate`
already collapsed to 0.005 and dopamine/GABA baselines ratcheted by past
drugs. Reset `neurotransmitter.serotonin.synthesis_rate` (default 0.02) and
any affected `baseline` after loading. A 1.1 save taken while a drug was
active has its drug-free clearance rates restored on the first tick.

### Changed

- **Dependencies** — `rasayan` 1.2, `serde` 1.0.229, `thiserror` 2.0.21,
  `tracing` 0.1.44, `tracing-subscriber` 0.3.23; dev: `criterion` 0.8.2,
  `serde_json` 1.0.154. Benches use `std::hint::black_box`.
- Removed `rust-toolchain.toml`: its `channel = "stable"` overrode the
  toolchain pinned by the CI MSRV job. CI actions updated (checkout v7,
  codecov v7, action-gh-release v3); MSRV job pins 1.100.
- `scripts/bench-history.sh` honors `BENCH_SAMPLES` (used by the release job).
- **pharmacology** — drug effects are recorded in a ledger, removed at the
  start of each tick, and recomputed from current occupancy. Effects no
  longer accumulate per tick, no longer depend on tick rate, and vanish on
  elimination. Consumer-set baselines and clearance rates are preserved
  (previously clearance was restored to library defaults).
- **pharmacology** — reuptake blockade raises the steady-state transmitter
  level (`L → L / (L + m·(1 − L))` for clearance multiplier `m`), not just the
  decay time. Previously SSRIs and methylphenidate left steady-state levels
  unchanged.
- **pharmacology** — repeat doses of the same drug sum plasma concentrations
  before the Hill curve, rather than summing effects. Transporter occupancy is
  aggregated per transmitter, so the 30% clearance floor holds across drugs.
- **pharmacology** — withdrawal/rebound shifts track receptor deviation
  (`0.5 × deviation`; dopamine uses the D1/D2 mean) and fade as receptors
  recover. Previously they integrated without bound and never reversed.
- **receptor** — occupancy is net agonism in `-1..=1`: agonists, partial
  agonists, and PAMs desensitize; antagonists now upregulate, possibly above
  baseline (Silvestri 2000). Previously antagonists desensitized receptors
  and availability could never exceed baseline. The ODE is solved exactly per
  regime, so multi-day steps are stable.
- **brain** — the locus coeruleus resting tonic rate follows sleep stage
  (wake 0.3, NREM1/2 0.15, NREM3 0.1, REM 0.02), and it runs before
  pharmacology. NE now drops in sleep and is nearly silent in REM
  (Aston-Jones & Bloom 1981); previously the LC overwrote sleep-stage NE
  control every tick.
- **brain** — the five serotonin-synthesis modifiers (raphe, gut,
  photoperiod, IDO depletion, estradiol) form one smoothed multiplier on the
  underlying rate. Sickness behavior lowers the dopamine baseline
  proportionally (up to 30%), reversibly.
- **chronobiology** — cortisol curve rebuilt around wake time: nadir
  overnight, a rise over the 3 h before waking, a CAR peaking ~36 min after
  waking at +60% (Clow 2004; Stalder 2016), and a decline to the nadir
  ~17 h after waking. Previously the CAR was a +5% plateau with a step at
  16 h.
- **chronobiology** — core body temperature nadir at 04:30, peak at 18:00
  (Baehr 2000), as documented; the old cosine had its minimum at 07:00.
- **chronobiology** — melatonin is near zero by day, with onset ~21:00, a
  peak at 03:00 and offset ~07:30. Light suppression is now a smooth curve
  with half-maximum near 100 lux (Zeitzer 2000), replacing a step at 100 lux.
- **spiking** — `LifNeuron::tick` integrates the membrane equation exactly
  (stable for any `dt_ms`).
- **circuit** — `apply_hebbian` preserves weight sign (Dale's principle):
  inhibitory synapses strengthen toward −1 instead of drifting excitatory.

### Added

- `BrainState::wake_up` (also anchors the CAR via `circadian.signal_wake()`)
  and `BrainState::fall_asleep`.
- `PharmacologyState::remove_effects` for standalone loops that adjust
  baselines before pharmacology.
- `coupling::apply_nt_pfc_coupling_with_maturation` and
  `LocusCoeruleusState::tick_toward`.
- `DmnState::tick`: meditation depth fades (τ = 5 min) once meditation stops.
  Previously it never decreased.
- `BcmRule::update_threshold` and `BcmRule::weight_change` (the struct had no
  behavior).
- `StdpRule` and `BcmRule` derive `Copy`. `brain::MAX_SUBSTEPS`.
- 53 regression tests (tick-rate independence, washout restoration, rebound,
  legacy-save migration, waveform continuity, spiking robustness): 245 unit +
  36 integration with default features. 9 new in-place benchmarks (16 total).

### Fixed

- **brain** — PFC working memory was multiplied by the age factor every tick:
  0.29 at 60 fps, 0.52 at 1 Hz, 0.65 at 1/min. Age now scales the coupling
  target (0.654 at every rate).
- **brain** — TD learning added `α × phasic` every tick, so one burst
  saturated the value at 60 fps and moved it ~0.01 at 1 Hz. It now consumes
  the RPE delivered per step; a burst `m` moves the value by `α·m` at any
  rate.
- **brain** — serotonin synthesis compounded `rate *= modifier` each tick and
  collapsed to its 0.005 floor in a default brain within an hour.
- **brain** — one amphetamine dose drove the dopamine baseline to 1.0 and,
  after washout, permanently to the 0.1 floor. Inflammation likewise
  ratcheted dopamine down without recovery.
- **brain** — coarse ticks distorted drive/relaxation couplings (sympathetic
  tone 0.20 vs 0.55 at dt = 60 s); fixed by sub-stepping.
- **error** — NaN `dt` was accepted and turned the whole state NaN; `+∞`
  saturated every smoother in one step.
- **spiking** — `IzhikevichNeuron::tick` looped forever for `dt_ms ≳ 8.4e6`
  (float remainder stalled) or `∞`.
- **spiking** — STDP re-applied the same spike pair every time any neuron in
  the network spiked; each pair now counts once, and weights never change
  sign.
- **spiking** — zero-delay synapses never delivered spikes.
- **spiking** — `SpikingNetwork::tick` panicked if `neurons` was extended
  directly or a synapse index was out of range in STDP.
- **sleep** — a long step made at most one stage transition and dropped the
  excess time; transitions now carry time over (8 h in one tick ≈ 8 h in
  1-minute ticks).
- **circadian** — a negative `phase_hours` stayed negative (`%` → `rem_euclid`).
- **receptor** — `ReceptorOccupancies::add` did not floor at 0 as documented.
- **pharmacology** — `half_life ≤ 0` produced NaN concentration; NaN doses
  poisoned occupancy.
- **circuit** — `tau ≤ 0` with `dt = 0` produced NaN rates.
- **pharmacology** — `hill_equation` returned NaN when `cⁿ` overflowed
  (`inf/inf`); it now evaluates `emax / (1 + (ec50/c)ⁿ)`.
- Docs: receptor count (19, not 20); stale half-life comments (τ vs t½);
  Process S cycle values; HPA sensitization τ (~2.8 h, not days); usage guide
  no longer claims an SSRI 5-HT1A lag that is not modeled.

### Performance

Criterion medians: 1.1.0 code vs 1.2.0 code, identical bench definitions, run
back-to-back on the same machine (run-to-run noise here is about ±5%).
History in `bench-history.csv` / `benchmarks.md`.

| Benchmark | 1.1.0 | 1.2.0 | Δ |
|---|---|---|---|
| `pharmacology_tick_idle` | 49.8 ns | 20.9 ns | **−58%** |
| `brain_state_tick` | 535.3 ns | 542.1 ns | +1% |
| `brain_state_tick_inplace` | 480.7 ns | 501.5 ns | +4% |
| `brain_state_tick_with_drugs_inplace` | 584.5 ns | 652.5 ns | +12% |
| `pharmacology_tick_3drugs` | 116.6 ns | 164.9 ns | +41% |
| `receptor_map_tick_occupied` | 41.3 ns | 69.5 ns | +68% |
| `spiking_network_100n_300syn_tick_0_5ms` | 483.9 ns | 559.9 ns | +16% |
| `circuit_tick_32pop_64syn_inplace` | 162.1 ns | 164.4 ns | +1% |
| `brain_state_tick_60s_substepped` | 526.2 ns | 31.1 µs | by design |

- **Faster**: receptors at rest are skipped (previously 19 `exp`s per tick
  with no drugs). The EMA factor is computed once per map, not per receptor.
  Circuits of ≤ 32 populations tick from a stack buffer (no heap allocation).
- **Idle brain tick at parity**: the new circadian waveforms cost ~6 ns more,
  offset by the pharmacology fast path. Branch-based 24 h wrapping replaced
  `rem_euclid` (fmod), and flat waveform segments skip `cos`/`exp`.
- **Slower with drugs active (+12% brain tick)**: the exact per-regime
  receptor solve (two divisions + `exp` per occupied receptor, vs Euler),
  net agonist/antagonist occupancy, and the steady-state reuptake mapping.
  This buys stability for multi-day steps and correct antagonist and
  reuptake behavior.
- **Spiking (+16%)**: per-pair STDP bookkeeping and buffer resync, the cost of
  the panic and double-counting fixes. A single-step fast path keeps
  `IzhikevichNeuron::tick` at `dt ≤ 0.5 ms` free of step-count arithmetic.
- **Coarse ticks**: `tick(60.0)` now runs 60 one-second sub-steps (~31 µs).
  Set `coupling.max_step_seconds = 0.0` to get the old single-step cost and
  the old coarse-tick inaccuracy.

## [1.1.0] - 2026-04-01

### Added
- **biochemistry** — optional `biochemistry` feature bridging
  [rasayan](https://crates.io/crates/rasayan) enzyme kinetics: precursor
  availability (tryptophan, tyrosine, choline, acetyl-CoA, glutamine, POMC)
  drives neurotransmitter synthesis fluxes; cortisol-from-HPA and
  melatonin-from-serotonin wrappers.

## [1.0.0] - 2026-03-31

### Core Neuroscience
- **neurotransmitter** — 12 transmitters: serotonin, dopamine (tonic + phasic RPE), norepinephrine, GABA, glutamate, oxytocin, endorphins, acetylcholine, BDNF, histamine, endocannabinoid, orexin. TransmitterState with exponential decay, synthesis/clearance kinetics
- **receptor** — 20 receptor subtypes: 5-HT1A/2A/2C, D1/D2, Alpha1/Alpha2/Beta-adrenergic, GABA-A/B, CB1, mu-opioid, NMDA, AMPA, OX1/OX2, nicotinic ACh alpha4beta2/alpha7, H1. Desensitization/upregulation ODE with occupancy EMA
- **circuit** — Rate-model neural populations, synaptic propagation, neuromodulatory gain (GANE model), tick_with_gain, Hebbian plasticity
- **spiking** — Full-fidelity Izhikevich (2003) with 4 presets (RS, FS, CH, IB) + LIF neurons, SpikingNetwork with synaptic delay, STDP learning rule, BCM sliding threshold. Standalone ms-timescale
- **sleep** — Borbely two-process model (exponential adenosine: tau_w=18.2h, tau_s=4.2h), automated 90-min ultradian cycle with stage transitions (NREM1→NREM2→NREM3→NREM2→REM), fall_asleep/wake_up
- **hpa** — CRH→ACTH→cortisol cascade with biologically realistic timing (tau 300/600/900s), negative feedback, allostatic load, stress sensitization/kindling (Post 1992)
- **dmn** — DMN/TPN anticorrelation, rumination (negative valence + high DMN), meditation suppression
- **chronobiology** — SCN pacemaker, melatonin (peak 3AM, light suppression), asymmetric cortisol CAR coupled to wake event (not fixed clock), core body temperature, photoperiod/seasonal serotonin effects (Lambert 2002)

### Brain Regions (10)
- **regions** — PFC (executive control, working memory with dopamine inverted-U, fatigue/ego depletion), amygdala (threat detection, fear conditioning/extinction, habituation, bidirectional PFC coupling), hippocampus (encoding, consolidation, context, BDNF-driven neurogenesis), basal ganglia (Go/NoGo with tonic DA, RPE with phasic DA, habit formation), cerebellum (motor precision, timing, error correction), VTA/NAc reward circuit (incentive salience/wanting, craving, sensitization), locus coeruleus (tonic/phasic NE modes — Aston-Jones 2005), raphe nuclei (5-HT source with autoreceptor feedback), anterior cingulate cortex (conflict monitoring, error detection, effort allocation), insula (interoceptive cortex: body awareness, disgust, empathy, pain)

### Pharmacology
- **pharmacology** — Drug profiles with Hill equation dose-response, transporter targets (SERT/DAT/NET), receptor bindings, two-phase PK lifecycle (absorption + elimination), ClearanceRateSnapshot for drift-free rate restoration. Mechanisms: Agonist, PartialAgonist, Antagonist, PositiveAllostericModulator, ReuptakeInhibitor. Withdrawal/rebound dynamics (receptor deviation feeds back into NT baselines post-drug)
- **pharmacology** — 6 preset drugs: fluoxetine (SSRI, 5-day effective half-life), sertraline (SSRI), diazepam (BZD PAM), alprazolam (BZD PAM), amphetamine (DA/NE releaser + DAT/NET blocker), methylphenidate (DAT/NET blocker)

### Body Systems
- **inflammation** — Microglial activation, pro-inflammatory cytokines, neuroinflammation, sickness behavior, IDO tryptophan depletion → reduced serotonin synthesis
- **gut_brain** — Enteric serotonin (95% of body 5-HT), vagal tone, microbiome diversity, central serotonin modifier
- **autonomic** — Sympathetic/parasympathetic reciprocal inhibition, HRV proxy
- **eeg** — Delta/theta/alpha/beta/gamma band powers derived from brain state (sleep stage, PFC focus, meditation, amygdala activation)

### Integration
- **brain** — Unified `BrainState` with 30+ step causal tick ordering all subsystems. `AgeProfile` (PFC maturation, DA decline, sleep depth), `InteroceptiveState` (Seth 2013 predictive processing), `SexHormoneState` (estradiol→5-HT, testosterone→amygdala), `TdLearner` (Schultz 1997 TD learning), `OpponentProcess` (Solomon & Corbit 1974 hedonic adaptation)
- **coupling** — 15+ cross-module coupling functions with tunable `CouplingParams`, `RegionCouplingParams`, `CircuitGainParams`. Sleep→NT, circadian→HPA, DMN→HPA, arousal→circuit, NT→all regions, amygdala↔PFC (bidirectional), amygdala→HPA, inflammation→HPA/NT, gut-brain→inflammation/NT, autonomic coupling, interoceptive coupling
- **bridge** — 28-field `BrainMoodEffect` composite struct: mood offset, reward sensitivity, arousal, anxiety, focus, pain dampening, stress multiplier, burnout, energy penalty, recovery rate, drowsiness, rumination stress, regulation boost, growth plasticity, executive control, working memory, fear level, emotional salience, learning rate, action drive, habit level, motor quality, sickness behavior, sympathetic, parasympathetic, HRV, interoceptive anxiety, seasonal modifier

### Infrastructure
- **error** — `MastishkError` with variants: LevelOutOfRange, InvalidCircuit, InvalidSleepTransition, NegativeTimeDelta, InvalidDrugParameter
- **logging** — Optional structured logging via `MASTISHK_LOG` env var (feature-gated)
- 228 tests (192 unit + 36 integration), 7 criterion benchmarks
- All types `Serialize + Deserialize + Clone + Debug` with `#[serde(default)]` backward compatibility
- All public enums `#[non_exhaustive]`, all pure functions `#[must_use]`, all hot paths `#[inline]`
- `tracing` instrumentation on all state-mutating operations
- Two external domain audits with 13+ accuracy improvements implemented
