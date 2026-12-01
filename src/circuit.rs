//! Neural circuit primitives — excitatory/inhibitory populations, firing rates.
//!
//! Simple rate-model neural populations with synaptic propagation. Not a
//! spiking simulator — these are mean-field models suitable
//! for personality/emotion simulation at behavioral timescales.

use crate::error::{MastishkError, validate_dt};
use serde::{Deserialize, Serialize};

/// A neural population's activity state.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NeuralPopulation {
    /// Population label.
    pub name: String,
    /// Firing rate (0.0 = silent, 1.0 = maximal).
    pub rate: f32,
    /// Resting rate.
    pub resting_rate: f32,
    /// Time constant for rate changes (seconds).
    pub tau: f32,
    /// Whether this is excitatory (true) or inhibitory (false).
    pub excitatory: bool,
}

impl NeuralPopulation {
    /// Create a new population.
    #[must_use]
    pub fn new(name: impl Into<String>, resting_rate: f32, tau: f32, excitatory: bool) -> Self {
        Self {
            name: name.into(),
            rate: resting_rate,
            resting_rate,
            tau,
            excitatory,
        }
    }

    /// Apply input drive and decay toward resting rate over `dt` seconds.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`.
    #[inline]
    pub fn tick(&mut self, input: f32, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        self.tick_unchecked(input, dt);
        Ok(())
    }

    /// Tick without validating dt. Used by [`Circuit::tick`] after a single
    /// validation pass.
    #[inline]
    pub(crate) fn tick_unchecked(&mut self, input: f32, dt: f32) {
        let target = (self.resting_rate + input).clamp(0.0, 1.0);
        // A non-positive time constant means the rate follows its target instantly
        // (and avoids 0/0 = NaN when dt is also zero).
        let alpha = if self.tau > 0.0 {
            1.0 - (-dt / self.tau).exp()
        } else {
            1.0
        };
        self.rate += (target - self.rate) * alpha;
        self.rate = self.rate.clamp(0.0, 1.0);
    }

    /// How far from resting rate.
    #[inline]
    #[must_use]
    pub fn activation(&self) -> f32 {
        self.rate - self.resting_rate
    }
}

/// Circuits with at most this many populations tick without heap allocation.
const STACK_POPULATIONS: usize = 32;

/// A synaptic connection between two populations.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Synapse {
    /// Source population index.
    pub from: usize,
    /// Target population index.
    pub to: usize,
    /// Connection weight (-1.0 to 1.0, negative = inhibitory).
    pub weight: f32,
}

/// A simple circuit of connected neural populations.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Circuit {
    /// Neural populations.
    pub populations: Vec<NeuralPopulation>,
    /// Synaptic connections.
    pub synapses: Vec<Synapse>,
}

impl Circuit {
    /// Create an empty circuit.
    #[must_use]
    pub fn new() -> Self {
        Self {
            populations: Vec::new(),
            synapses: Vec::new(),
        }
    }

    /// Add a population, returns its index.
    pub fn add_population(&mut self, pop: NeuralPopulation) -> usize {
        let idx = self.populations.len();
        tracing::debug!(name = %pop.name, idx, excitatory = pop.excitatory, "population added");
        self.populations.push(pop);
        idx
    }

    /// Add a synapse between two populations.
    ///
    /// # Errors
    /// Returns [`MastishkError::InvalidCircuit`] if `from` or `to` is out of bounds.
    pub fn add_synapse(
        &mut self,
        from: usize,
        to: usize,
        weight: f32,
    ) -> Result<(), MastishkError> {
        let len = self.populations.len();
        if from >= len || to >= len {
            return Err(MastishkError::InvalidCircuit(format!(
                "synapse {from}->{to} out of bounds (population count: {len})"
            )));
        }
        tracing::debug!(from, to, weight, "synapse added");
        self.synapses.push(Synapse { from, to, weight });
        Ok(())
    }

    /// Tick the circuit: compute inputs from synapses, then update all populations.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`.
    #[inline]
    pub fn tick(&mut self, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        tracing::trace!(
            dt,
            populations = self.populations.len(),
            synapses = self.synapses.len(),
            "ticking circuit"
        );
        self.propagate(1.0, dt);
        Ok(())
    }

