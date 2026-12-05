# Usage guide

> Patterns, philosophy and code examples for mastishk 2.0 (Cyrius)

This is 1.3.0's guide (`rust-old/docs/guides/usage.md`) with the Rust replaced by Cyrius. Coming from the Rust crate,
[the migration guide](migration-2.0.md) maps each kind of call.

`scripts/doc_examples.py` builds and runs every code block on this page.
- **Whole programs:** a block that defines `fn main` is a whole program.
- **Fragments:** any other block is the body of a program, after `include "lib/mastishk.cyr"` and `alloc_init()`,
  so it can `return 1` on an error.

## Quick start

```cyrius
include "lib/fmt.cyr"
include "lib/mastishk.cyr"

# Writes `label`, then x to two decimals (Rust's `{:.2}`), then a newline.
fn show(label, x: f64) {
    var buf[64];
    print(label, strlen(label));
    var n = fmt_float_buf(x, &buf, 2);
    print(&buf, n);
    print("\n", 1);
    return 0;
}

# A default brain, one second of simulation, and its composite outputs.
fn main(): i64 {
    alloc_init();

    # Create a default brain (all subsystems at resting state)
    var brain: MskBrainState;
    if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

    # Advance 1 second: every step of the tick executes in causal order
    if (is_ok(msk_brain_state_tick(&brain, 1.0)) == 0) { return 1; }

    # Query composite outputs
    var arousal: f64 = msk_brain_state_arousal(&brain);
    show("Arousal: ", arousal);
    var stress: f64 = msk_brain_state_stress(&brain);
    show("Stress: ", stress);

    msk_brain_state_drop(&brain);
    return 0;
}

var r = main();
sys_exit_group(r);
```

