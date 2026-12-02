//! Integrated brain state — unified orchestration of all neuroscience subsystems.
//!
//! [`BrainState`] owns all six domain modules and applies cross-module
//! couplings in the correct causal order during each tick. Consumers who
//! want the full integrated system use this; those who need individual
//! modules can use them directly with [`crate::coupling`] functions.

use serde::{Deserialize, Serialize};

use crate::chronobiology::CircadianState;
use crate::circuit::Circuit;
use crate::coupling::{
    CouplingParams, apply_amygdala_hpa_coupling, apply_arousal_circuit_coupling,
    apply_circadian_hpa_coupling, apply_dmn_hpa_coupling, apply_nt_amygdala_coupling,
    apply_nt_basal_ganglia_coupling, apply_nt_cerebellum_coupling, apply_nt_hippocampus_coupling,
    apply_nt_pfc_coupling_with_maturation, apply_sleep_neurotransmitter_coupling,
    composite_arousal, composite_stress,
};
use crate::dmn::DmnState;
use crate::error::{MastishkError, validate_dt};
use crate::hpa::HpaState;
use crate::neurotransmitter::NeurotransmitterProfile;
use crate::pharmacology::{DrugProfile, PharmacologyState};
use crate::regions::{
    AccState, AmygdalaState, BasalGangliaState, CerebellumState, HippocampusState, InsulaState,
    LocusCoeruleusState, PfcState, RapheState, RewardCircuitState,
};
use crate::sleep::{SleepStage, SleepState};

/// Unified brain state combining all neuroscience subsystems with cross-module coupling.
///
/// Provides a single `tick(dt)` that advances all subsystems in the correct
/// causal order, applying biological couplings between them.
///
/// # Time Units
///
/// `tick` accepts `dt` in **seconds**. Internally converts to hours for
/// circadian and sleep subsystems.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct BrainState {
    /// Neurotransmitter dynamics (serotonin, dopamine, NE, GABA, glutamate, etc.).
    pub neurotransmitter: NeurotransmitterProfile,
    /// Neural circuit (populations + synapses).
    pub circuit: Circuit,
    /// Sleep architecture (stage, adenosine, debt).
    pub sleep: SleepState,
    /// HPA axis stress response (CRH → ACTH → cortisol).
    pub hpa: HpaState,
    /// Default mode network (DMN/TPN balance, rumination).
    pub dmn: DmnState,
    /// Circadian rhythms (SCN pacemaker, melatonin, cortisol CAR).
    pub circadian: CircadianState,
    /// Cross-module coupling parameters.
    pub coupling: CouplingParams,
    /// Receptor pharmacology (active drugs, receptor states).
    #[serde(default)]
    pub pharmacology: PharmacologyState,
    /// Prefrontal cortex (executive function, impulse control, working memory).
    #[serde(default)]
    pub pfc: PfcState,
    /// Amygdala (threat detection, fear conditioning, emotional salience).
    #[serde(default)]
    pub amygdala: AmygdalaState,
    /// Hippocampus (memory formation, context encoding, neurogenesis).
    #[serde(default)]
    pub hippocampus: HippocampusState,
    /// Basal ganglia (action selection, habits, reward prediction error).
    #[serde(default)]
    pub basal_ganglia: BasalGangliaState,
    /// Cerebellum (motor precision, timing, error correction).
    #[serde(default)]
    pub cerebellum: CerebellumState,
    /// VTA/Nucleus Accumbens reward circuit (incentive salience, wanting, craving).
    #[serde(default)]
    pub reward_circuit: RewardCircuitState,
    /// TD learning (Schultz 1997 — dopamine phasic RPE updates value estimates).
    #[serde(default)]
    pub td_learner: TdLearner,
    /// Opponent process (Solomon & Corbit 1974 — hedonic adaptation, tolerance).
    #[serde(default)]
    pub opponent_process: OpponentProcess,
    /// Anterior cingulate cortex (conflict monitoring, error detection, PFC recruitment).
    #[serde(default)]
    pub acc: AccState,
    /// Insula (interoceptive cortex: body awareness, disgust, empathy, pain).
    #[serde(default)]
    pub insula: InsulaState,
    /// Locus coeruleus — NE source with tonic/phasic modes.
    #[serde(default)]
    pub locus_coeruleus: LocusCoeruleusState,
    /// Raphe nuclei — serotonin source, autoreceptor feedback.
    #[serde(default)]
    pub raphe: RapheState,
    /// Sex hormone levels (slow-changing, modulate NT synthesis and region reactivity).
    #[serde(default)]
    pub hormones: SexHormoneState,
    /// Neuroinflammation state (microglia, cytokines, sickness behavior).
    #[serde(default)]
    pub inflammation: crate::inflammation::InflammationState,
    /// Gut-brain axis (enteric serotonin, vagal tone, microbiome).
    #[serde(default)]
    pub gut_brain: crate::gut_brain::GutBrainState,
    /// Autonomic nervous system (sympathetic/parasympathetic, HRV).
    #[serde(default)]
    pub autonomic: crate::autonomic::AutonomicState,
    /// Interoceptive inference state (predictive processing of body state).
    #[serde(default)]
    pub interoception: InteroceptiveState,
    /// EEG band power state (observable correlates).
    #[serde(default)]
    pub eeg: crate::eeg::EegState,
    /// Age profile (modulates PFC maturation, dopamine capacity, sleep depth).
    #[serde(default)]
    pub age: AgeProfile,
    /// Parameter modulations applied by the last tick (bookkeeping so each
    /// tick replaces, rather than compounds, the previous one).
    #[serde(default)]
    pub modulation: AppliedModulation,
}

