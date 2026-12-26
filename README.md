# Mastishk

> **Mastishk** (Sanskrit: मस्तिष्क — brain) — computational neuroscience engine for AGNOS

> **Cyrius 2.1.0.** The Cyrius library in `src/` is the port of the Rust crate **1.3.0**, its functional spec. The
> port is done, and nothing in this repository reads Rust. The Rust crate stays on
> [crates.io](https://crates.io/crates/mastishk) as 1.x for Rust consumers. Every Rust module, test, benchmark and
> example has a Cyrius counterpart. The
> [migration guide](docs/guides/migration-2.0.md) maps the API, and the [state](docs/development/state.md) and
> [port plan](docs/development/mastishk-port-plan.md) record how the port was verified.

World-class behavioral-timescale brain simulation: 12 neurotransmitters, 19 receptor subtypes, 10 brain regions, pharmacology with 6 drug presets, spiking neural networks, and a tick-rate-independent integrated brain state tick. Parameters are drawn from the neuroscience literature (see the roadmap for known accuracy gaps).

Used by [bhava](https://github.com/MacCracken/bhava) (emotion/personality), [bodh](https://github.com/MacCracken/bodh) (psychology/cognition), [kiran](https://github.com/MacCracken/kiran) (game engine), [joshua](https://github.com/MacCracken/joshua) (agent characters), and [agnosai](https://github.com/MacCracken/agnosai) (agent orchestration). bhava's Cyrius port consumes this one through its `neuroscience` feature: it reads `MskBrainMoodEffect` and calls `msk_brain_state_default` and `msk_brain_mood_modifiers`. bhava 2.x on crates.io stays on the Rust crate 1.x, which stays installable there (a deprecation notice, never a yank). kiran takes the Rust crate 1.3 as an optional dependency, and the other three consume neither yet.

## Modules

| Module | Description |
|--------|-------------|
| `neurotransmitter` | 12 transmitters: serotonin, dopamine (tonic+phasic), norepinephrine, GABA, glutamate, oxytocin, endorphins, acetylcholine, BDNF, histamine, endocannabinoid, orexin |
| `receptor` | 19 receptor subtypes + 3 transporters: 5-HT1A/2A/2C, D1/D2, Alpha1/Alpha2/Beta, GABA-A/B, CB1, mu-opioid, NMDA, AMPA, OX1/OX2, nicotinic ACh alpha4beta2/alpha7, H1. Desensitization/upregulation ODE |
| `pharmacology` | Drug profiles with Hill equation, transporters (SERT/DAT/NET), receptor bindings, Bateman PK, partial agonism, releasers, indirect agonism (SSRI 5-HT1A lag), withdrawal/rebound. Presets: fluoxetine, sertraline, diazepam, alprazolam, amphetamine, methylphenidate |
| `regions` | 10 brain regions: PFC (executive/WM), amygdala (threat/fear), hippocampus (memory), basal ganglia (Go/NoGo/habits), cerebellum (motor/timing), VTA/NAc (wanting/craving), locus coeruleus (NE tonic/phasic), raphe (5-HT source), ACC (conflict monitoring), insula (interoception) |
| `circuit` | Rate-model neural populations, synaptic propagation, neuromodulatory gain, Hebbian plasticity |
| `spiking` | Full-fidelity Izhikevich (4 presets) + LIF neurons (refractory), SpikingNetwork with per-synapse spike queues, external input currents, STDP, BCM rule. Standalone ms-timescale |
| `sleep` | Borbely two-process model, automated ultradian cycle (NREM1-3/REM), stage transitions |
| `hpa` | CRH->ACTH->cortisol cascade (realistic 5-15min timing), allostatic load, stress sensitization/kindling |
| `dmn` | DMN/TPN anticorrelation, rumination, meditation suppression |
| `chronobiology` | SCN pacemaker, melatonin, asymmetric cortisol CAR (wake-coupled), temperature, photoperiod/seasonal effects |
| `inflammation` | Microglia, cytokines, sickness behavior, IDO tryptophan depletion pathway |
| `gut_brain` | Enteric serotonin (95% of body 5-HT), vagal tone, microbiome diversity |
| `autonomic` | Sympathetic/parasympathetic reciprocal inhibition, HRV proxy |
| `eeg` | Delta/theta/alpha/beta/gamma band powers derived from brain state |
| `coupling` | 15+ cross-module coupling functions with tunable parameters |
| `brain` | Unified `MskBrainState` with a 30+ step tick, `MskAgeProfile`, `MskInteroceptiveState`, `MskSexHormoneState`, `MskTdLearner`, `MskOpponentProcess` |
| `bridge` | 28-field `MskBrainMoodEffect` composite for downstream consumers (bhava/kiran/joshua) |
| `biochemistry` | Precursor-driven synthesis kinetics on [rasayan](https://github.com/MacCracken/rasayan) (`[lib.biochemistry]` only) |

Each module is `src/<module>.cyr`. Names carry the `msk_` prefix: `BrainState` → `MskBrainState`, `brain.tick(dt)` →
`msk_brain_state_tick(&brain, dt)`, `SleepStage::Rem` → `MSK_SLEEP_STAGE_REM` (D4).
[ADR 002](docs/adr/002-port-api-divergences.md) lists every deliberate difference from the Rust API.
- **f64 throughout**, where 1.3.0 kept f32 state, which stalled the slow processes at frame rates (ADR 005).
- **Correctly rounded transcendentals**, with the same bits on every target (ADR 003).
- **No aborts:** every fallible call returns a `Result` with an `MSK_ERR_*` code, and the library never exits the
  process.

## Profiles

| Profile | Bundle | Holds | Rust 1.3.0 feature |
|---------|--------|-------|--------------------|
| `[lib]` | `dist/mastishk.cyr` | every module above but `biochemistry`, and structured logging through `MASTISHK_LOG` (sakshi) | `std` (default), `logging` |
| `[lib.biochemistry]` | `dist/mastishk-biochemistry.cyr` | `[lib]` and `biochemistry`, on rasayan 2.1.0 (declare it too) | `biochemistry`, `full` |

## Quick start

Declare mastishk in your `cyrius.cyml`. It needs cyrius 6.7.23 or later. `cyrius deps` vendors the bundle into `lib/`,
with the stdlib modules it needs:

```toml
[deps.mastishk]
git = "https://github.com/MacCracken/mastishk.git"
tag = "2.1.0"
modules = ["dist/mastishk.cyr"]
```

```cyrius
include "lib/mastishk.cyr"

# A default brain, one second of simulation, and its outputs.
fn main(): i64 {
    alloc_init();

    # Create a default brain (all subsystems at resting state)
    var brain: MskBrainState;
    if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

    # Advance 1 second: every step of the tick executes in causal order
    if (is_ok(msk_brain_state_tick(&brain, 1.0)) == 0) { return 1; }

    # Query composite outputs
    var arousal: f64 = msk_brain_state_arousal(&brain);
    var stress: f64 = msk_brain_state_stress(&brain);

    # Get all outputs for downstream consumers
    var effect: MskBrainMoodEffect;
    msk_brain_mood_modifiers(&brain, &effect);
    var mood: f64 = effect.mood_offset;
    var anxiety: f64 = effect.anxiety;

    msk_brain_state_drop(&brain);
    return 0;
}

var r = main();
sys_exit_group(r);
```

[`docs/examples/basic.cyr`](docs/examples/basic.cyr) is 1.3.0's `examples/basic.rs`, with its output in
`basic.expected`. Rust 1.3.0: `mastishk = "1"` in `Cargo.toml` (its README is at the tag
[`1.3.0`](https://github.com/MacCracken/mastishk/tree/1.3.0)).

## Key design principles

- **No clock ownership** — accepts `dt` from the caller (kiran game engine, joshua agents). Caller controls simulation speed, pause, time-skip
- **Tick-rate independent** — the same simulated time gives the same result at 60 fps or one tick per minute; long `dt`s are sub-stepped (`coupling.max_step_seconds`), and f64 state keeps the slow processes moving at every rate
- **Biologically grounded** — parameters from neuroscience literature, validated by two external domain audits
- **Composable** — use `MskBrainState` for the full system, or individual modules with `src/coupling.cyr`'s functions
- **Two timescales** — `MskBrainState` at seconds (behavioral), `MskSpikingNetwork` at milliseconds (neural)
- **Serializable** — every serde type reads and writes serde_json's documents byte for byte, and 1.x saves load
- **Yours to own** — states are structs you declare; the seven that hold buffers are cloned with `_clone` and released with `_drop`, and a steady-state tick allocates nothing

## Verification

The port is checked against accuracy, not against Rust's output: no Rust runs anywhere (ADR 001).
- **The golden corpus** holds 112,848 rows. Each is the spec's formula evaluated in binary64 with correctly rounded
  primitives (MPFR) by the Python models in `scripts/oracle/`. On x86_64 ELF, Windows PE and aarch64, all but 2
  match within their tolerance class. The 2 are JSON reader rows that differ on purpose: text that serde_json skips
  and bayan, the JSON reader underneath, refuses (ADR 004). serde_json never writes either.
- **The Rust tests:** all 325 are ported ([the ledger](docs/development/rust-test-ledger.md)).
- **The public surface:** all 593 of 1.3.0's public items have their Cyrius names, checked through 2.0.0
  ([ADR 002](docs/adr/002-port-api-divergences.md) records every difference).
- **The docs:** the example prints its generated expected output on all three targets, and every code block in this
  README and the guides builds and runs (`scripts/doc_examples.py`).

[`state.md`](docs/development/state.md) keeps the current counts.

## Architecture

```text
mastishk (this) -> src/bridge.cyr -> f64 outputs
  |-> bhava     — emotion/personality (BrainMoodEffect -> MoodVector/StressState)
  |-> bodh      — psychology (cognition, perception, learning)
  |-> kiran     — game engine (NPC neurochemistry, provides dt)
  |-> joshua    — agent characters (personality grounded in neuroscience)
  |-> agnosai   — agent orchestration (cognitive state modeling)
```

## Development

```bash
cyrius deps --features biochemistry           # resolve dependencies (vendors lib/; biochemistry: the optional rasayan)
cyrius build src/main.cyr build/mastishk      # the scaffold binary; the library is the bundles in dist/
python3 -I -B scripts/oracle/gen.py --write . # write the golden corpus (never committed) before cyrius test
cyrius test                                   # tests/*.tcyr, the golden parity corpus among them
cyrius bench                                  # benchmarks (docs/benchmarks-rust-v-cyrius.md)
cyrius distlib --all                          # the two bundles in dist/
bash scripts/gates.sh                         # every gate, on x86_64 ELF, PE and aarch64
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the cleanliness check, and [CLAUDE.md](CLAUDE.md) for the process.

## Documentation

- [Getting Started](docs/guides/getting-started.md)
- [Usage Guide](docs/guides/usage.md)
- [Migrating from 1.3.0](docs/guides/migration-2.0.md)
- [Architecture Overview](docs/architecture/overview.md)
- [Decisions (ADRs)](docs/adr/)
- [Development Roadmap](docs/development/roadmap.md)
- [Benchmarks: Rust vs Cyrius](docs/benchmarks-rust-v-cyrius.md)

## License

GPL-3.0-only. See [LICENSE](LICENSE).