The stdlib's `fmt_float_buf` can print the other digit for a value within an ulp of a rounding midpoint, where Rust's
`{:.2}` is exact ([the examples' note](../examples/README.md#how-they-are-checked)).

## Philosophy

**mastishk owns no clock.** Every tick function takes `dt` (seconds) from the caller. The simulation's consumer
(kiran's game engine, joshua's agent system, bhava outside games) controls simulation speed, pause, time-skip and
slow motion. mastishk is a pure physics engine: it computes the next state from a time delta.

**Behavioral timescale.** Every model works at a resolution of seconds to days, suited to personality and emotion
simulation rather than cellular detail. The one exception is the spiking module, which runs on its own at a
millisecond timescale.

**Composable.** Use `MskBrainState` for the full integrated system, or the modules' own states (transmitters, sleep,
HPA axis, …) directly, with the coupling functions of `src/coupling.cyr`.

**You own the memory.** A state is a struct you declare. Seven types hold buffers: `MskBrainState`, `MskCircuit`
and its `MskNeuralPopulation`, `MskSpikingNetwork`, `MskPharmacologyState`, `MskDrugProfile` and `MskActiveDrug`.
- **Create** one with its `_default` or `_new`.
- **Copy** it with `msk_<type>_clone`, never by struct assignment.
- **Release** it with `msk_<type>_drop`.

A steady-state tick allocates nothing.

## BrainState: the full system

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

# Optional: add neural circuit populations. A name is bytes and a length, and the circuit takes the population over.
var pop: MskNeuralPopulation;
if (is_ok(msk_neural_population_new(&pop, "excitatory", 10, 0.5, 0.1, 1)) == 0) { return 1; }
var t1, exc = msk_circuit_add_population(msk_brain_state_circuit(&brain), &pop);
if (is_err_result(t1) == 1) { return 1; }
if (is_ok(msk_neural_population_new(&pop, "inhibitory", 10, 0.2, 0.2, 0)) == 0) { return 1; }
var t2, inh = msk_circuit_add_population(msk_brain_state_circuit(&brain), &pop);
if (is_err_result(t2) == 1) { return 1; }
if (is_ok(msk_circuit_add_synapse(msk_brain_state_circuit(&brain), exc, inh, 0.5)) == 0) { return 1; }

# Configure the character's profile
brain.age.age_years = 25.0;                                      # young adult
brain.hormones.estradiol = 0.7;                                  # higher estradiol
brain.hormones.testosterone = 0.3;
msk_circadian_state_set_photoperiod(msk_brain_state_circadian(&brain), 10.0);   # late autumn
brain.circadian.phase_hours = 8.0;                               # morning

# Simulate a game frame (60 fps = 16 ms)
if (is_ok(msk_brain_state_tick(&brain, 0.016)) == 0) { return 1; }

# Simulate 1 hour in 1-second steps
var i = 0;
while (i < 3600) {
    if (is_ok(msk_brain_state_tick(&brain, 1.0)) == 0) { return 1; }
    i = i + 1;
}
msk_brain_state_drop(&brain);
```

A field of a nested state is read and written in place (`brain.circadian.phase_hours`). To call a module's function
on a nested state, pass its address: `msk_brain_state_<field>(&brain)` returns a typed pointer into the brain, for
each of its 28 fields.

## Applying stimuli

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

# Stress event
msk_hpa_state_stress(msk_brain_state_hpa(&brain), 0.7);

# Threat perception
msk_amygdala_state_perceive_threat(msk_brain_state_amygdala(&brain), 0.8);

# Reward
msk_basal_ganglia_state_receive_reward(msk_brain_state_basal_ganglia(&brain), 0.9);
msk_reward_circuit_state_reward_cue(msk_brain_state_reward_circuit(&brain), 0.6);
msk_reward_circuit_state_receive_reward(msk_brain_state_reward_circuit(&brain), 0.8);

# Dopamine burst (phasic RPE)
msk_neurotransmitter_profile_fire_dopamine_burst(msk_brain_state_neurotransmitter(&brain), 0.5);

# Meditation
if (is_ok(msk_dmn_state_meditate(msk_brain_state_dmn(&brain), 1.0)) == 0) { return 1; }

# Task engagement
msk_dmn_state_engage_task(msk_brain_state_dmn(&brain), 0.8);

# Memory encoding
msk_hippocampus_state_encode(msk_brain_state_hippocampus(&brain), 0.7);

# Motor error
msk_cerebellum_state_signal_error(msk_brain_state_cerebellum(&brain), 0.5);

# Infection or illness
msk_inflammation_state_infect(msk_brain_state_inflammation(&brain), 0.6);

# Sleep
msk_brain_state_fall_asleep(&brain);
if (is_ok(msk_brain_state_tick(&brain, 8.0 * 3600.0)) == 0) { return 1; }   # 8 hours
msk_brain_state_wake_up(&brain);   # also anchors the cortisol awakening response to "now"

msk_brain_state_drop(&brain);
```

## Drug administration

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

# Preset drugs. A preset fills a profile, and administering takes the profile over (it is left empty).
var drug: MskDrugProfile;
if (is_ok(msk_drug_profile_ssri_fluoxetine(&drug)) == 0) { return 1; }
if (is_ok(msk_brain_state_administer_drug(&brain, &drug, 0.5)) == 0) { return 1; }
if (is_ok(msk_drug_profile_benzodiazepine_diazepam(&drug)) == 0) { return 1; }
if (is_ok(msk_brain_state_administer_drug(&brain, &drug, 0.3)) == 0) { return 1; }
if (is_ok(msk_drug_profile_stimulant_amphetamine(&drug)) == 0) { return 1; }
if (is_ok(msk_brain_state_administer_drug(&brain, &drug, 0.7)) == 0) { return 1; }
if (is_ok(msk_drug_profile_stimulant_methylphenidate(&drug)) == 0) { return 1; }
if (is_ok(msk_brain_state_administer_drug(&brain, &drug, 0.4)) == 0) { return 1; }

# The brain's pharmacology owns the four drugs now; its drop frees them.
msk_brain_state_drop(&brain);
```

The six presets are `msk_drug_profile_ssri_fluoxetine`, `_ssri_sertraline`, `_benzodiazepine_diazepam`,
`_benzodiazepine_alprazolam`, `_stimulant_amphetamine` and `_stimulant_methylphenidate`.
- **Pharmacokinetics:** absorption and elimination are first-order (a Bateman curve), peaking at `onset_delay` (Tmax:
  sertraline about 6 h, alprazolam about 1.5 h).
- **Transmitters:** reuptake inhibitors raise the steady-state transmitter level and slow its clearance, and releasers
  (amphetamine) drive transmitter efflux. The effects are recomputed every tick, so they don't depend on the tick rate
  and they vanish on elimination.
- **Receptors:** agonists and positive allosteric modulators desensitize their receptors over days (tolerance), and
  antagonists upregulate them. A transmitter raised by reuptake blockade or release adapts its own receptors too.
  Chronic SSRIs desensitize the 5-HT1A autoreceptors over about two weeks, and serotonin keeps rising (the
  therapeutic lag).
- **After washout:** the receptors' deviation shows up as withdrawal or rebound, which fades as they recover.

## Bridge: consuming in bhava, kiran and joshua

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
var effect: MskBrainMoodEffect;
msk_brain_mood_modifiers(&brain, &effect);   # fills all 28 fields

# Neurotransmitter → emotion
var mood: f64 = effect.mood_offset;                     # -1.0 to +1.0 (serotonin-driven)
var reward: f64 = effect.reward_sensitivity;            # 0.0-1.0 (dopamine)
var arousal: f64 = effect.arousal;                      # 0.0-1.0 (norepinephrine)
var anxiety: f64 = effect.anxiety;                      # 0.0-1.0 (GABA/glutamate ratio)
var focus: f64 = effect.focus;                          # 0.0-1.0 (acetylcholine)

# HPA → stress
var stress: f64 = effect.stress_multiplier;             # 1.0-3.0 (cortisol)
var burnout: f64 = effect.burnout;                      # 0.0-1.0 (allostatic load)

# Body systems
var sickness: f64 = effect.sickness_behavior;           # 0.0-1.0 (neuroinflammation)
var sympathetic: f64 = effect.sympathetic;              # 0.0-1.0 (fight-or-flight)
var hrv: f64 = effect.hrv;                              # 0.0-1.0 (autonomic regulation)
var intero: f64 = effect.interoceptive_anxiety;         # 0.0-1.0 (body prediction error)

# Brain regions
var control: f64 = effect.executive_control;            # 0.0-1.0 (PFC)
var fear: f64 = effect.fear_level;                      # 0.0-1.0 (amygdala)
var learning: f64 = effect.learning_rate;               # 0.0-1.0 (hippocampus)
var drive: f64 = effect.action_drive;                   # 0.0-1.0 (basal ganglia Go-NoGo)
var motor: f64 = effect.motor_quality;                  # 0.0-1.0 (cerebellum)

msk_brain_state_drop(&brain);
```

Behind it are 1.3.0's 30 single-subsystem functions, each taking one state:
`msk_serotonin_mood_effect(msk_brain_state_neurotransmitter(&brain))`,
`msk_cortisol_stress_amplifier(msk_brain_state_hpa(&brain))`, and so on.

## Spiking networks (standalone)

The spiking module runs on its own, at a millisecond timescale:

```cyrius
include "lib/fmt.cyr"
include "lib/mastishk.cyr"

# Prints "Neuron <k> spiked at <t>ms" (Rust's `{:.1}`; every time here is a multiple of 0.5 ms, so exact).
fn report(k, t: f64) {
    var buf[64];
    print("Neuron ", 7);
    fmt_int(k);
    print(" spiked at ", 11);
    var n = fmt_float_buf(t, &buf, 1);
    print(&buf, n);
    print("ms\n", 3);
    return 0;
}

# A regular-spiking Izhikevich cell driving a LIF cell through one synapse under STDP, for 100 ms.
fn main(): i64 {
    alloc_init();
    var net: MskSpikingNetwork;
    msk_spiking_network_new(&net);

    var izh: MskIzhikevichNeuron;
    msk_izhikevich_neuron_regular_spiking(&izh);
    var cell: MskSpikingNeuron;
    msk_spiking_neuron_izhikevich(&cell, &izh);
    var ta, a = msk_spiking_network_add_neuron(&net, &cell);
    if (is_err_result(ta) == 1) { return 1; }
    var lif: MskLifNeuron;
    msk_lif_neuron_default_params(&lif);
    msk_spiking_neuron_lif(&cell, &lif);
    var tb, b = msk_spiking_network_add_neuron(&net, &cell);
    if (is_err_result(tb) == 1) { return 1; }
    if (is_ok(msk_spiking_network_add_synapse(&net, a, b, 1.5, 2.0)) == 0) { return 1; }   # weight 1.5, delay 2 ms

    # Enable STDP learning (Rust: `net.stdp = Some(StdpRule::default())`; a 0 rule clears it)
    var rule: MskStdpRule;
    msk_stdp_rule_default(&rule);
    msk_spiking_network_set_stdp(&net, &rule);

    # Sustained external drive (current clamp), added to the synaptic input each tick.
    # Regular-spiking cells fire tonically from I ≈ 4; about 21 Hz at I = 10.
    if (is_ok(msk_spiking_network_set_input(&net, a, 10.0)) == 0) { return 1; }

    # Simulate 100 ms in 0.5 ms steps
    var count = 0;
    var spikes = 0;
    var step = 0;
    while (step < 200) {
        if (is_ok(msk_spiking_network_tick(&net, 0.5)) == 0) { return 1; }
        spikes = msk_spiking_network_last_spikes(&net, &count);
        var j = 0;
        while (j < count) {
            report(load64(spikes + 8 * j), net.time_ms);
            j = j + 1;
        }
        step = step + 1;
    }
    msk_spiking_network_drop(&net);
    return 0;
}

var r = main();
sys_exit_group(r);
```

`msk_spiking_network_last_spikes` returns the indices as a pointer to `count` i64 words. They stay valid until the
next call that changes the network.

## Serialization

Every serde type of 1.3.0 reads and writes serde_json's documents. Save and restore a complete brain:

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

# Save (Rust: serde_json::to_string(&brain))
var sb = str_builder_new();
if (is_ok(msk_brain_state_to_json(sb, &brain)) == 0) { return 1; }
var json = str_builder_build(sb);

# Restore (Rust: serde_json::from_str::<BrainState>(&json))
var restored: MskBrainState;
if (is_ok(msk_brain_state_from_json(str_data(json), str_len(json), &restored)) == 0) { return 1; }

msk_brain_state_drop(&restored);
msk_brain_state_drop(&brain);
```

The text is serde_json's, byte for byte, so documents move between 1.3.0 and 2.0:
- **1.3.0's documents load into 2.0.** Their f32 values are read as the nearest f64 of the text.
- **Rust reads 2.0's documents.** 2.0 writes 1.3.0's keys in 1.3.0's order, and Rust reads each value as an f32.
- **Older saves load.** A field that a save predates takes its default, as `#[serde(default)]` did.

A reader that is refused returns `Err(MSK_ERR_DESERIALIZE)` and leaves its output untouched.

`msk_brain_state_from_json` builds the document's value tree on the global heap, which never frees. That is fine for
a one-off restore, but each read keeps its tree: about 39 KB for this 6.6 KB brain document. To read many documents,
use the `_a` form with an arena, reset before each read. A tree too large for the arena is
`Err(MSK_ERR_OUT_OF_MEMORY)`, not `Err(MSK_ERR_DESERIALIZE)`. A growable arena takes more room instead:

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
var sb = str_builder_new();
if (is_ok(msk_brain_state_to_json(sb, &brain)) == 0) { return 1; }
var json = str_builder_build(sb);

# A hundred restores, every tree on one arena: the global heap does not grow
var arena = arena_allocator_growable(65536);
var restored: MskBrainState;
var k = 0;
while (k < 100) {
    reset_via(arena);
    if (is_ok(msk_brain_state_from_json_a(arena, str_data(json), str_len(json), &restored)) == 0) { return 1; }
    msk_brain_state_drop(&restored);
    k = k + 1;
}
msk_brain_state_drop(&brain);
```

## Coupling parameters

All coupling strengths are tunable in place through `brain.coupling`:

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
brain.coupling.sleep_nt_smoothing = 0.3;           # faster sleep-NT transition
brain.coupling.dmn_hpa_gain = 0.6;                 # stronger rumination → stress
brain.coupling.circuit_gain.k_ne = 0.5;            # stronger NE → circuit modulation
brain.coupling.region.ne_amygdala_gain = 0.4;      # stronger NE → amygdala amplification
brain.coupling.max_step_seconds = 1.0;             # internal step for a long dt (default 1 s)
msk_brain_state_drop(&brain);
```

## Stress pacing (HPA kinetics)

The HPA axis uses physiological timescales by default. An acute stressor peaks about 50 minutes later and clears
over about 3 hours. Allostatic load ("burnout") takes about 10 days of sustained stress to become chronic. For game
pacing, compress only the slow load timescales:

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }

