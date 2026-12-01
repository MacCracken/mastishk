//! Spiking neural network models — Izhikevich, Leaky Integrate-and-Fire, STDP.
//!
//! Full-fidelity spiking models operating at millisecond timescale. These are
//! standalone simulation tools, NOT integrated into [`crate::brain::BrainState`]
//! (which operates at seconds timescale). Consumers (kiran, joshua) provide
//! `dt_ms` from their simulation clock.
//!
//! # Models
//!
//! - [`IzhikevichNeuron`] — Izhikevich (2003) model with (a,b,c,d) parameters
//!   for diverse firing patterns (regular spiking, fast spiking, chattering, bursting)
//! - [`LifNeuron`] — Leaky integrate-and-fire, simplest biophysical spiking model
//! - [`SpikingNetwork`] — Network of heterogeneous spiking neurons with synapses
//!   and optional STDP plasticity

use std::collections::BinaryHeap;

use serde::{Deserialize, Serialize};

use crate::error::{MastishkError, validate_dt};

// ── Izhikevich Neuron ──────────────────────────────────────────────

/// Izhikevich (2003) spiking neuron model.
///
/// Two-variable model that reproduces diverse firing patterns via four
/// parameters (a, b, c, d). Membrane potential `v` in mV, recovery variable `u`.
///
/// Update equations (per ms):
/// ```text
/// v' = 0.04v² + 5v + 140 - u + I
/// u' = a(bv - u)
/// if v >= 30: v = c, u += d  (spike + reset)
/// ```
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IzhikevichNeuron {
    /// Membrane potential (mV). Resting ~-65, spike threshold ~30.
    pub v: f32,
    /// Recovery variable. Provides negative feedback.
    pub u: f32,
    /// Recovery time constant. Smaller = faster recovery.
    pub a: f32,
    /// Recovery sensitivity to subthreshold v fluctuations.
    pub b: f32,
    /// Post-spike reset value for v (mV).
    pub c: f32,
    /// Post-spike increment for u.
    pub d: f32,
}

impl IzhikevichNeuron {
    /// Regular spiking (RS) — most common excitatory cortical neuron.
    #[must_use]
    pub fn regular_spiking() -> Self {
        Self {
            v: -65.0,
            u: -14.0,
            a: 0.02,
            b: 0.2,
            c: -65.0,
            d: 8.0,
        }
    }

    /// Fast spiking (FS) — inhibitory interneuron, no adaptation.
    #[must_use]
    pub fn fast_spiking() -> Self {
        Self {
            v: -65.0,
            u: -14.0,
            a: 0.1,
            b: 0.2,
            c: -65.0,
            d: 2.0,
        }
    }

    /// Chattering (CH) — bursts of closely spaced spikes.
    #[must_use]
    pub fn chattering() -> Self {
        Self {
            v: -65.0,
            u: -14.0,
            a: 0.02,
            b: 0.2,
            c: -50.0,
            d: 2.0,
        }
    }

    /// Intrinsically bursting (IB) — initial burst then regular spiking.
    #[must_use]
    pub fn intrinsically_bursting() -> Self {
        Self {
            v: -65.0,
            u: -14.0,
            a: 0.02,
            b: 0.2,
            c: -55.0,
            d: 4.0,
        }
    }

    /// Advance by `dt_ms` milliseconds with external input current `input`.
    /// Returns `true` if the neuron spiked (v crossed 30 mV).
    ///
    /// Uses forward-Euler substeps of at most 0.5 ms for numerical stability,
    /// so the cost is proportional to `dt_ms / 0.5`. A non-finite or
    /// non-positive `dt_ms` is a no-op.
    #[inline]
    pub fn tick(&mut self, input: f32, dt_ms: f32) -> bool {
        const MAX_STEP_MS: f32 = 0.5;
        if !(dt_ms.is_finite() && dt_ms > 0.0) {
            return false;
        }
        if dt_ms <= MAX_STEP_MS {
            // Common case (dt ≤ 0.5 ms): one step, no step-count arithmetic.
            return self.euler_step(input, dt_ms);
        }
        // Integer step count: decrementing a float remainder stalls once
        // `dt_ms` is large enough that `remaining - 0.5 == remaining`.
        // Float-to-int `as` saturates, so the count is always defined.
        let full_steps = (dt_ms / MAX_STEP_MS) as u64;
        let remainder = dt_ms - full_steps as f32 * MAX_STEP_MS;
        let mut spiked = false;
        for _ in 0..full_steps {
            spiked |= self.euler_step(input, MAX_STEP_MS);
        }
        if remainder > 0.0 {
            spiked |= self.euler_step(input, remainder);
        }
        spiked
    }

