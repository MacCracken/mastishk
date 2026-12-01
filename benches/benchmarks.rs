use std::hint::black_box;

use criterion::{Criterion, criterion_group, criterion_main};

use mastishk::brain::BrainState;
use mastishk::bridge::brain_mood_modifiers;
use mastishk::circuit::{Circuit, NeuralPopulation};
use mastishk::coupling::{composite_arousal, composite_stress};
use mastishk::hpa::HpaState;
use mastishk::neurotransmitter::NeurotransmitterProfile as Nt;
use mastishk::neurotransmitter::NeurotransmitterProfile;
use mastishk::pharmacology::DrugProfile;
use mastishk::pharmacology::PharmacologyState;
use mastishk::receptor::{ReceptorMap, ReceptorOccupancies};
use mastishk::spiking::{IzhikevichNeuron, LifNeuron, SpikingNetwork, SpikingNeuron, StdpRule};

fn bench_neurotransmitter_tick(c: &mut Criterion) {
    let mut profile = NeurotransmitterProfile::default();
    profile.dopamine.stimulate(0.3);
    profile.norepinephrine.stimulate(0.2);

    c.bench_function("neurotransmitter_tick_all", |b| {
        b.iter(|| {
            let mut p = profile.clone();
            p.tick_all(black_box(0.016)).unwrap();
            p
        })
    });
}

fn bench_circuit_tick(c: &mut Criterion) {
    let mut circuit = Circuit::new();
    let a = circuit.add_population(NeuralPopulation::new("excitatory_1", 0.5, 0.1, true));
    let b = circuit.add_population(NeuralPopulation::new("inhibitory_1", 0.3, 0.2, false));
    let d = circuit.add_population(NeuralPopulation::new("excitatory_2", 0.4, 0.15, true));
    let e = circuit.add_population(NeuralPopulation::new("inhibitory_2", 0.2, 0.25, false));
    circuit.add_synapse(a, b, 0.5).unwrap();
    circuit.add_synapse(b, a, -0.3).unwrap();
    circuit.add_synapse(a, d, 0.4).unwrap();
    circuit.add_synapse(d, e, 0.6).unwrap();
    circuit.add_synapse(e, b, -0.2).unwrap();

    c.bench_function("circuit_tick_4pop_5syn", |b| {
        b.iter(|| {
            let mut c = circuit.clone();
            c.tick(black_box(0.016)).unwrap();
            c
        })
    });
}

fn bench_hpa_tick(c: &mut Criterion) {
    let mut hpa = HpaState::default();
    hpa.stress(0.7);

    c.bench_function("hpa_tick", |b| {
        b.iter(|| {
            let mut h = hpa.clone();
            h.tick(black_box(0.016)).unwrap();
            h
        })
    });
}

fn bench_brain_state_tick(c: &mut Criterion) {
    let mut brain = BrainState::default();
    let a = brain
        .circuit
        .add_population(NeuralPopulation::new("excitatory", 0.5, 0.1, true));
    let b = brain
        .circuit
        .add_population(NeuralPopulation::new("inhibitory", 0.2, 0.2, false));
    brain.circuit.add_synapse(a, b, 0.5).unwrap();
    brain.circuit.add_synapse(b, a, -0.3).unwrap();

    c.bench_function("brain_state_tick", |bench| {
        bench.iter(|| {
            let mut b = brain.clone();
            b.tick(black_box(0.016)).unwrap();
            b
        })
    });
}

fn bench_composite_metrics(c: &mut Criterion) {
    let brain = BrainState::default();

    c.bench_function("composite_arousal", |bench| {
        bench.iter(|| {
            composite_arousal(
                black_box(&brain.neurotransmitter),
                black_box(&brain.circadian),
                black_box(&brain.sleep),
            )
        })
    });

    c.bench_function("composite_stress", |bench| {
        bench.iter(|| {
            composite_stress(
                black_box(&brain.hpa),
                black_box(&brain.dmn),
                black_box(&brain.sleep),
            )
        })
    });
}