# A day of chronic stress counts like 24 days; acute responses are unchanged.
var kinetics: *MskHpaKinetics = msk_hpa_state_kinetics(msk_brain_state_hpa(&brain));
msk_hpa_kinetics_default(kinetics);
msk_hpa_kinetics_scale_load_timescales(kinetics, 1.0 / 24.0);

# Or tune individual constants:
brain.hpa.kinetics.cortisol_half_life_s = 1800.0;
msk_brain_state_drop(&brain);
```

`msk_hpa_kinetics_scale_load_timescales` changes the kinetics in place, where Rust's builder returned a new value. To
keep the original, copy it first: `HpaKinetics` holds no buffer, so a struct assignment copies it.

## Tick rate and time skips

`msk_brain_state_tick(&brain, dt)` gives the same results at 60 fps, at 1 Hz or once a minute. A `dt` longer than
`coupling.max_step_seconds` (default 1 s) is split into equal sub-steps, so `dt` 3600 costs about as much as 3,600
one-second ticks (the [benchmark record](../benchmarks-rust-v-cyrius.md) has the times). Set `max_step_seconds` to 0.0
to turn sub-stepping off, when a fixed cost per call matters more than accuracy at coarse ticks.

A non-finite `dt` (NaN, ±∞) is refused with `MSK_ERR_NON_FINITE_TIME_DELTA`, and a negative one with
`MSK_ERR_NEGATIVE_TIME_DELTA`. Either way the state is left untouched:

```cyrius
var brain: MskBrainState;
if (is_ok(msk_brain_state_default(&brain)) == 0) { return 1; }
var t, code = msk_brain_state_tick(&brain, -1.0);
if (is_err_result(t) == 0 || code != MSK_ERR_NEGATIVE_TIME_DELTA) { return 1; }
msk_brain_state_drop(&brain);
```

`msk_error_name(code)` gives the variant's name (`NegativeTimeDelta`), and `msk_error_message(code)` a fixed message.

## Using pharmacology standalone

`msk_pharmacology_state_tick` removes its previous tick's effects before it applies new ones. If other code in your
loop also moves transmitter baselines (for example `msk_apply_sleep_neurotransmitter_coupling`), call
`msk_pharmacology_state_remove_effects` first, so that code sees drug-free baselines:

```cyrius
var nt: MskNeurotransmitterProfile;
msk_neurotransmitter_profile_default(&nt);
var pharm: MskPharmacologyState;
if (is_ok(msk_pharmacology_state_default(&pharm)) == 0) { return 1; }
var dt: f64 = 1.0;
var stage = MSK_SLEEP_STAGE_NREM2;

msk_pharmacology_state_remove_effects(&pharm, &nt);
if (is_ok(msk_apply_sleep_neurotransmitter_coupling(stage, &nt, 0.2, dt)) == 0) { return 1; }
if (is_ok(msk_pharmacology_state_tick(&pharm, dt, &nt)) == 0) { return 1; }
if (is_ok(msk_neurotransmitter_profile_tick_all(&nt, dt)) == 0) { return 1; }
msk_pharmacology_state_drop(&pharm);
```

## Logging

mastishk's 64 `tracing` events from 1.3.0 are sakshi events under Rust's targets (`mastishk::brain`, …): 39 at TRACE
and 25 at DEBUG. sakshi's default level is INFO, so with no setup the library prints nothing. To see them, set the
level from `MASTISHK_LOG`:

```cyrius
var level = msk_log_init();   # MASTISHK_LOG=debug, mastishk=trace, …; `info` when unset
```

`MASTISHK_LOG` takes level names (`trace` … `error`, `off`) and `mastishk=<level>`. Other filter syntax (per module,
other crates) is refused with one warning, and the default applies. sakshi's level is the process's, shared by every
library that logs through it.