/// Parameter modulations that [`BrainState::tick`] layers on top of the
/// neurotransmitter profile, recorded so the next tick can remove them exactly.
///
/// Without this, modifiers applied as `rate *= modifier` every tick compound
/// geometrically (serotonin synthesis collapsed to its clamp floor) and
/// offsets applied as `baseline -= x` every tick ratchet without recovering.
/// Values set directly on the profile (for example a character's dopamine
/// baseline) are preserved underneath. Opaque by design; it is serialized so
/// saved states resume exactly.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppliedModulation {
    /// Smoothed serotonin synthesis multiplier (raphe, gut, photoperiod,
    /// inflammation, estradiol), tracked toward its target over time.
    serotonin_synthesis_multiplier: f32,
    /// Ratio actually applied to `serotonin.synthesis_rate` after clamping.
    serotonin_synthesis_applied: f32,
    /// Offset actually applied to `dopamine.baseline` (inflammation).
    dopamine_baseline_offset: f32,
    /// Offset actually applied to `serotonin.baseline` by the synthesis
    /// multiplier (production shifts the steady state, not just refill speed).
    #[serde(default)]
    serotonin_baseline_offset: f32,
}

impl Default for AppliedModulation {
    fn default() -> Self {
        Self {
            serotonin_synthesis_multiplier: 1.0,
            serotonin_synthesis_applied: 1.0,
            dopamine_baseline_offset: 0.0,
            serotonin_baseline_offset: 0.0,
        }
    }
}

/// Maximum sub-steps one [`BrainState::tick`] call takes (about two weeks of
/// simulated time at the default 1 s step).
pub const MAX_SUBSTEPS: u64 = 1_209_600;

/// Bounds on the modulated serotonin synthesis rate (per second).
const SEROTONIN_SYNTHESIS_RANGE: (f32, f32) = (0.005, 0.1);
/// Smoothing rate (1/s) of the serotonin synthesis multiplier.
const SEROTONIN_MODULATION_RATE: f32 = 0.02;
/// Estradiol → serotonin synthesis gain: multiplier `1 + (E − 0.5)·gain`.
const ESTRADIOL_SEROTONIN_GAIN: f32 = 0.4;
/// Maximum fractional dopamine-baseline reduction from sickness behavior
/// (inflammation-induced anhedonia; Felger & Miller 2012).
const SICKNESS_DOPAMINE_REDUCTION: f32 = 0.3;

/// Cytokine → HPA stress input per second per unit cytokine: cytokines at
/// 0.3 hold CRH near 0.3 (moderate, sustained cortisol elevation).
const CYTOKINE_HPA_GAIN: f32 = 0.004;
/// Time constant (s) of microbiome-driven microglial dampening per unit
/// diversity.
const GUT_DAMPENING_TAU: f32 = 24.0 * 3600.0;

/// Scale a normalized level's odds `L/(1 − L)` by `factor`:
/// `factor·L / (factor·L + 1 − L)`. Monotonic, stays in `[0, 1]`, and
/// `scale_odds(L, 1.0) == L`.
#[inline]
fn scale_odds(level: f32, factor: f32) -> f32 {
    let l = level.clamp(0.0, 1.0);
    let f = factor.max(0.0);
    if f == 0.0 {
        // No production: the steady state is empty, even from saturation.
        return 0.0;
    }
    // f > 0, so the denominator is positive for every l in [0, 1].
    (f * l / (f * l + (1.0 - l))).clamp(0.0, 1.0)
}

/// Resting locus coeruleus tonic rate by sleep stage: LC firing slows in NREM
/// and nearly stops in REM (Aston-Jones & Bloom 1981).
#[inline]
fn lc_resting_tonic(stage: SleepStage) -> f32 {
    match stage {
        SleepStage::Wake => LocusCoeruleusState::WAKE_RESTING_TONIC,
        SleepStage::Nrem1 | SleepStage::Nrem2 => 0.15,
        SleepStage::Nrem3 => 0.1,
        SleepStage::Rem => 0.02,
    }
}

/// Sex hormone levels — slow-changing modulators of neurotransmitter dynamics
/// and brain region reactivity.
///
/// Estradiol enhances serotonin synthesis and reduces MAO-B activity (mood stabilization).
/// Testosterone modulates amygdala reactivity and risk-taking via androgen receptors.
/// Both are trait-like (change over weeks/months), set by consumer per character profile.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SexHormoneState {
    /// Estradiol level (0.0–1.0). Higher → enhanced serotonin synthesis, mood stability.
    pub estradiol: f32,
    /// Testosterone level (0.0–1.0). Higher → increased amygdala reactivity, risk-taking.
    pub testosterone: f32,
}

impl Default for SexHormoneState {
    fn default() -> Self {
        Self {
            estradiol: 0.5,
            testosterone: 0.5,
        }
    }
}

/// Interoceptive inference state — predictive processing of body state (Seth 2013).
///
/// The brain predicts body state; mismatch (prediction error) contributes to
/// anxiety and panic. Higher interoceptive accuracy means better body-state sensing.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InteroceptiveState {
    /// Brain's prediction of body state (0.0–1.0).
    pub body_prediction: f32,
    /// Prediction error (0.0–1.0). Mismatch between prediction and actual.
    pub prediction_error: f32,
    /// Interoceptive accuracy (0.0–1.0). Trait-like body-sensing ability.
    pub interoceptive_accuracy: f32,
}

impl Default for InteroceptiveState {
    fn default() -> Self {
        Self {
            body_prediction: 0.5,
            prediction_error: 0.0,
            interoceptive_accuracy: 0.5,
        }
    }
}

impl InteroceptiveState {
    /// Update prediction error from actual body state (autonomic balance).
    #[inline]
    pub fn update_from_autonomic(&mut self, autonomic_balance: f32, dt: f32) {
        let actual = autonomic_balance;
        let raw_error = (self.body_prediction - actual).abs() * self.interoceptive_accuracy;
        let alpha = 1.0 - (-0.2 * dt).exp();
        self.prediction_error += (raw_error - self.prediction_error) * alpha;
        self.prediction_error = self.prediction_error.clamp(0.0, 1.0);
        // Slowly update prediction toward actual (learning)
        let learn_alpha = 1.0 - (-0.05 * dt).exp();
        self.body_prediction += (actual - self.body_prediction) * learn_alpha;
    }