fn bench_brain_with_drugs(c: &mut Criterion) {
    let mut brain = BrainState::default();
    let a = brain
        .circuit
        .add_population(NeuralPopulation::new("exc", 0.5, 0.1, true));
    let b = brain
        .circuit
        .add_population(NeuralPopulation::new("inh", 0.2, 0.2, false));
    brain.circuit.add_synapse(a, b, 0.5).unwrap();
    brain.administer_drug(DrugProfile::ssri_fluoxetine(), 0.5);
    brain.administer_drug(DrugProfile::benzodiazepine_diazepam(), 0.3);
    // Absorb past onset
    for _ in 0..7200 {
        brain.tick(1.0).unwrap();
    }

    c.bench_function("brain_state_tick_with_drugs", |bench| {
        bench.iter(|| {
            let mut b = brain.clone();
            b.tick(black_box(0.016)).unwrap();
            b
        })
    });
}

// ── In-place benches (no per-iteration clone) ──────────────────────

fn brain_with_drugs() -> BrainState {
    let mut brain = BrainState::default();
    let a = brain
        .circuit
        .add_population(NeuralPopulation::new("exc", 0.5, 0.1, true));
    let b = brain
        .circuit
        .add_population(NeuralPopulation::new("inh", 0.2, 0.2, false));
    brain.circuit.add_synapse(a, b, 0.5).unwrap();
    brain.administer_drug(DrugProfile::ssri_fluoxetine(), 0.5);
    brain.administer_drug(DrugProfile::benzodiazepine_diazepam(), 0.3);
    brain.coupling.max_step_seconds = 60.0;
    for _ in 0..120 {
        brain.tick(60.0).unwrap();
    }
    brain.coupling.max_step_seconds = 1.0;
    brain
}

fn bench_inplace(c: &mut Criterion) {
    let mut brain = BrainState::default();
    c.bench_function("brain_state_tick_inplace", |b| {
        b.iter(|| brain.tick(black_box(0.016)).unwrap())
    });

    let mut drugged = brain_with_drugs();
    c.bench_function("brain_state_tick_with_drugs_inplace", |b| {
        b.iter(|| drugged.tick(black_box(0.016)).unwrap())
    });

    // Coarse tick: 60 s is sub-stepped into 60 one-second steps.
    let mut coarse = BrainState::default();
    c.bench_function("brain_state_tick_60s_substepped", |b| {
        b.iter(|| coarse.tick(black_box(60.0)).unwrap())
    });

    let brain = brain_with_drugs();
    c.bench_function("brain_mood_modifiers", |b| {
        b.iter(|| brain_mood_modifiers(black_box(&brain)))
    });
}

fn bench_pharmacology(c: &mut Criterion) {
    let mut pharm = PharmacologyState::default();
    let mut nt = Nt::default();
    pharm.administer(DrugProfile::stimulant_amphetamine(), 0.5);
    pharm.administer(DrugProfile::ssri_sertraline(), 0.5);
    pharm.administer(DrugProfile::benzodiazepine_alprazolam(), 0.5);
    for _ in 0..3600 {
        pharm.tick(1.0, &mut nt).unwrap();
    }
    c.bench_function("pharmacology_tick_3drugs", |b| {
        b.iter(|| pharm.tick(black_box(0.016), &mut nt).unwrap())
    });

    let mut idle = PharmacologyState::default();
    let mut nt_idle = Nt::default();
    c.bench_function("pharmacology_tick_idle", |b| {
        b.iter(|| idle.tick(black_box(0.016), &mut nt_idle).unwrap())
    });

    let mut map = ReceptorMap::default();
    let occ = ReceptorOccupancies {
        d1: 0.4,
        d2: -0.3,
        gaba_a: 0.6,
        ht2a: 0.2,
        mu_opioid: 0.5,
        ..Default::default()
    };
    c.bench_function("receptor_map_tick_occupied", |b| {
        b.iter(|| map.tick_all(black_box(&occ), black_box(1.0)).unwrap())
    });
}