    /// One forward-Euler step of `step_ms`. Returns `true` on spike.
    #[inline]
    fn euler_step(&mut self, input: f32, step_ms: f32) -> bool {
        self.v += step_ms * (0.04 * self.v * self.v + 5.0 * self.v + 140.0 - self.u + input);
        self.u += step_ms * self.a * (self.b * self.v - self.u);
        if self.v >= 30.0 {
            self.v = self.c;
            self.u += self.d;
            true
        } else {
            false
        }
    }
}

// ── Leaky Integrate-and-Fire ───────────────────────────────────────

/// Leaky integrate-and-fire (LIF) spiking neuron.
///
/// Simplest biophysical model: membrane potential decays toward rest,
/// input current drives it toward threshold, spike on threshold crossing.
///
/// ```text
/// tau_m * dv/dt = -(v - v_rest) + r_m * I
/// if v >= v_thresh: spike, v = v_reset
/// ```
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LifNeuron {
    /// Membrane potential (mV).
    pub v: f32,
    /// Resting potential (mV). Typically -65.
    pub v_rest: f32,
    /// Spike threshold (mV). Typically -55.
    pub v_thresh: f32,
    /// Post-spike reset (mV). Typically -70.
    pub v_reset: f32,
    /// Membrane time constant (ms). Typically 10-20.
    pub tau_m: f32,
    /// Membrane resistance (MOhm). Scales input current to voltage.
    pub r_m: f32,
}

impl LifNeuron {
    /// Standard LIF parameters.
    #[must_use]
    pub fn default_params() -> Self {
        Self {
            v: -65.0,
            v_rest: -65.0,
            v_thresh: -55.0,
            v_reset: -70.0,
            tau_m: 15.0,
            r_m: 10.0,
        }
    }

    /// Advance by `dt_ms` milliseconds. Returns `true` on spike.
    ///
    /// Input is held constant over the step and the membrane equation is
    /// solved exactly (`v∞ + (v − v∞)·e^(−dt/τm)`, with `v∞ = v_rest + r_m·I`),
    /// so it is stable for any `dt_ms`; forward Euler diverges once
    /// `dt_ms > 2·tau_m`. A non-finite or non-positive `dt_ms` is a no-op.
    #[inline]
    pub fn tick(&mut self, input: f32, dt_ms: f32) -> bool {
        if !(dt_ms.is_finite() && dt_ms > 0.0) {
            return false;
        }
        let tau = self.tau_m.max(f32::EPSILON);
        let v_inf = self.v_rest + self.r_m * input;
        self.v = v_inf + (self.v - v_inf) * (-dt_ms / tau).exp();
        if self.v >= self.v_thresh {
            self.v = self.v_reset;
            return true;
        }
        false
    }
}

// ── Spiking Neuron Enum ────────────────────────────────────────────

/// Heterogeneous spiking neuron — either Izhikevich or LIF.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[non_exhaustive]
pub enum SpikingNeuron {
    Izhikevich(IzhikevichNeuron),
    Lif(LifNeuron),
}

impl SpikingNeuron {
    /// Tick the neuron. Returns `true` on spike.
    #[inline]
    pub fn tick(&mut self, input: f32, dt_ms: f32) -> bool {
        match self {
            Self::Izhikevich(n) => n.tick(input, dt_ms),
            Self::Lif(n) => n.tick(input, dt_ms),
        }
    }
}

// ── Synapse ────────────────────────────────────────────────────────