    /// Anxiety contribution from interoceptive prediction error (0.0–1.0).
    #[inline]
    #[must_use]
    pub fn anxiety_contribution(&self) -> f32 {
        (self.prediction_error * 1.5).clamp(0.0, 1.0)
    }
}

/// Age-related parameter modifiers for neurobiological development and decline.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgeProfile {
    /// Age in years.
    pub age_years: f32,
}

impl Default for AgeProfile {
    fn default() -> Self {
        Self { age_years: 30.0 }
    }
}

impl AgeProfile {
    /// PFC maturation factor (0.0–1.0). Executive function peaks ~25 years.
    #[inline]
    #[must_use]
    pub fn pfc_maturation(&self) -> f32 {
        let rising = 1.0 / (1.0 + (-0.3 * (self.age_years - 18.0)).exp());
        let decline = if self.age_years > 60.0 {
            1.0 - (self.age_years - 60.0) * 0.005
        } else {
            1.0
        };
        (rising * decline).clamp(0.0, 1.0)
    }

    /// Dopaminergic capacity (0.0–1.0). ~10% decline per decade after 40.
    #[inline]
    #[must_use]
    pub fn dopamine_capacity(&self) -> f32 {
        if self.age_years <= 40.0 {
            1.0
        } else {
            (1.0 - 0.01 * (self.age_years - 40.0)).clamp(0.5, 1.0)
        }
    }

    /// Deep sleep capacity (0.0–1.0). NREM3 decreases with age from ~20.
    #[inline]
    #[must_use]
    pub fn deep_sleep_capacity(&self) -> f32 {
        (1.0 - 0.008 * (self.age_years - 20.0).max(0.0)).clamp(0.3, 1.0)
    }
}

/// Temporal Difference (TD) learner — uses dopamine phasic RPE to update value estimates.
///
/// Implements Schultz (1997): dopamine phasic bursts carry reward prediction error,
/// which updates cached value estimates for states/actions.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TdLearner {
    /// Current state value estimate (0.0–1.0).
    pub value_estimate: f32,
    /// Learning rate (0.0–1.0). How fast values update from RPE.
    pub learning_rate: f32,
    /// Discount factor (0.0–1.0). Weight of future rewards.
    pub discount: f32,
}

impl Default for TdLearner {
    fn default() -> Self {
        Self {
            value_estimate: 0.3,
            learning_rate: 0.1,
            discount: 0.95,
        }
    }
}

impl TdLearner {
    /// Update the value estimate by `learning_rate × rpe`.
    ///
    /// [`BrainState::tick`] passes the phasic dopamine delivered during the
    /// step (the part of the burst its decay consumed), so a burst of
    /// magnitude `m` moves the estimate by `learning_rate × m` in total
    /// regardless of tick rate. Calling this every tick with the raw
    /// `dopamine_phasic` level instead would scale learning with frame rate.
    #[inline]
    pub fn update(&mut self, dopamine_phasic: f32) {
        self.value_estimate += self.learning_rate * dopamine_phasic;
        self.value_estimate = self.value_estimate.clamp(0.0, 1.0);
        tracing::trace!(
            value = self.value_estimate,
            rpe = dopamine_phasic,
            "TD update"
        );
    }

    /// Compute TD error from actual reward vs expected.
    #[inline]
    #[must_use]
    pub fn td_error(&self, reward: f32, next_value: f32) -> f32 {
        (reward + self.discount * next_value - self.value_estimate).clamp(-1.0, 1.0)
    }
}

/// Opponent process dynamics for hedonic adaptation (Solomon & Corbit 1974).
///
/// Initial pleasure (a-process) triggers opposing b-process (dysphoria).
/// With repeated exposure, b-process strengthens → tolerance + withdrawal.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OpponentProcess {
    /// A-process (pleasure/hedonic response, 0.0–1.0). Fast onset, fast decay.
    pub a_process: f32,
    /// B-process (opponent/dysphoria, 0.0–1.0). Slow onset, slow decay. Grows with repetition.
    pub b_process: f32,
    /// B-process strength (0.0–1.0). Increases with repeated activation (tolerance/addiction).
    pub b_strength: f32,
}

impl Default for OpponentProcess {
    fn default() -> Self {
        Self {
            a_process: 0.0,
            b_process: 0.0,
            b_strength: 0.1,
        }
    }
}

impl OpponentProcess {
    /// Tick opponent process dynamics.
    #[inline]
    pub fn tick(&mut self, dt: f32) {
        // A-process decays fast
        self.a_process *= (-dt / 0.5).exp(); // τ = 0.5 s (half-life ≈ 0.35 s)
        // B-process decays slowly
        self.b_process *= (-dt / 5.0).exp(); // τ = 5 s (half-life ≈ 3.5 s)
    }

    /// Trigger a hedonic event (reward/pleasure).
    #[inline]
    pub fn trigger(&mut self, magnitude: f32) {
        self.a_process = (self.a_process + magnitude).min(1.0);
        // B-process kicks in proportional to strength
        self.b_process = (self.b_process + magnitude * self.b_strength).min(1.0);
        // Repeated activation strengthens b-process (tolerance)
        self.b_strength = (self.b_strength + magnitude * 0.01).min(1.0);
    }

    /// Net hedonic value: a-process minus b-process.
    #[inline]
    #[must_use]
    pub fn net_hedonic(&self) -> f32 {
        (self.a_process - self.b_process).clamp(-1.0, 1.0)
    }
}