fn bench_circuit_32(c: &mut Criterion) {
    let mut circuit = Circuit::new();
    for i in 0..32 {
        circuit.add_population(NeuralPopulation::new(format!("p{i}"), 0.3, 0.1, i % 4 != 0));
    }
    for i in 0..32 {
        let w = if i % 4 == 0 { -0.3 } else { 0.2 };
        circuit.add_synapse(i, (i + 1) % 32, w).unwrap();
        circuit.add_synapse(i, (i + 7) % 32, w).unwrap();
    }
    c.bench_function("circuit_tick_32pop_64syn_inplace", |b| {
        b.iter(|| circuit.tick(black_box(0.016)).unwrap())
    });
}

fn bench_spiking(c: &mut Criterion) {
    let mut net = SpikingNetwork::new();
    for i in 0..100 {
        let neuron = if i % 5 == 0 {
            SpikingNeuron::Izhikevich(IzhikevichNeuron::fast_spiking())
        } else if i % 2 == 0 {
            SpikingNeuron::Izhikevich(IzhikevichNeuron::regular_spiking())
        } else {
            SpikingNeuron::Lif(LifNeuron::default_params())
        };
        net.add_neuron(neuron);
    }
    for i in 0..100 {
        for k in [1, 13, 37] {
            let w = if i % 5 == 0 { -2.0 } else { 3.0 };
            net.add_synapse(i, (i + k) % 100, w, 1.0).unwrap();
        }
    }
    net.stdp = Some(StdpRule::default());
    // Kick a few neurons so the network is active.
    for i in (0..100).step_by(10) {
        net.neurons[i] = SpikingNeuron::Izhikevich(IzhikevichNeuron {
            v: 31.0,
            ..IzhikevichNeuron::regular_spiking()
        });
    }
    c.bench_function("spiking_network_100n_300syn_tick_0_5ms", |b| {
        b.iter(|| net.tick(black_box(0.5)).unwrap())
    });
}

/// The 100-neuron network from `bench_spiking`, held active by external input
/// currents (~22 Hz per neuron, ~1.1 spikes per 0.5 ms tick at steady state),
/// so spike queueing, delivery and STDP are measured under load.
fn bench_spiking_active(c: &mut Criterion) {
    let mut net = SpikingNetwork::new();
    let mut drive = Vec::with_capacity(100);
    for i in 0..100 {
        let (neuron, current) = if i % 5 == 0 {
            (
                SpikingNeuron::Izhikevich(IzhikevichNeuron::fast_spiking()),
                5.0,
            )
        } else if i % 2 == 0 {
            (
                SpikingNeuron::Izhikevich(IzhikevichNeuron::regular_spiking()),
                6.0,
            )
        } else {
            (SpikingNeuron::Lif(LifNeuron::default_params()), 1.1)
        };
        net.add_neuron(neuron);
        drive.push(current);
    }
    for i in 0..100 {
        for k in [1, 13, 37] {
            let w = if i % 5 == 0 { -2.0 } else { 3.0 };
            net.add_synapse(i, (i + k) % 100, w, 1.0).unwrap();
        }
    }
    net.stdp = Some(StdpRule::default());
    net.set_inputs(&drive).unwrap();
    // Settle activity and STDP weights (25 s simulated).
    for _ in 0..50_000 {
        net.tick(0.5).unwrap();
    }
    c.bench_function("spiking_network_100n_active_tick_0_5ms", |b| {
        b.iter(|| net.tick(black_box(0.5)).unwrap())
    });
}

criterion_group!(
    benches,
    bench_neurotransmitter_tick,
    bench_circuit_tick,
    bench_hpa_tick,
    bench_brain_state_tick,
    bench_brain_with_drugs,
    bench_composite_metrics,
    bench_inplace,
    bench_pharmacology,
    bench_circuit_32,
    bench_spiking,
    bench_spiking_active
);
criterion_main!(benches);