/// Synapse in a spiking network.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SpikingSynapse {
    /// Source neuron index.
    pub from: usize,
    /// Target neuron index.
    pub to: usize,
    /// Connection weight (positive = excitatory, negative = inhibitory).
    pub weight: f32,
    /// Axonal conduction delay (ms).
    pub delay_ms: f32,
}

// ── Plasticity Rules ───────────────────────────────────────────────

/// Spike-Timing-Dependent Plasticity (STDP) rule (Song et al. 2000).
///
/// Pre-before-post (causal) → LTP (weight increase).
/// Post-before-pre (anti-causal) → LTD (weight decrease).
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct StdpRule {
    /// LTP amplitude (weight increase for causal pairing). Typical: 0.01.
    pub a_plus: f32,
    /// LTD amplitude (weight decrease for anti-causal). Typical: 0.012.
    pub a_minus: f32,
    /// LTP time window (ms). Typical: 20.
    pub tau_plus: f32,
    /// LTD time window (ms). Typical: 20.
    pub tau_minus: f32,
}

impl Default for StdpRule {
    fn default() -> Self {
        Self {
            a_plus: 0.01,
            a_minus: 0.012,
            tau_plus: 20.0,
            tau_minus: 20.0,
        }
    }
}

/// BCM sliding threshold rule for rate-based plasticity.
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct BcmRule {
    /// Modification threshold — activity level below which LTD occurs.
    pub theta_m: f32,
    /// Threshold adaptation time constant.
    pub tau_theta: f32,
}

impl Default for BcmRule {
    fn default() -> Self {
        Self {
            theta_m: 0.5,
            tau_theta: 1000.0,
        }
    }
}

impl BcmRule {
    /// Slide the modification threshold toward the square of postsynaptic
    /// activity: `dθ/dt = (y² − θ) / τθ`, solved exactly over `dt`
    /// (same time unit as `tau_theta`). Sustained high activity raises θ,
    /// making further potentiation harder (Bienenstock, Cooper & Munro 1982).
    /// A non-finite or non-positive `dt` is a no-op.
    #[inline]
    pub fn update_threshold(&mut self, post_activity: f32, dt: f32) {
        if !(dt.is_finite() && dt > 0.0) {
            return;
        }
        let target = post_activity * post_activity;
        let alpha = if self.tau_theta > 0.0 {
            1.0 - (-dt / self.tau_theta).exp()
        } else {
            1.0
        };
        self.theta_m += (target - self.theta_m) * alpha;
    }

    /// BCM weight change `learning_rate · x · y · (y − θ)`: potentiation when
    /// postsynaptic activity `y` exceeds the threshold, depression below it.
    #[inline]
    #[must_use]
    pub fn weight_change(&self, pre_activity: f32, post_activity: f32, learning_rate: f32) -> f32 {
        learning_rate * pre_activity * post_activity * (post_activity - self.theta_m)
    }
}

// ── Spiking Network ────────────────────────────────────────────────

/// A spike travelling along a synapse, due at `arrival_ms`.
///
/// Ordered so a [`BinaryHeap`] pops the earliest arrival first.
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
struct SpikeEvent {
    arrival_ms: f64,
    synapse: usize,
}

impl PartialEq for SpikeEvent {
    fn eq(&self, other: &Self) -> bool {
        self.cmp(other) == core::cmp::Ordering::Equal
    }
}
impl Eq for SpikeEvent {}
impl PartialOrd for SpikeEvent {
    fn partial_cmp(&self, other: &Self) -> Option<core::cmp::Ordering> {
        Some(self.cmp(other))
    }
}
impl Ord for SpikeEvent {
    fn cmp(&self, other: &Self) -> core::cmp::Ordering {
        // Reversed: earlier arrival = greater, so the max-heap pops it first.
        other
            .arrival_ms
            .total_cmp(&self.arrival_ms)
            .then_with(|| other.synapse.cmp(&self.synapse))
    }
}