impl BrainState {
    /// Advance all subsystems by `dt` seconds, applying cross-module couplings.
    ///
    /// # Tick Order (causal flow)
    ///
    /// Remove last tick's modulations → Circadian → HPA/NT couplings →
    /// Source nuclei (LC, raphe) → Pharmacology → Modulation → NT tick →
    /// Hormones → Regions (amygdala→hippocampus→PFC) → HPA stress inputs →
    /// Inflammation → Gut-brain → Basal ganglia → Cerebellum → Region ticks →
    /// TD learning → Autonomic → Interoception → Circuit → Sleep → EEG
    ///
    /// Drug effects and parameter modulations are recomputed every tick and
    /// replace the previous tick's, so results do not depend on tick rate.
    ///
    /// A `dt` longer than [`CouplingParams::max_step_seconds`] (default 1 s)
    /// is split into equal sub-steps, so a 60 s tick costs about 60 fine
    /// ticks. Sub-steps are capped at [`MAX_SUBSTEPS`] per call; beyond that
    /// the step size grows instead.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt` is NaN or infinite.
    #[inline]
    pub fn tick(&mut self, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        let max_step = self.coupling.max_step_seconds;
        if max_step.is_finite() && max_step > 0.0 && dt > max_step {
            // Float-to-int `as` saturates; the cap bounds work for huge dt.
            let steps = ((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS);
            let step = dt / steps as f32;
            tracing::trace!(dt, steps, step, "brain state sub-stepping");
            for _ in 0..steps {
                self.step(step)?;
            }
            Ok(())
        } else {
            self.step(dt)
        }
    }

    /// One integration step of `dt` seconds (already validated).
    #[inline]
    fn step(&mut self, dt: f32) -> Result<(), MastishkError> {
        let dt_hours = dt / 3600.0;

        tracing::trace!(dt, dt_hours, "brain state tick");

        // 0. Remove last tick's modulations (reverse order of application) so
        //    every coupling below sees the underlying parameters.
        self.remove_modulation();
        self.pharmacology.remove_effects(&mut self.neurotransmitter);

        // 1. Circadian clock (master pacemaker)
        self.circadian.tick(dt_hours)?;

        // 2. Circadian → HPA (cortisol baseline from CAR)
        apply_circadian_hpa_coupling(
            &self.circadian,
            &mut self.hpa,
            self.coupling.circadian_hpa_smoothing,
            dt,
        )?;

        // 3. Sleep → neurotransmitter (stage-driven baselines)
        apply_sleep_neurotransmitter_coupling(
            self.sleep.stage,
            &mut self.neurotransmitter,
            self.coupling.sleep_nt_smoothing,
            dt,
        )?;

        // 4. Source nuclei: the LC (gated by sleep stage) sets the NE baseline;
        //    the raphe autoreceptor tracks 5-HT. Before pharmacology, so drug
        //    effects on NE layer on top instead of being overwritten.
        self.locus_coeruleus
            .tick_toward(lc_resting_tonic(self.sleep.stage), dt)?;
        self.neurotransmitter.norepinephrine.baseline =
            self.locus_coeruleus.ne_output().clamp(0.02, 0.9);
        self.raphe.tick_with_autoreceptor(
            self.neurotransmitter.serotonin.level,
            self.pharmacology.receptors.ht1a.availability,
            dt,
        )?;

        // 5. Pharmacology (drug PK, receptor adaptation, NT effects)
        self.pharmacology.tick(dt, &mut self.neurotransmitter)?;

        // 6. Brain-level parameter modulation (serotonin synthesis, sickness → DA)
        self.apply_modulation(dt);

        // 7. Neurotransmitter tick. The phasic DA consumed by decay this step
        //    is the RPE delivered to TD learning (integrates to the burst size).
        let phasic_before = self.neurotransmitter.dopamine_phasic;
        self.neurotransmitter.tick_all(dt)?;
        let rpe_delivered = phasic_before - self.neurotransmitter.dopamine_phasic;

        // 7.5 Testosterone → amygdala activation boost (risk-taking, reactivity)
        {
            let alpha = 1.0 - (-0.01 * dt).exp();
            let testosterone_boost = (self.hormones.testosterone - 0.5) * 0.05;
            self.amygdala.activation =
                (self.amygdala.activation + testosterone_boost * alpha).clamp(0.0, 1.0);
        }

        // 8. NT → Amygdala coupling (sensory region first)
        apply_nt_amygdala_coupling(
            &self.neurotransmitter,
            &mut self.amygdala,
            &self.pfc,
            &self.coupling.region,
            dt,
        )?;

        // 9. NT → Hippocampus coupling (context)
        apply_nt_hippocampus_coupling(
            &self.neurotransmitter,
            &mut self.hippocampus,
            &self.amygdala,
            &self.sleep,
            &self.coupling.region,
            dt,
        )?;

        // 10. NT → PFC coupling (executive, reads amygdala; age scales WM target)
        apply_nt_pfc_coupling_with_maturation(
            &self.neurotransmitter,
            &mut self.pfc,
            &self.hpa,
            &self.sleep,
            &self.amygdala,
            self.age.pfc_maturation(),
            dt,
        )?;

        // 11. Amygdala → HPA coupling (threat → stress)
        apply_amygdala_hpa_coupling(
            &self.amygdala,
            &mut self.hpa,
            self.coupling.region.amygdala_hpa_gain,
            dt,
        )?;

        // 12. DMN → HPA (rumination as chronic stressor)
        apply_dmn_hpa_coupling(&self.dmn, &mut self.hpa, &self.coupling, dt)?;

        // 12.5 Inflammation → HPA (cytokines as a sustained stressor; IL-6
        //      activates the HPA axis). Scaled for hours-long cytokine elevation.
        if self.inflammation.cytokine_level > 0.1 {
            self.hpa
                .stress(self.inflammation.cytokine_level * CYTOKINE_HPA_GAIN * dt);
        }

        // 13. HPA tick
        self.hpa.tick(dt)?;

        // 14. Gut-brain → inflammation: a diverse microbiome speeds microglial
        //     return to the surveillant state (diversity 0.6 → ~9 h vs 12 h).
        {
            use crate::inflammation::RESTING_ACTIVATION;
            let rate = self.gut_brain.microbiome_diversity.max(0.0) / GUT_DAMPENING_TAU;
            let mg = &mut self.inflammation.microglial_activation;
            *mg = RESTING_ACTIVATION + (*mg - RESTING_ACTIVATION) * (-rate * dt).exp();
        }

        // 15. Inflammation and gut-brain ticks (their NT effects are applied
        //     in step 6 of the next tick)
        self.inflammation.tick(dt)?;
        self.gut_brain.tick(dt)?;

        // 16. NT → Basal Ganglia coupling
        apply_nt_basal_ganglia_coupling(
            &self.neurotransmitter,
            &mut self.basal_ganglia,
            &self.pfc,
            &self.hippocampus,
            &self.coupling.region,
            dt,
        )?;

        // 17. NT → Cerebellum coupling
        apply_nt_cerebellum_coupling(
            &self.neurotransmitter,
            &mut self.cerebellum,
            &self.sleep,
            dt,
        )?;

        // 18. Region ticks
        self.amygdala.tick(dt)?;
        self.hippocampus.tick(dt)?;
        self.pfc.tick(dt)?;
        self.basal_ganglia.tick(dt)?;
        self.cerebellum.tick(dt)?;
        self.reward_circuit.tick(dt)?;
        self.dmn.tick(dt)?;

        // TD learning: phasic DA RPE delivered this step updates value estimates
        self.td_learner.update(rpe_delivered);
        // Opponent process: hedonic adaptation dynamics
        self.opponent_process.tick(dt);

        self.acc.tick(dt)?;
        // Insula integrates body signals
        self.insula.update_from_body(
            self.autonomic.sympathetic,
            self.inflammation.sickness_behavior,
            dt,
        );
        self.insula.tick(dt)?;

        // 19. Autonomic coupling (driven by NE, cortisol, amygdala, vagal tone)
        {
            let alpha = 1.0 - (-0.1 * dt).exp();
            // NE + cortisol → sympathetic
            let sym_drive = self.neurotransmitter.norepinephrine.level * 0.3
                + self.hpa.cortisol * 0.2
                + self.amygdala.threat_response() * 0.25;
            self.autonomic.sympathetic = (self.autonomic.sympathetic + sym_drive * alpha).min(1.0);
            // Vagal tone → parasympathetic
            let para_drive = self.gut_brain.vagal_tone * 0.3;
            self.autonomic.parasympathetic =
                (self.autonomic.parasympathetic + para_drive * alpha).min(1.0);
        }

        // 20. Autonomic tick
        self.autonomic.tick(dt)?;

        // 21. Interoceptive coupling (PE from autonomic vs prediction)
        self.interoception
            .update_from_autonomic(self.autonomic.balance(), dt);

        // 22. Arousal → circuit coupling
        apply_arousal_circuit_coupling(
            &self.neurotransmitter,
            &mut self.circuit,
            &self.coupling.circuit_gain,
            self.pharmacology.gaba_pam_multiplier(),
            dt,
        )?;

        // 23. Sleep adenosine dynamics
        self.sleep.tick_adenosine(dt_hours)?;
        self.sleep.tick_stage_transitions(dt_hours);

        // 24. EEG target computation + smooth transition
        {
            use crate::eeg::EegState;
            let target = match self.sleep.stage {
                SleepStage::Nrem3 => EegState {
                    delta: 0.8,
                    theta: 0.1,
                    alpha: 0.02,
                    beta: 0.02,
                    gamma: 0.01,
                },
                SleepStage::Nrem2 => EegState {
                    delta: 0.4,
                    theta: 0.3,
                    alpha: 0.1,
                    beta: 0.05,
                    gamma: 0.02,
                },
                SleepStage::Nrem1 => EegState {
                    delta: 0.2,
                    theta: 0.4,
                    alpha: 0.2,
                    beta: 0.1,
                    gamma: 0.05,
                },
                SleepStage::Rem => EegState {
                    delta: 0.1,
                    theta: 0.3,
                    alpha: 0.1,
                    beta: 0.3,
                    gamma: 0.2,
                },
                SleepStage::Wake => {
                    let focus = self.pfc.executive_control;
                    let meditation = self.dmn.meditation_depth;
                    EegState {
                        delta: 0.05,
                        theta: 0.1 + meditation * 0.3,
                        alpha: 0.4 * (1.0 - focus) + meditation * 0.2,
                        beta: 0.3 * focus + 0.1,
                        gamma: 0.1 + self.amygdala.activation * 0.2,
                    }
                }
            };
            self.eeg.tick_toward(&target, dt)?;
        }

        Ok(())
    }

    /// Undo [`Self::apply_modulation`] from the previous tick.
    #[inline]
    fn remove_modulation(&mut self) {
        let m = &mut self.modulation;
        let nt = &mut self.neurotransmitter;
        if m.serotonin_synthesis_applied > 0.0 && m.serotonin_synthesis_applied != 1.0 {
            nt.serotonin.synthesis_rate /= m.serotonin_synthesis_applied;
        }
        m.serotonin_synthesis_applied = 1.0;
        if m.dopamine_baseline_offset != 0.0 {
            nt.dopamine.baseline =
                (nt.dopamine.baseline - m.dopamine_baseline_offset).clamp(0.0, 1.0);
        }
        m.dopamine_baseline_offset = 0.0;
        if m.serotonin_baseline_offset != 0.0 {
            nt.serotonin.baseline =
                (nt.serotonin.baseline - m.serotonin_baseline_offset).clamp(0.0, 1.0);
        }
        m.serotonin_baseline_offset = 0.0;
    }

    /// Layer brain-level modulation onto the profile and record what was applied.
    ///
    /// Serotonin synthesis is scaled by one smoothed multiplier combining raphe
    /// autoreceptor feedback, gut serotonin, photoperiod (Lambert 2002),
    /// IDO tryptophan depletion, and estradiol. Sickness behavior lowers the
    /// dopamine baseline proportionally.
    #[inline]
    fn apply_modulation(&mut self, dt: f32) {
        let target = self.raphe.serotonin_synthesis_modifier()
            * self.gut_brain.central_serotonin_modifier()
            * self.circadian.serotonin_photoperiod_modifier()
            * (1.0 - self.inflammation.tryptophan_depletion())
            * (1.0 + (self.hormones.estradiol - 0.5) * ESTRADIOL_SEROTONIN_GAIN);
        let m = &mut self.modulation;
        let alpha = 1.0 - (-SEROTONIN_MODULATION_RATE * dt).exp();
        m.serotonin_synthesis_multiplier +=
            (target.max(0.0) - m.serotonin_synthesis_multiplier) * alpha;

        let serotonin = &mut self.neurotransmitter.serotonin;
        let underlying = serotonin.synthesis_rate;
        if underlying > 0.0 {
            let (lo, hi) = SEROTONIN_SYNTHESIS_RANGE;
            let modulated = (underlying * m.serotonin_synthesis_multiplier).clamp(lo, hi);
            m.serotonin_synthesis_applied = modulated / underlying;
            serotonin.synthesis_rate = modulated;
        }
        // Production also moves the steady state. Levels relax to `baseline`,
        // so scale production in odds space — c ∝ production / clearance with
        // readout L = c/(c + K) — the same mapping reuptake blockade uses.
        let underlying = serotonin.baseline;
        let shifted = scale_odds(underlying, m.serotonin_synthesis_multiplier);
        m.serotonin_baseline_offset = shifted - underlying;
        serotonin.baseline = shifted;

        let dopamine = &mut self.neurotransmitter.dopamine;
        let sickness = self.inflammation.sickness_behavior.clamp(0.0, 1.0);
        let underlying = dopamine.baseline;
        let reduced = (underlying * (1.0 - SICKNESS_DOPAMINE_REDUCTION * sickness)).clamp(0.0, 1.0);
        m.dopamine_baseline_offset = reduced - underlying;
        dopamine.baseline = reduced;
    }

    /// Wake up: ends sleep and anchors the cortisol awakening response to now.
    ///
    /// Equivalent to `sleep.wake_up()` followed by `circadian.signal_wake()`.
    /// Calling only `sleep.wake_up()` leaves the CAR at the last signalled
    /// wake time (07:00 by default).
    pub fn wake_up(&mut self) {
        if self.sleep.is_asleep() {
            self.sleep.wake_up();
            self.circadian.signal_wake();
        }
    }

    /// Fall asleep (Wake → NREM1). Same as `sleep.fall_asleep()`.
    pub fn fall_asleep(&mut self) {
        self.sleep.fall_asleep();
    }

    /// Administer a drug at the given normalized dose (0.0–1.0).
    pub fn administer_drug(&mut self, profile: DrugProfile, dose: f32) {
        self.pharmacology.administer(profile, dose);
    }

    /// Composite arousal level (0.0–1.0) combining neurotransmitter, circadian,
    /// and sleep contributions.
    #[inline]
    #[must_use]
    pub fn arousal(&self) -> f32 {
        composite_arousal(&self.neurotransmitter, &self.circadian, &self.sleep)
    }

    /// Composite stress level (0.0–1.0) combining HPA cortisol, DMN rumination,
    /// and sleep debt.
    #[inline]
    #[must_use]
    pub fn stress(&self) -> f32 {
        composite_stress(&self.hpa, &self.dmn, &self.sleep)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::circuit::NeuralPopulation;
    use crate::sleep::SleepStage;

    fn brain_with_circuit() -> BrainState {
        let mut brain = BrainState::default();
        let a = brain
            .circuit
            .add_population(NeuralPopulation::new("excitatory", 0.5, 0.1, true));
        let b = brain
            .circuit
            .add_population(NeuralPopulation::new("inhibitory", 0.2, 0.2, false));
        brain.circuit.add_synapse(a, b, 0.5).unwrap();
        brain.circuit.add_synapse(b, a, -0.3).unwrap();
        brain
    }

    #[test]
    fn test_default_creates_valid_state() {
        let brain = BrainState::default();
        assert!((0.0..=1.0).contains(&brain.arousal()));
        assert!((0.0..=1.0).contains(&brain.stress()));
    }

    #[test]
    fn test_tick_no_panic() {
        let mut brain = brain_with_circuit();
        brain.tick(1.0).unwrap();
        brain.tick(0.016).unwrap(); // ~60fps
        brain.tick(60.0).unwrap(); // 1 minute
    }

    #[test]
    fn test_tick_negative_dt_rejected() {
        let mut brain = BrainState::default();
        assert!(brain.tick(-1.0).is_err());
    }

    #[test]
    fn test_tick_zero_dt() {
        let mut brain = brain_with_circuit();
        brain.tick(0.0).unwrap(); // should be a no-op, no panic
    }

    #[test]
    fn test_serde_roundtrip() {
        let brain = brain_with_circuit();
        let json = serde_json::to_string(&brain).unwrap();
        let brain2: BrainState = serde_json::from_str(&json).unwrap();
        assert!(
            (brain2.neurotransmitter.serotonin.level - brain.neurotransmitter.serotonin.level)
                .abs()
                < f32::EPSILON
        );
        assert_eq!(brain2.circuit.populations.len(), 2);
    }

    #[test]
    fn test_circadian_drives_hpa_baseline() {
        let mut brain = BrainState::default();
        // Set to morning (high circadian cortisol)
        brain.circadian.phase_hours = 8.0;
        let initial_baseline = brain.hpa.cortisol_baseline;

        // Tick for a while
        for _ in 0..100 {
            brain.tick(1.0).unwrap();
        }
        // HPA baseline should have moved toward circadian cortisol
        let distance_now = (brain.hpa.cortisol_baseline - brain.circadian.cortisol_circadian).abs();
        let distance_initial = (initial_baseline - brain.circadian.cortisol_circadian).abs();
        assert!(distance_now < distance_initial);
    }

    #[test]
    fn test_sleep_rem_drives_ach_baseline() {
        let mut brain = BrainState::default();
        brain.sleep.stage = SleepStage::Rem;

        for _ in 0..100 {
            brain.tick(1.0).unwrap();
        }
        // ACh baseline should have risen toward 0.9 (REM target)
        assert!(brain.neurotransmitter.acetylcholine.baseline > 0.6);
        // Serotonin should have dropped toward 0.05
        assert!(brain.neurotransmitter.serotonin.baseline < 0.3);
    }

    #[test]
    fn test_rumination_drives_cortisol() {
        let mut brain = BrainState::default();
        brain.dmn.rumination = 0.8; // high rumination
        let initial_cortisol = brain.hpa.cortisol;

        for _ in 0..50 {
            brain.tick(1.0).unwrap();
        }
        assert!(brain.hpa.cortisol > initial_cortisol);
    }

    #[test]
    fn test_full_day_cycle() {
        let mut brain = brain_with_circuit();
        brain.circadian.phase_hours = 0.0; // start at midnight

        // Simulate 24 hours in 1-minute steps
        for _ in 0..1440 {
            brain.tick(60.0).unwrap();
        }
        // Phase should be back near 0 (midnight)
        assert!(brain.circadian.phase_hours < 1.0 || brain.circadian.phase_hours > 23.0);
        // System should still be in valid state
        assert!((0.0..=1.0).contains(&brain.arousal()));
        assert!((0.0..=1.0).contains(&brain.stress()));
    }

    #[test]
    fn test_arousal_drops_during_sleep() {
        let mut brain = BrainState::default();
        let awake_arousal = brain.arousal();

        brain.sleep.stage = SleepStage::Nrem3;
        let asleep_arousal = brain.arousal();

        assert!(asleep_arousal < awake_arousal);
    }

    fn run(brain: &mut BrainState, dt: f32, secs: f32) {
        let steps = (secs / dt).round() as usize;
        for _ in 0..steps {
            brain.tick(dt).unwrap();
        }
    }

    #[test]
    fn test_outputs_independent_of_tick_rate() {
        let scenario = |dt: f32| {
            let mut b = brain_with_circuit();
            b.dmn.rumination = 0.5;
            b.inflammation.infect(0.5);
            b.amygdala.perceive_threat(0.8);
            b.administer_drug(DrugProfile::stimulant_methylphenidate(), 0.5);
            run(&mut b, dt, 1800.0);
            crate::bridge::brain_mood_modifiers(&b)
        };
        let fine = serde_json::to_value(scenario(0.1)).unwrap();
        for dt in [1.0_f32, 60.0, 600.0] {
            let coarse = serde_json::to_value(scenario(dt)).unwrap();
            for (key, v) in fine.as_object().unwrap() {
                if let (Some(a), Some(b)) = (v.as_f64(), coarse[key].as_f64()) {
                    assert!((a - b).abs() < 0.05, "{key}: dt=0.1 → {a}, dt={dt} → {b}");
                }
            }
        }
    }

    #[test]
    fn test_serotonin_synthesis_does_not_collapse() {
        let mut brain = BrainState::default();
        run(&mut brain, 60.0, 86_400.0);
        let rate = brain.neurotransmitter.serotonin.synthesis_rate;
        assert!(rate > 0.01 && rate < 0.03, "synthesis rate {rate}");
    }

    #[test]
    fn test_stimulant_washout_restores_dopamine() {
        let mut brain = BrainState::default();
        let before = brain.neurotransmitter.dopamine.baseline;
        brain.administer_drug(DrugProfile::stimulant_amphetamine(), 0.5);
        run(&mut brain, 60.0, 2.0 * 3600.0);
        assert!(brain.neurotransmitter.dopamine.baseline > before + 0.1);
        // Washout spans weeks; coarse steps are plenty for slow receptor recovery.
        brain.coupling.max_step_seconds = 600.0;
        run(&mut brain, 600.0, 30.0 * 86_400.0);
        assert!(brain.pharmacology.active_drugs.is_empty());
        assert!(
            (brain.neurotransmitter.dopamine.baseline - before).abs() < 0.02,
            "baseline {} vs {before}",
            brain.neurotransmitter.dopamine.baseline
        );
    }

    #[test]
    fn test_consumer_baseline_preserved() {
        let mut brain = BrainState::default();
        brain.neurotransmitter.dopamine.baseline = 0.65; // character trait
        brain.inflammation.infect(0.6);
        run(&mut brain, 60.0, 6.0 * 3600.0);
        assert!(brain.neurotransmitter.dopamine.baseline < 0.65); // sickness lowers it
        brain.inflammation = crate::inflammation::InflammationState::default();
        brain.inflammation.sickness_behavior = 0.0;
        brain.inflammation.neuroinflammation = 0.0;
        run(&mut brain, 1.0, 600.0);
        assert!(
            (brain.neurotransmitter.dopamine.baseline - 0.65).abs() < 0.01,
            "trait baseline lost: {}",
            brain.neurotransmitter.dopamine.baseline
        );
    }

    #[test]
    fn test_td_update_per_burst_independent_of_tick_rate() {
        for dt in [0.016_f32, 0.25, 1.0] {
            let mut brain = BrainState::default();
            let v0 = brain.td_learner.value_estimate;
            brain.neurotransmitter.fire_dopamine_burst(0.5);
            run(&mut brain, dt, 10.0);
            let dv = brain.td_learner.value_estimate - v0;
            let expected = brain.td_learner.learning_rate * 0.5;
            assert!((dv - expected).abs() < 1e-3, "dt={dt}: Δv={dv}");
        }
    }

    #[test]
    fn test_rem_silences_norepinephrine() {
        let mut brain = BrainState::default();
        brain.sleep.stage = SleepStage::Rem;
        brain.sleep.cycles_completed = 3;
        run(&mut brain, 1.0, 120.0);
        assert!(
            brain.neurotransmitter.norepinephrine.baseline < 0.1,
            "NE baseline in REM {}",
            brain.neurotransmitter.norepinephrine.baseline
        );
    }

    #[test]
    fn test_wake_up_anchors_car() {
        let mut brain = BrainState::default();
        brain.circadian.phase_hours = 5.25;
        brain.fall_asleep();
        brain.wake_up();
        assert!(!brain.sleep.is_asleep());
        assert!((brain.circadian.last_wake_phase - 5.25).abs() < f32::EPSILON);
    }

    #[test]
    fn test_substepping_can_be_disabled() {
        let mut stepped = BrainState::default();
        let mut single = BrainState::default();
        single.coupling.max_step_seconds = 0.0;
        stepped.amygdala.perceive_threat(0.9);
        single.amygdala.perceive_threat(0.9);
        stepped.tick(60.0).unwrap();
        single.tick(60.0).unwrap();
        let mut manual = BrainState::default();
        manual.amygdala.perceive_threat(0.9);
        run(&mut manual, 1.0, 60.0);
        assert!((stepped.autonomic.sympathetic - manual.autonomic.sympathetic).abs() < 1e-5);
        assert!((single.autonomic.sympathetic - manual.autonomic.sympathetic).abs() > 1e-3);
    }

    #[test]
    fn test_loads_state_saved_before_modulation_field() {
        let brain = BrainState::default();
        let mut json = serde_json::to_value(&brain).unwrap();
        json.as_object_mut().unwrap().remove("modulation");
        let coupling = json["coupling"].as_object_mut().unwrap();
        coupling.remove("max_step_seconds");
        let mut loaded: BrainState = serde_json::from_value(json).unwrap();
        assert!((loaded.coupling.max_step_seconds - 1.0).abs() < f32::EPSILON);
        loaded.tick(1.0).unwrap();
    }

    #[test]
    fn test_non_finite_dt_rejected_without_side_effects() {
        let mut brain = BrainState::default();
        let before = serde_json::to_string(&brain).unwrap();
        assert!(matches!(
            brain.tick(f32::NAN),
            Err(MastishkError::NonFiniteTimeDelta(_))
        ));
        assert!(brain.tick(f32::INFINITY).is_err());
        assert_eq!(serde_json::to_string(&brain).unwrap(), before);
    }

    #[test]
    fn test_scale_odds() {
        assert!((scale_odds(0.5, 1.0) - 0.5).abs() < 1e-6);
        assert!((scale_odds(0.5, 3.0) - 0.75).abs() < 1e-6);
        assert!(scale_odds(0.8, 0.5) < 0.8);
        assert!((scale_odds(1.0, 0.0) - 0.0).abs() < 1e-6);
        assert!((scale_odds(0.0, 10.0) - 0.0).abs() < 1e-6);
    }

    #[test]
    fn test_synthesis_modifiers_move_steady_state() {
        let level_after_day = |setup: &dyn Fn(&mut BrainState)| {
            let mut b = BrainState::default();
            setup(&mut b);
            b.coupling.max_step_seconds = 10.0;
            run(&mut b, 60.0, 86_400.0);
            b.neurotransmitter.serotonin.level
        };
        let normal = level_after_day(&|_| {});
        let winter = level_after_day(&|b| b.circadian.set_photoperiod(8.0));
        let estrogen = level_after_day(&|b| b.hormones.estradiol = 0.9);
        assert!(winter < normal - 0.02, "winter {winter} vs {normal}");
        assert!(estrogen > normal + 0.02, "estradiol {estrogen} vs {normal}");
    }

    #[test]
    fn test_ssri_therapeutic_lag() {
        // Daily SSRI: 5-HT1A autoreceptors desensitize over ~2 weeks, so
        // waking serotonin keeps rising after the first days (Blier 1994).
        let mut b = BrainState::default();
        b.coupling.max_step_seconds = 60.0;
        let mut daily = Vec::new();
        for _ in 0..21 {
            b.administer_drug(DrugProfile::ssri_sertraline(), 0.6);
            run(&mut b, 600.0, 86_400.0);
            daily.push((
                b.neurotransmitter.serotonin.level,
                b.pharmacology.receptors.ht1a.availability,
            ));
        }
        let (day1, ht1a_day1) = daily[0];
        let (day21, ht1a_day21) = daily[20];
        assert!(
            ht1a_day21 < ht1a_day1 - 0.2,
            "5-HT1A {ht1a_day1} → {ht1a_day21}"
        );
        assert!(day21 > day1 + 0.02, "5-HT day1 {day1} → day21 {day21}");
    }

    #[test]
    fn test_all_values_finite_after_extended_simulation() {
        let mut brain = brain_with_circuit();
        brain.administer_drug(crate::pharmacology::DrugProfile::ssri_fluoxetine(), 0.5);
        brain.dmn.rumination = 0.6;
        brain.sleep.stage = SleepStage::Rem;

        // 1 hour in 1-second steps with diverse active state
        for _ in 0..3600 {
            brain.tick(1.0).unwrap();
        }

        // Verify no NaN/Inf in any subsystem
        assert!(brain.neurotransmitter.serotonin.level.is_finite());
        assert!(brain.neurotransmitter.dopamine.level.is_finite());
        assert!(brain.hpa.cortisol.is_finite());
        assert!(brain.hpa.allostatic_load.is_finite());
        assert!(brain.circadian.melatonin.is_finite());
        assert!(brain.arousal().is_finite());
        assert!(brain.stress().is_finite());
        assert!(brain.pharmacology.gaba_pam_multiplier().is_finite());
    }
}