    /// Tick with a global neuromodulatory gain applied to all synaptic weights.
    ///
    /// `gain` multiplicatively scales all synaptic inputs for this tick only.
    /// The stored weights are not modified. Equivalent to `tick` when `gain == 1.0`.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`.
    #[inline]
    pub fn tick_with_gain(&mut self, gain: f32, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        tracing::trace!(
            dt,
            gain,
            populations = self.populations.len(),
            synapses = self.synapses.len(),
            "ticking circuit with gain"
        );
        self.propagate(gain, dt);
        Ok(())
    }

    /// Accumulate gain-scaled synaptic input per population, then advance each
    /// population. Circuits of up to `STACK_POPULATIONS` populations use a
    /// stack buffer, so the common case performs no heap allocation.
    #[inline]
    fn propagate(&mut self, gain: f32, dt: f32) {
        let n = self.populations.len();
        if n <= STACK_POPULATIONS {
            let mut inputs = [0.0_f32; STACK_POPULATIONS];
            self.propagate_into(&mut inputs[..n], gain, dt);
        } else {
            let mut inputs = vec![0.0_f32; n];
            self.propagate_into(&mut inputs, gain, dt);
        }
    }

    #[inline]
    fn propagate_into(&mut self, inputs: &mut [f32], gain: f32, dt: f32) {
        let n = inputs.len();
        for syn in &self.synapses {
            if syn.from < n && syn.to < n {
                inputs[syn.to] += self.populations[syn.from].rate * syn.weight * gain;
            }
        }
        for (pop, &input) in self.populations.iter_mut().zip(inputs.iter()) {
            pop.tick_unchecked(input, dt);
        }
    }

    /// Apply Hebbian learning to synaptic weights.
    ///
    /// Strengthens synapses whose pre- and postsynaptic populations are
    /// coactive: the weight's magnitude grows by `learning_rate * pre_rate * post_rate`
    /// and its sign is preserved (Dale's principle), so an inhibitory synapse
    /// becomes more inhibitory rather than drifting toward excitation. A zero
    /// weight takes the sign of its source population. This rule only
    /// potentiates; there is no decay term. Weights are clamped to `[-1.0, 1.0]`.
    #[inline]
    pub fn apply_hebbian(&mut self, learning_rate: f32) {
        for syn in &mut self.synapses {
            if let (Some(pre), Some(post)) =
                (self.populations.get(syn.from), self.populations.get(syn.to))
            {
                let sign = if syn.weight > 0.0 || (syn.weight == 0.0 && pre.excitatory) {
                    1.0
                } else {
                    -1.0
                };
                let magnitude =
                    (syn.weight.abs() + learning_rate * pre.rate * post.rate).clamp(0.0, 1.0);
                syn.weight = sign * magnitude;
            }
        }
        tracing::trace!(learning_rate, "Hebbian learning applied");
    }
}

impl Default for Circuit {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_population_tick() {
        let mut pop = NeuralPopulation::new("test", 0.2, 0.5, true);
        pop.tick(0.5, 1.0).unwrap();
        assert!(pop.rate > 0.2);
    }

    #[test]
    fn test_circuit_excitation() {
        let mut c = Circuit::new();
        let a = c.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        let b = c.add_population(NeuralPopulation::new("B", 0.1, 0.1, true));
        c.add_synapse(a, b, 0.5).unwrap();
        c.tick(0.5).unwrap();
        assert!(c.populations[b].rate > 0.1);
    }

    #[test]
    fn test_circuit_inhibition() {
        let mut c = Circuit::new();
        let a = c.add_population(NeuralPopulation::new("A", 0.8, 0.1, true));
        let b = c.add_population(NeuralPopulation::new("B", 0.5, 0.1, false));
        c.add_synapse(a, b, -0.5).unwrap();
        c.tick(0.5).unwrap();
        assert!(c.populations[b].rate < 0.5);
    }

    #[test]
    fn test_serde_roundtrip() {
        let c = Circuit::new();
        let json = serde_json::to_string(&c).unwrap();
        let c2: Circuit = serde_json::from_str(&json).unwrap();
        assert_eq!(c2.populations.len(), 0);
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut pop = NeuralPopulation::new("test", 0.2, 0.5, true);
        assert!(pop.tick(0.0, -1.0).is_err());

        let mut c = Circuit::new();
        c.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        assert!(c.tick(-0.5).is_err());
    }