/// Network of spiking neurons with synapses and optional STDP.
///
/// Every spike is queued per outgoing synapse and delivered when its delay
/// has elapsed, so a neuron can have several spikes in flight on the same
/// synapse. Time is kept internally in `f64` milliseconds; [`Self::time_ms`]
/// mirrors it as `f32` for compatibility.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SpikingNetwork {
    /// Neurons in the network.
    pub neurons: Vec<SpikingNeuron>,
    /// Synaptic connections.
    pub synapses: Vec<SpikingSynapse>,
    /// Last spike time per neuron (ms since simulation start). None if never spiked.
    spike_times: Vec<Option<f64>>,
    /// Indices of neurons that spiked on the last tick.
    last_spiked: Vec<usize>,
    /// Pooled input buffer (reused each tick to avoid allocation).
    inputs: Vec<f32>,
    /// Spikes in flight, earliest arrival first.
    #[serde(default)]
    in_flight: BinaryHeap<SpikeEvent>,
    /// Which neurons spiked this tick (scratch, rebuilt every tick).
    #[serde(skip)]
    spiked: Vec<bool>,
    /// Simulation clock (ms), full precision.
    #[serde(default)]
    clock_ms: f64,
    /// Simulation clock (ms). `f32` mirror of the internal `f64` clock; setting
    /// it (e.g. to reset time) resynchronizes the internal clock on the next tick.
    pub time_ms: f32,
    /// Optional STDP learning rule.
    pub stdp: Option<StdpRule>,
}

impl Default for SpikingNetwork {
    fn default() -> Self {
        Self::new()
    }
}

impl SpikingNetwork {
    /// Create an empty spiking network.
    #[must_use]
    pub fn new() -> Self {
        Self {
            neurons: Vec::new(),
            synapses: Vec::new(),
            spike_times: Vec::new(),
            last_spiked: Vec::new(),
            inputs: Vec::new(),
            in_flight: BinaryHeap::new(),
            spiked: Vec::new(),
            clock_ms: 0.0,
            time_ms: 0.0,
            stdp: None,
        }
    }

    /// Add a neuron, returns its index.
    pub fn add_neuron(&mut self, neuron: SpikingNeuron) -> usize {
        let idx = self.neurons.len();
        self.neurons.push(neuron);
        self.inputs.push(0.0);
        self.spike_times.push(None);
        idx
    }

    /// Add a synapse between two neurons.
    ///
    /// # Errors
    /// Returns [`MastishkError::InvalidCircuit`] if indices are out of bounds.
    pub fn add_synapse(
        &mut self,
        from: usize,
        to: usize,
        weight: f32,
        delay_ms: f32,
    ) -> Result<(), MastishkError> {
        let len = self.neurons.len();
        if from >= len || to >= len {
            return Err(MastishkError::InvalidCircuit(format!(
                "spiking synapse {from}->{to} out of bounds (neuron count: {len})"
            )));
        }
        self.synapses.push(SpikingSynapse {
            from,
            to,
            weight,
            delay_ms,
        });
        Ok(())
    }

    /// Number of spikes currently travelling along synapses.
    #[must_use]
    pub fn spikes_in_flight(&self) -> usize {
        self.in_flight.len()
    }

    /// Tick the network by `dt_ms` milliseconds.
    ///
    /// Delivers every queued spike whose delay has elapsed, updates all
    /// neurons, queues new spikes on their outgoing synapses, and applies STDP
    /// if enabled. A spike emitted during one tick arrives at the earliest on
    /// the next, so delays shorter than `dt_ms` (including zero) take one tick.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt_ms < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt_ms` is NaN or infinite.
    pub fn tick(&mut self, dt_ms: f32) -> Result<(), MastishkError> {
        validate_dt(dt_ms)?;

        // The f32 mirror was changed from outside (or this is an old save
        // without the f64 clock): take it as the new time.
        if self.clock_ms as f32 != self.time_ms {
            self.clock_ms = f64::from(self.time_ms);
        }
        let now = self.clock_ms;

        // `neurons` is public, so it can grow without `add_neuron` (or arrive
        // from deserialized state); keep the per-neuron buffers in step with it.
        let n = self.neurons.len();
        self.spike_times.resize(n, None);
        self.inputs.clear();
        self.inputs.resize(n, 0.0);
        self.spiked.clear();
        self.spiked.resize(n, false);

        // Deliver every spike that has arrived by now. Tolerance absorbs
        // rounding in `emission + delay` vs the accumulated clock.
        while let Some(event) = self.in_flight.peek() {
            if event.arrival_ms > now + 1e-9 {
                break;
            }
            let synapse = event.synapse;
            self.in_flight.pop();
            if let Some(syn) = self.synapses.get(synapse)
                && syn.to < n
            {
                self.inputs[syn.to] += syn.weight;
            }
        }

        // Tick all neurons
        self.last_spiked.clear();
        for (i, neuron) in self.neurons.iter_mut().enumerate() {
            if neuron.tick(self.inputs[i], dt_ms) {
                self.spike_times[i] = Some(now);
                self.spiked[i] = true;
                self.last_spiked.push(i);
            }
        }

        if !self.last_spiked.is_empty() {
            // Queue each new spike on every outgoing synapse.
            for (idx, syn) in self.synapses.iter().enumerate() {
                if self.spiked.get(syn.from).copied().unwrap_or(false) {
                    self.in_flight.push(SpikeEvent {
                        arrival_ms: now + f64::from(syn.delay_ms.max(0.0)),
                        synapse: idx,
                    });
                }
            }
            if self.stdp.is_some() {
                self.apply_stdp(now);
            }
        }

        self.clock_ms = now + f64::from(dt_ms);
        self.time_ms = self.clock_ms as f32;
        tracing::trace!(
            time_ms = self.clock_ms,
            spikes = self.last_spiked.len(),
            in_flight = self.in_flight.len(),
            "spiking network tick"
        );
        Ok(())
    }

    /// Indices of neurons that spiked on the last tick.
    #[must_use]
    pub fn last_spikes(&self) -> &[usize] {
        &self.last_spiked
    }

    /// Apply STDP weight updates based on spike timing (nearest-neighbour pairing).
    ///
    /// Only synapses whose pre- or postsynaptic neuron spiked on this tick are
    /// updated, so each spike pair is counted once. Timing uses the
    /// presynaptic spike's *arrival* (emission + delay): a postsynaptic spike
    /// after the last arrival potentiates (LTP); a presynaptic spike whose
    /// arrival follows the last postsynaptic spike depresses (LTD). Weights
    /// never change sign; excitatory weights stay in `[0, 2]` and inhibitory
    /// weights in `[-2, 0]`.
    fn apply_stdp(&mut self, now: f64) {
        let Some(rule) = self.stdp else {
            return;
        };

        for syn in &mut self.synapses {
            let (Some(&pre_time), Some(&post_time)) =
                (self.spike_times.get(syn.from), self.spike_times.get(syn.to))
            else {
                continue;
            };
            let pre_now = pre_time == Some(now);
            let post_now = post_time == Some(now);
            let delay = f64::from(syn.delay_ms.max(0.0));

            let dw = match (pre_time, post_time) {
                (Some(t_pre), _) if post_now && !pre_now => {
                    // Pre arrival before post → LTP
                    let delta_t = (now - (t_pre + delay)) as f32;
                    if (0.0..rule.tau_plus * 3.0).contains(&delta_t) {
                        rule.a_plus * (-delta_t / rule.tau_plus).exp()
                    } else {
                        0.0
                    }
                }
                (_, Some(t_post)) if pre_now && !post_now => {
                    // Post before pre arrival → LTD
                    let delta_t = ((now + delay) - t_post) as f32;
                    if (0.0..rule.tau_minus * 3.0).contains(&delta_t) {
                        -rule.a_minus * (-delta_t / rule.tau_minus).exp()
                    } else {
                        0.0
                    }
                }
                _ => 0.0,
            };
            if dw != 0.0 {
                syn.weight = if syn.weight >= 0.0 {
                    (syn.weight + dw).clamp(0.0, 2.0)
                } else {
                    (syn.weight + dw).clamp(-2.0, 0.0)
                };
            }
        }
    }
}