    #[test]
    fn test_activation() {
        let mut pop = NeuralPopulation::new("test", 0.2, 0.5, true);
        assert!((pop.activation() - 0.0).abs() < f32::EPSILON);
        pop.tick(0.5, 1.0).unwrap();
        assert!(pop.activation() > 0.0);
    }

    #[test]
    fn test_empty_circuit_tick() {
        let mut c = Circuit::new();
        c.tick(1.0).unwrap(); // should not panic
    }

    #[test]
    fn test_out_of_bounds_synapse_rejected() {
        let mut c = Circuit::new();
        c.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        assert!(c.add_synapse(0, 99, 0.5).is_err()); // invalid target
        assert!(c.add_synapse(99, 0, 0.5).is_err()); // invalid source
    }

    #[test]
    fn test_tick_with_gain_amplifies() {
        // Build identical circuits, tick one with gain > 1
        let mut c1 = Circuit::new();
        let a1 = c1.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        let b1 = c1.add_population(NeuralPopulation::new("B", 0.1, 0.1, true));
        c1.add_synapse(a1, b1, 0.5).unwrap();

        let mut c2 = c1.clone();

        c1.tick(0.5).unwrap();
        c2.tick_with_gain(2.0, 0.5).unwrap();

        // Higher gain should produce higher rate on B
        assert!(c2.populations[b1].rate > c1.populations[b1].rate);
    }

    #[test]
    fn test_tick_with_gain_one_equals_tick() {
        let mut c1 = Circuit::new();
        let a = c1.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        let b = c1.add_population(NeuralPopulation::new("B", 0.1, 0.1, true));
        c1.add_synapse(a, b, 0.5).unwrap();

        let mut c2 = c1.clone();

        c1.tick(0.5).unwrap();
        c2.tick_with_gain(1.0, 0.5).unwrap();

        assert!((c1.populations[b].rate - c2.populations[b].rate).abs() < f32::EPSILON);
    }

    #[test]
    fn test_hebbian_preserves_sign() {
        let mut c = Circuit::new();
        let e = c.add_population(NeuralPopulation::new("E", 0.8, 0.1, true));
        let i = c.add_population(NeuralPopulation::new("I", 0.8, 0.1, false));
        c.add_synapse(e, i, 0.2).unwrap();
        c.add_synapse(i, e, -0.2).unwrap();
        for _ in 0..100 {
            c.apply_hebbian(0.05);
        }
        // Excitatory strengthens toward +1, inhibitory toward -1; neither flips.
        assert!((c.synapses[0].weight - 1.0).abs() < f32::EPSILON);
        assert!((c.synapses[1].weight + 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_hebbian_zero_weight_takes_source_sign() {
        let mut c = Circuit::new();
        let i = c.add_population(NeuralPopulation::new("I", 0.5, 0.1, false));
        let e = c.add_population(NeuralPopulation::new("E", 0.5, 0.1, true));
        c.add_synapse(i, e, 0.0).unwrap();
        c.apply_hebbian(0.1);
        assert!(c.synapses[0].weight < 0.0);
    }

    #[test]
    fn test_zero_tau_is_finite() {
        let mut pop = NeuralPopulation::new("instant", 0.2, 0.0, true);
        pop.tick(0.3, 0.0).unwrap();
        assert!(pop.rate.is_finite());
        pop.tick(0.3, 1.0).unwrap();
        assert!((pop.rate - 0.5).abs() < 1e-6);
    }

    #[test]
    fn test_large_circuit_uses_heap_path() {
        let mut c = Circuit::new();
        for k in 0..(STACK_POPULATIONS + 8) {
            c.add_population(NeuralPopulation::new(format!("p{k}"), 0.2, 0.5, true));
        }
        c.add_synapse(0, STACK_POPULATIONS + 7, 0.5).unwrap();
        c.tick(1.0).unwrap();
        assert!(c.populations[STACK_POPULATIONS + 7].rate > 0.2);
    }

    #[test]
    fn test_hand_built_invalid_synapse_ignored() {
        let mut c = Circuit::new();
        c.add_population(NeuralPopulation::new("A", 0.5, 0.1, true));
        c.synapses.push(Synapse {
            from: 0,
            to: 7,
            weight: 0.5,
        });
        c.tick(1.0).unwrap();
        c.apply_hebbian(0.1);
    }

    #[test]
    fn test_tick_with_gain_negative_dt_rejected() {
        let mut c = Circuit::new();
        assert!(c.tick_with_gain(1.0, -1.0).is_err());
    }
}