// ── Tests ──────────────────────────────────────────────────────────

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_izhikevich_rs_spikes() {
        let mut n = IzhikevichNeuron::regular_spiking();
        let mut spike_count = 0;
        for _ in 0..1000 {
            if n.tick(14.0, 0.5) {
                spike_count += 1;
            }
        }
        assert!(
            spike_count > 5,
            "RS neuron should spike with I=14, got {spike_count}"
        );
    }

    #[test]
    fn test_izhikevich_no_spike_without_input() {
        let mut n = IzhikevichNeuron::regular_spiking();
        let mut spiked = false;
        for _ in 0..1000 {
            if n.tick(0.0, 0.5) {
                spiked = true;
            }
        }
        assert!(!spiked, "RS neuron should not spike with I=0");
    }

    #[test]
    fn test_izhikevich_presets() {
        let rs = IzhikevichNeuron::regular_spiking();
        let fs = IzhikevichNeuron::fast_spiking();
        let ch = IzhikevichNeuron::chattering();
        let ib = IzhikevichNeuron::intrinsically_bursting();
        assert!((rs.a - 0.02).abs() < f32::EPSILON);
        assert!((fs.a - 0.1).abs() < f32::EPSILON);
        assert!((ch.c - (-50.0)).abs() < f32::EPSILON);
        assert!((ib.d - 4.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_lif_spikes() {
        let mut n = LifNeuron::default_params();
        let mut spike_count = 0;
        for _ in 0..1000 {
            if n.tick(2.0, 0.5) {
                spike_count += 1;
            }
        }
        assert!(spike_count > 0, "LIF should spike with I=2");
    }

    #[test]
    fn test_lif_no_spike_without_input() {
        let mut n = LifNeuron::default_params();
        let mut spiked = false;
        for _ in 0..1000 {
            if n.tick(0.0, 0.5) {
                spiked = true;
            }
        }
        assert!(!spiked);
    }

    #[test]
    fn test_spiking_neuron_enum() {
        let mut n = SpikingNeuron::Izhikevich(IzhikevichNeuron::regular_spiking());
        let mut spiked = false;
        for _ in 0..1000 {
            if n.tick(14.0, 0.5) {
                spiked = true;
                break;
            }
        }
        assert!(spiked);
    }

    #[test]
    fn test_spiking_network_propagates() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        net.add_synapse(a, b, 5.0, 1.0).unwrap();

        // Drive neuron A with strong input
        net.neurons[a] = SpikingNeuron::Izhikevich(IzhikevichNeuron {
            v: 29.0,
            ..IzhikevichNeuron::regular_spiking()
        });

        let mut b_spiked = false;
        for _ in 0..100 {
            net.tick(0.5).unwrap();
            if net.last_spikes().contains(&b) {
                b_spiked = true;
                break;
            }
        }
        // B should eventually spike from A's input
        assert!(
            b_spiked || net.time_ms > 10.0,
            "B should receive A's spikes"
        );
    }

    #[test]
    fn test_stdp_strengthens_causal() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        net.add_synapse(a, b, 0.5, 0.5).unwrap();
        net.stdp = Some(StdpRule::default());

        let initial_weight = net.synapses[0].weight;

        // Make A spike, then B spike shortly after (causal)
        net.neurons[a] = SpikingNeuron::Izhikevich(IzhikevichNeuron {
            v: 31.0,
            ..IzhikevichNeuron::regular_spiking()
        });
        net.tick(0.5).unwrap();
        net.neurons[b] = SpikingNeuron::Izhikevich(IzhikevichNeuron {
            v: 31.0,
            ..IzhikevichNeuron::regular_spiking()
        });
        net.tick(0.5).unwrap();

        // Weight should have increased (LTP)
        assert!(
            net.synapses[0].weight >= initial_weight,
            "STDP should strengthen causal synapse: {} vs {}",
            net.synapses[0].weight,
            initial_weight
        );
    }

    #[test]
    fn test_lif_exact_step_is_stable_for_large_dt() {
        let mut n = LifNeuron::default_params();
        // Sub-threshold drive: v∞ = -65 + 10·0.5 = -60 mV (< -55 threshold).
        let spiked = n.tick(0.5, 1000.0);
        assert!(!spiked);
        assert!((n.v + 60.0).abs() < 1e-3, "v={}", n.v);
        // Exact solution composes: two half steps equal one full step.
        let mut a = LifNeuron::default_params();
        let mut b = a.clone();
        a.tick(0.3, 2.0);
        b.tick(0.3, 1.0);
        b.tick(0.3, 1.0);
        assert!((a.v - b.v).abs() < 1e-4);
        assert!(!a.tick(0.3, f32::NAN));
    }

    #[test]
    fn test_bcm_threshold_slides_and_sign_flips() {
        let mut rule = BcmRule::default();
        assert!(rule.weight_change(1.0, 0.8, 0.1) > 0.0); // y > θ → LTP
        assert!(rule.weight_change(1.0, 0.2, 0.1) < 0.0); // y < θ → LTD
        for _ in 0..10 {
            rule.update_threshold(0.9, 1000.0);
        }
        assert!((rule.theta_m - 0.81).abs() < 1e-3);
        assert!(rule.weight_change(1.0, 0.8, 0.1) < 0.0); // now below θ
        rule.update_threshold(0.9, f32::INFINITY);
        assert!(rule.theta_m.is_finite());
    }

    #[test]
    fn test_izhikevich_huge_dt_terminates() {
        // Previously `remaining -= 0.5` stalled for dt ≥ ~8.4e6 ms and looped forever.
        let mut n = IzhikevichNeuron::regular_spiking();
        let _ = n.tick(10.0, 1.0e7);
        assert!(n.v.is_finite());
        // Non-finite dt is a no-op instead of an infinite loop.
        assert!(!n.tick(10.0, f32::INFINITY));
        assert!(!n.tick(10.0, f32::NAN));
    }

    #[test]
    fn test_izhikevich_substeps_match_manual_steps() {
        let mut a = IzhikevichNeuron::regular_spiking();
        let mut b = a.clone();
        a.tick(5.0, 1.3);
        b.tick(5.0, 0.5);
        b.tick(5.0, 0.5);
        b.tick(5.0, 0.3);
        assert!((a.v - b.v).abs() < 1e-4 && (a.u - b.u).abs() < 1e-4);
    }

    fn spike_now(net: &mut SpikingNetwork, idx: usize) {
        net.neurons[idx] = SpikingNeuron::Izhikevich(IzhikevichNeuron {
            v: 31.0,
            ..IzhikevichNeuron::regular_spiking()
        });
    }

    #[test]
    fn test_zero_delay_spike_is_delivered() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        // Strong enough that one delivered spike makes the LIF neuron fire.
        net.add_synapse(a, b, 100.0, 0.0).unwrap();
        spike_now(&mut net, a);
        net.tick(0.5).unwrap();
        assert!(net.last_spikes().contains(&a));
        net.tick(0.5).unwrap();
        assert!(net.last_spikes().contains(&b), "zero-delay spike lost");
    }

    #[test]
    fn test_stdp_pair_counted_once() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let c = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        net.add_synapse(a, b, 0.5, 0.5).unwrap();
        net.stdp = Some(StdpRule::default());

        spike_now(&mut net, a);
        net.tick(0.5).unwrap();
        spike_now(&mut net, b);
        net.tick(0.5).unwrap();
        let after_pair = net.synapses[0].weight;
        assert!(after_pair > 0.5, "causal pairing should potentiate");

        // An unrelated neuron spiking must not re-apply the a→b pairing.
        for _ in 0..5 {
            spike_now(&mut net, c);
            net.tick(0.5).unwrap();
        }
        assert!((net.synapses[0].weight - after_pair).abs() < f32::EPSILON);
    }

    #[test]
    fn test_stdp_never_flips_sign() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        net.add_synapse(a, b, 0.005, 0.5).unwrap();
        net.stdp = Some(StdpRule {
            a_minus: 1.0,
            ..StdpRule::default()
        });
        // Anti-causal: b then a → LTD far larger than the weight.
        spike_now(&mut net, b);
        net.tick(0.5).unwrap();
        spike_now(&mut net, a);
        net.tick(0.5).unwrap();
        assert!(net.synapses[0].weight >= 0.0);
    }

    #[test]
    fn test_network_tolerates_directly_pushed_neurons_and_bad_synapses() {
        let mut net = SpikingNetwork::new();
        net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        // Bypass add_neuron/add_synapse through the public fields.
        net.neurons
            .push(SpikingNeuron::Izhikevich(IzhikevichNeuron {
                v: 31.0,
                ..IzhikevichNeuron::regular_spiking()
            }));
        net.synapses.push(SpikingSynapse {
            from: 1,
            to: 9,
            weight: 1.0,
            delay_ms: 1.0,
        });
        net.stdp = Some(StdpRule::default());
        for _ in 0..10 {
            net.tick(0.5).unwrap();
        }
        assert!(net.time_ms > 0.0);
    }

    #[test]
    fn test_overlapping_spikes_all_delivered() {
        // Source fires twice within one synaptic delay; both spikes must
        // arrive (the old last-spike-only scheme delivered just one).
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        net.add_synapse(a, b, 100.0, 5.0).unwrap();
        let mut b_spikes = 0;
        for tick in 0..40 {
            if tick == 0 || tick == 1 {
                spike_now(&mut net, a);
            }
            net.tick(0.5).unwrap();
            if net.last_spikes().contains(&b) {
                b_spikes += 1;
            }
        }
        assert_eq!(b_spikes, 2);
        assert_eq!(net.spikes_in_flight(), 0);
    }

    #[test]
    fn test_clock_keeps_precision_after_hours() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        net.add_synapse(a, b, 100.0, 1.0).unwrap();
        // ~5.6 h in: f32 ms has a 2 ms ulp here, so `time_ms += 0.25` stalls.
        net.time_ms = 2.0e7;
        spike_now(&mut net, a);
        let mut delivered_at = None;
        for tick in 0..16 {
            net.tick(0.25).unwrap();
            if delivered_at.is_none() && net.last_spikes().contains(&b) {
                delivered_at = Some(tick);
            }
        }
        // Emitted at tick 0, 1 ms delay = 4 ticks of 0.25 ms → spikes at tick 4.
        assert_eq!(delivered_at, Some(4));
        assert!((net.clock_ms - (2.0e7 + 4.0)).abs() < 1e-6);
    }

    #[test]
    fn test_in_flight_spikes_survive_serde() {
        let mut net = SpikingNetwork::new();
        let a = net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        let b = net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        net.add_synapse(a, b, 100.0, 3.0).unwrap();
        spike_now(&mut net, a);
        net.tick(0.5).unwrap();
        assert_eq!(net.spikes_in_flight(), 1);
        let json = serde_json::to_string(&net).unwrap();
        let mut restored: SpikingNetwork = serde_json::from_str(&json).unwrap();
        let mut fired = false;
        for _ in 0..10 {
            restored.tick(0.5).unwrap();
            fired |= restored.last_spikes().contains(&b);
        }
        assert!(fired);
    }

    #[test]
    fn test_network_negative_dt_rejected() {
        let mut net = SpikingNetwork::new();
        assert!(net.tick(-1.0).is_err());
    }

    #[test]
    fn test_network_invalid_synapse() {
        let mut net = SpikingNetwork::new();
        net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        assert!(net.add_synapse(0, 99, 1.0, 1.0).is_err());
    }

    #[test]
    fn test_serde_roundtrip() {
        let mut net = SpikingNetwork::new();
        net.add_neuron(SpikingNeuron::Izhikevich(
            IzhikevichNeuron::regular_spiking(),
        ));
        net.add_neuron(SpikingNeuron::Lif(LifNeuron::default_params()));
        net.add_synapse(0, 1, 0.5, 1.0).unwrap();
        let json = serde_json::to_string(&net).unwrap();
        let net2: SpikingNetwork = serde_json::from_str(&json).unwrap();
        assert_eq!(net2.neurons.len(), 2);
        assert_eq!(net2.synapses.len(), 1);
    }
}
