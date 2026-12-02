//! Receptor dynamics — subtypes, availability, desensitization, upregulation.
//!
//! Models receptor availability changes over time in response to agonist/antagonist
//! occupancy. Chronic agonist exposure desensitizes receptors (reduces availability);
//! chronic antagonist exposure or agonist withdrawal causes upregulation (increased
//! availability, potentially above baseline — rebound).

use serde::{Deserialize, Serialize};

use crate::error::{MastishkError, validate_dt};

/// Neurotransmitter reuptake transporter identifiers.
///
/// Transporters are the primary target of reuptake inhibitor drugs (SSRIs, SNRIs,
/// stimulants). Distinct from receptors — blocking a transporter increases synaptic
/// concentration of the corresponding neurotransmitter.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[non_exhaustive]
pub enum TransporterType {
    /// Serotonin transporter — target of SSRIs (fluoxetine, sertraline).
    Sert,
    /// Dopamine transporter — target of stimulants (methylphenidate), cocaine.
    Dat,
    /// Norepinephrine transporter — target of SNRIs, stimulants (amphetamine).
    Net,
}

/// Receptor subtype identifiers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[non_exhaustive]
pub enum ReceptorSubtype {
    /// 5-HT1A — serotonin autoreceptor (raphe) + postsynaptic (hippocampus, PFC).
    Ht1a,
    /// 5-HT2A — serotonin postsynaptic (cortex, amygdala). Pro-excitatory, salience.
    Ht2a,
    /// Dopamine D1 — Go pathway. Motivational drive, reward-seeking.
    D1,
    /// Dopamine D2 — No-Go pathway. Impulse brake, antipsychotic target.
    D2,
    /// Adrenergic alpha-1 — arousal, attention, vasoconstriction.
    Alpha1,
    /// Adrenergic alpha-2 — autoreceptor, inhibitory feedback on NE.
    Alpha2,
    /// Adrenergic beta — arousal, fight-or-flight, cardiac.
    Beta,
    /// GABA-A — fast inhibition (ionotropic Cl⁻ channel). Benzodiazepine target.
    GabaA,
    /// GABA-B — slow inhibition (metabotropic). Muscle relaxation, presynaptic.
    GabaB,
    /// CB1 — cannabinoid receptor 1. Retrograde signaling, stress buffer, pain modulation.
    Cb1,
    /// Mu-opioid (μ) — pain/endorphin system. Analgesia, euphoria, opioid drug target.
    MuOpioid,
    /// NMDA — glutamate ionotropic receptor. Learning/LTP, ketamine target.
    Nmda,
    /// AMPA — primary fast excitatory glutamate receptor. >90% of fast glutamatergic transmission.
    /// Required for NMDA activation (Mg2+ block removal via depolarization).
    Ampa,
    /// Orexin OX1 — wakefulness, arousal. Expressed in locus coeruleus.
    Ox1,
    /// Orexin OX2 — sleep-wake stability. Primary target of suvorexant (insomnia drug).
    Ox2,
    /// 5-HT2C — serotonin. Rate-limiting for SSRI therapeutic lag (Dremencov 2009).
    Ht2c,
    /// Nicotinic ACh alpha4beta2 — high affinity, nicotine target, desensitizes.
    NicotinicA4b2,
    /// Nicotinic ACh alpha7 — fast, low affinity, cognitive enhancement.
    NicotinicA7,
    /// Histamine H1 — wakefulness. Antihistamines (diphenhydramine) cause drowsiness.
    H1,
}

/// A single receptor's dynamic state — tracks availability and adaptation.
///
/// Availability starts at `baseline` (typically 1.0) and changes in response to
/// chronic agonist exposure (desensitization, availability drops) or chronic
/// antagonist/withdrawal (upregulation, availability rises, may overshoot).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReceptorState {
    /// Current receptor availability (0.0 = fully desensitized, 1.0 = normal, >1.0 = upregulated).
    pub availability: f32,
    /// Baseline availability the system trends toward.
    pub baseline: f32,
    /// Exponential moving average of recent occupancy (tracks chronic exposure).
    pub occupancy_ema: f32,
    /// Receptor turnover time constant (seconds). Controls return-to-baseline speed.
    pub tau_turnover: f32,
    /// Desensitization rate constant (agonist-driven internalization).
    pub k_des: f32,
    /// Upregulation rate constant (antagonism/withdrawal-driven synthesis).
    pub k_up: f32,
}

impl ReceptorState {
    /// Create a new receptor state at baseline availability.
    #[must_use]
    pub fn new(baseline: f32, tau_turnover: f32, k_des: f32, k_up: f32) -> Self {
        Self {
            availability: baseline,
            baseline,
            occupancy_ema: 0.0,
            tau_turnover,
            k_des,
            k_up,
        }
    }

    /// Tick the receptor state given current occupancy.
    ///
    /// `occupancy` is the net drug occupancy in `-1.0..=1.0`: positive values
    /// are agonist-like (agonist, partial agonist, PAM) and drive
    /// desensitization; negative values are net antagonism and drive
    /// upregulation, which can raise availability above baseline (rebound
    /// supersensitivity once the antagonist is withdrawn).
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt` is NaN or infinite.
    #[inline]
    pub fn tick(&mut self, occupancy: f32, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        self.tick_unchecked(occupancy, dt);
        Ok(())
    }

    /// Tick without validating dt.
    #[inline]
    pub(crate) fn tick_unchecked(&mut self, occupancy: f32, dt: f32) {
        self.tick_with_ema_alpha(occupancy, dt, occupancy_ema_alpha(dt));
    }

    /// Whether the receptor is at rest: no occupancy history and availability
    /// exactly at baseline. Ticking it with zero occupancy would change nothing.
    #[inline]
    fn is_quiescent(&self) -> bool {
        self.occupancy_ema == 0.0 && self.availability == self.baseline
    }

    /// Core update with a precomputed EMA smoothing factor (shared across all
    /// receptors in [`ReceptorMap::tick_all`]).
    ///
    /// With `E` the occupancy EMA, `E+ = max(E, 0)` and `E- = max(-E, 0)`:
    ///
    /// ```text
    /// dA/dt = (b - A) / tau_turnover
    ///       - k_des * E+                              (agonist desensitization)
    ///       + k_up * (1 - E+) * max(0, b - A)         (recovery after withdrawal)
    ///       + k_up * E-                               (antagonist upregulation)
    /// ```
    ///
    /// The ODE is linear in `A` on each side of the baseline, so it is solved
    /// exactly per regime (`A* + (A - A*)·exp(-λ·dt)`), splitting the step where
    /// `A` crosses `b`. This is unconditionally stable for any `dt`, including
    /// multi-day time skips.
    #[inline]
    fn tick_with_ema_alpha(&mut self, occupancy: f32, dt: f32, ema_alpha: f32) {
        let occupancy = occupancy.clamp(-1.0, 1.0);
        self.occupancy_ema += (occupancy - self.occupancy_ema) * ema_alpha;
        if dt <= 0.0 {
            return;
        }

        let e_ag = self.occupancy_ema.max(0.0);
        let e_ant = (-self.occupancy_ema).max(0.0);
        let inv_tau = if self.tau_turnover > 0.0 {
            1.0 / self.tau_turnover
        } else {
            f32::INFINITY
        };
        let drive = self.k_up * e_ant - self.k_des * e_ag;
        let b = self.baseline;
        let lambda_below = inv_tau + self.k_up * (1.0 - e_ag);
        let lambda_above = inv_tau;

        let a0 = self.availability;
        let below = a0 < b;
        let lambda = if below { lambda_below } else { lambda_above };
        let mut a = relax(a0, b, lambda, drive, dt);
        if (below && a > b) || (!below && a < b) {
            // Crossed the baseline: finish the step in the other regime.
            let rest = (dt - time_to_reach(a0, b, lambda, drive)).clamp(0.0, dt);
            let other = if below { lambda_above } else { lambda_below };
            a = relax(b, b, other, drive, rest);
        }
        self.availability = a.clamp(0.0, 1.5);
    }
}

/// Exact solution after `t` of `dA/dt = λ·(b − A) + drive` starting at `a0`.
#[inline]
fn relax(a0: f32, b: f32, lambda: f32, drive: f32, t: f32) -> f32 {
    if lambda == f32::INFINITY {
        b
    } else if lambda > 0.0 {
        let fixed = b + drive / lambda;
        fixed + (a0 - fixed) * (-lambda * t).exp()
    } else {
        a0 + drive * t
    }
}

/// Time for [`relax`] to move from `a0` to `b` (only called once a crossing
/// within the step is known to happen, so the logarithm's argument is > 1).
#[inline]
fn time_to_reach(a0: f32, b: f32, lambda: f32, drive: f32) -> f32 {
    if lambda > 0.0 && lambda.is_finite() {
        let fixed = b + drive / lambda;
        ((a0 - fixed) / (b - fixed)).ln() / lambda
    } else if drive != 0.0 {
        (b - a0) / drive
    } else {
        0.0
    }
}

/// EMA smoothing factor for receptor occupancy (time constant 300 s ≈ 5 min).
#[inline]
fn occupancy_ema_alpha(dt: f32) -> f32 {
    1.0 - (-dt / 300.0).exp()
}

/// Occupancy values for all receptor subtypes (output of drug interaction computation).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ReceptorOccupancies {
    pub ht1a: f32,
    pub ht2a: f32,
    pub d1: f32,
    pub d2: f32,
    pub alpha1: f32,
    pub alpha2: f32,
    pub beta: f32,
    pub gaba_a: f32,
    pub gaba_b: f32,
    pub cb1: f32,
    pub mu_opioid: f32,
    pub nmda: f32,
    pub ampa: f32,
    pub ox1: f32,
    pub ox2: f32,
    pub ht2c: f32,
    pub nicotinic_a4b2: f32,
    pub nicotinic_a7: f32,
    pub h1: f32,
}

impl ReceptorOccupancies {
    /// Get occupancy for a specific subtype.
    #[inline]
    #[must_use]
    pub fn get(&self, subtype: ReceptorSubtype) -> f32 {
        match subtype {
            ReceptorSubtype::Ht1a => self.ht1a,
            ReceptorSubtype::Ht2a => self.ht2a,
            ReceptorSubtype::D1 => self.d1,
            ReceptorSubtype::D2 => self.d2,
            ReceptorSubtype::Alpha1 => self.alpha1,
            ReceptorSubtype::Alpha2 => self.alpha2,
            ReceptorSubtype::Beta => self.beta,
            ReceptorSubtype::GabaA => self.gaba_a,
            ReceptorSubtype::GabaB => self.gaba_b,
            ReceptorSubtype::Cb1 => self.cb1,
            ReceptorSubtype::MuOpioid => self.mu_opioid,
            ReceptorSubtype::Nmda => self.nmda,
            ReceptorSubtype::Ampa => self.ampa,
            ReceptorSubtype::Ox1 => self.ox1,
            ReceptorSubtype::Ox2 => self.ox2,
            ReceptorSubtype::Ht2c => self.ht2c,
            ReceptorSubtype::NicotinicA4b2 => self.nicotinic_a4b2,
            ReceptorSubtype::NicotinicA7 => self.nicotinic_a7,
            ReceptorSubtype::H1 => self.h1,
        }
    }

    /// Add occupancy for a specific subtype, clamping the total to 0.0..=1.0.
    #[inline]
    pub fn add(&mut self, subtype: ReceptorSubtype, value: f32) {
        let field = self.field_mut(subtype);
        *field = (*field + value).clamp(0.0, 1.0);
    }

    /// Per-subtype net occupancy `agonist − antagonist` (each `0.0..=1.0`, so
    /// the result is in `-1.0..=1.0`). Used to drive receptor adaptation.
    #[must_use]
    pub(crate) fn net_of(agonist: &Self, antagonist: &Self) -> Self {
        Self {
            ht1a: agonist.ht1a - antagonist.ht1a,
            ht2a: agonist.ht2a - antagonist.ht2a,
            d1: agonist.d1 - antagonist.d1,
            d2: agonist.d2 - antagonist.d2,
            alpha1: agonist.alpha1 - antagonist.alpha1,
            alpha2: agonist.alpha2 - antagonist.alpha2,
            beta: agonist.beta - antagonist.beta,
            gaba_a: agonist.gaba_a - antagonist.gaba_a,
            gaba_b: agonist.gaba_b - antagonist.gaba_b,
            cb1: agonist.cb1 - antagonist.cb1,
            mu_opioid: agonist.mu_opioid - antagonist.mu_opioid,
            nmda: agonist.nmda - antagonist.nmda,
            ampa: agonist.ampa - antagonist.ampa,
            ox1: agonist.ox1 - antagonist.ox1,
            ox2: agonist.ox2 - antagonist.ox2,
            ht2c: agonist.ht2c - antagonist.ht2c,
            nicotinic_a4b2: agonist.nicotinic_a4b2 - antagonist.nicotinic_a4b2,
            nicotinic_a7: agonist.nicotinic_a7 - antagonist.nicotinic_a7,
            h1: agonist.h1 - antagonist.h1,
        }
    }

    #[inline]
    fn field_mut(&mut self, subtype: ReceptorSubtype) -> &mut f32 {
        match subtype {
            ReceptorSubtype::Ht1a => &mut self.ht1a,
            ReceptorSubtype::Ht2a => &mut self.ht2a,
            ReceptorSubtype::D1 => &mut self.d1,
            ReceptorSubtype::D2 => &mut self.d2,
            ReceptorSubtype::Alpha1 => &mut self.alpha1,
            ReceptorSubtype::Alpha2 => &mut self.alpha2,
            ReceptorSubtype::Beta => &mut self.beta,
            ReceptorSubtype::GabaA => &mut self.gaba_a,
            ReceptorSubtype::GabaB => &mut self.gaba_b,
            ReceptorSubtype::Cb1 => &mut self.cb1,
            ReceptorSubtype::MuOpioid => &mut self.mu_opioid,
            ReceptorSubtype::Nmda => &mut self.nmda,
            ReceptorSubtype::Ampa => &mut self.ampa,
            ReceptorSubtype::Ox1 => &mut self.ox1,
            ReceptorSubtype::Ox2 => &mut self.ox2,
            ReceptorSubtype::Ht2c => &mut self.ht2c,
            ReceptorSubtype::NicotinicA4b2 => &mut self.nicotinic_a4b2,
            ReceptorSubtype::NicotinicA7 => &mut self.nicotinic_a7,
            ReceptorSubtype::H1 => &mut self.h1,
        }
    }
}

/// Complete set of receptor states for a brain.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReceptorMap {
    /// 5-HT1A — serotonin autoreceptor. Slow turnover (~7 days).
    pub ht1a: ReceptorState,
    /// 5-HT2A — serotonin postsynaptic. Moderate turnover (~4 days).
    pub ht2a: ReceptorState,
    /// Dopamine D1. Moderate turnover (~5 days).
    pub d1: ReceptorState,
    /// Dopamine D2. Slow turnover (~14 days, antipsychotic upregulation risk).
    pub d2: ReceptorState,
    /// Adrenergic alpha-1.
    pub alpha1: ReceptorState,
    /// Adrenergic alpha-2 (autoreceptor). Fast turnover (~2 days).
    pub alpha2: ReceptorState,
    /// Adrenergic beta.
    pub beta: ReceptorState,
    /// GABA-A. Fast turnover (~3 days, rapid BZD tolerance).
    pub gaba_a: ReceptorState,
    /// GABA-B. Moderate turnover (~5 days).
    pub gaba_b: ReceptorState,
    /// CB1 — cannabinoid receptor 1. Moderate turnover (~5 days).
    #[serde(default = "default_cb1")]
    pub cb1: ReceptorState,
    /// Mu-opioid — pain/endorphin system. Moderate turnover (~5 days).
    #[serde(default = "default_mu_opioid")]
    pub mu_opioid: ReceptorState,
    /// NMDA — glutamate learning/LTP. Moderate turnover (~5 days).
    #[serde(default = "default_nmda")]
    pub nmda: ReceptorState,
    /// AMPA — fast excitatory glutamate. Fast turnover (~2 days).
    #[serde(default = "default_ampa")]
    pub ampa: ReceptorState,
    /// Orexin OX1. Moderate turnover (~4 days).
    #[serde(default = "default_ox1")]
    pub ox1: ReceptorState,
    /// Orexin OX2. Moderate turnover (~4 days).
    #[serde(default = "default_ox2")]
    pub ox2: ReceptorState,
    /// 5-HT2C. Slow turnover (~10 days, rate-limiting for SSRI lag).
    #[serde(default = "default_ht2c")]
    pub ht2c: ReceptorState,
    /// Nicotinic ACh alpha4beta2. Fast desensitization (~2 days).
    #[serde(default = "default_nic_a4b2")]
    pub nicotinic_a4b2: ReceptorState,
    /// Nicotinic ACh alpha7. Fast kinetics (~2 days).
    #[serde(default = "default_nic_a7")]
    pub nicotinic_a7: ReceptorState,
    /// Histamine H1. Moderate turnover (~4 days).
    #[serde(default = "default_h1")]
    pub h1: ReceptorState,
}

fn default_ht2c() -> ReceptorState {
    ReceptorState::new(1.0, 864_000.0, 0.000_001_5, 0.000_000_8) // 10 days, very slow
}
fn default_nic_a4b2() -> ReceptorState {
    ReceptorState::new(1.0, 172_800.0, 0.000_004, 0.000_002) // 2 days, fast desensitization
}
fn default_nic_a7() -> ReceptorState {
    ReceptorState::new(1.0, 172_800.0, 0.000_003, 0.000_002)
}
fn default_h1() -> ReceptorState {
    ReceptorState::new(1.0, 345_600.0, 0.000_002, 0.000_001)
}

fn default_ox1() -> ReceptorState {
    ReceptorState::new(1.0, 345_600.0, 0.000_002, 0.000_001)
}

fn default_ox2() -> ReceptorState {
    ReceptorState::new(1.0, 345_600.0, 0.000_002, 0.000_001)
}

fn default_ampa() -> ReceptorState {
    ReceptorState::new(1.0, 172_800.0, 0.000_003, 0.000_002)
}

fn default_mu_opioid() -> ReceptorState {
    ReceptorState::new(1.0, 432_000.0, 0.000_003, 0.000_001)
}

fn default_nmda() -> ReceptorState {
    ReceptorState::new(1.0, 432_000.0, 0.000_002, 0.000_001)
}

fn default_cb1() -> ReceptorState {
    ReceptorState::new(1.0, 432_000.0, 0.000_002, 0.000_001)
}

impl Default for ReceptorMap {
    fn default() -> Self {
        Self {
            //                              baseline  tau_turnover    k_des     k_up
            ht1a: ReceptorState::new(1.0, 604_800.0, 0.000_002, 0.000_001),
            ht2a: ReceptorState::new(1.0, 345_600.0, 0.000_003, 0.000_001_5),
            d1: ReceptorState::new(1.0, 432_000.0, 0.000_002_5, 0.000_001),
            d2: ReceptorState::new(1.0, 1_209_600.0, 0.000_001_5, 0.000_000_8),
            alpha1: ReceptorState::new(1.0, 345_600.0, 0.000_002, 0.000_001),
            alpha2: ReceptorState::new(1.0, 172_800.0, 0.000_003, 0.000_002),
            beta: ReceptorState::new(1.0, 345_600.0, 0.000_002, 0.000_001),
            gaba_a: ReceptorState::new(1.0, 518_400.0, 0.000_003, 0.000_001_5),
            gaba_b: ReceptorState::new(1.0, 432_000.0, 0.000_002, 0.000_001),
            cb1: default_cb1(),
            mu_opioid: default_mu_opioid(),
            nmda: default_nmda(),
            ampa: default_ampa(),
            ox1: default_ox1(),
            ox2: default_ox2(),
            ht2c: default_ht2c(),
            nicotinic_a4b2: default_nic_a4b2(),
            nicotinic_a7: default_nic_a7(),
            h1: default_h1(),
        }
    }
}

impl ReceptorMap {
    /// Get a receptor state by subtype.
    #[inline]
    #[must_use]
    pub fn get(&self, subtype: ReceptorSubtype) -> &ReceptorState {
        match subtype {
            ReceptorSubtype::Ht1a => &self.ht1a,
            ReceptorSubtype::Ht2a => &self.ht2a,
            ReceptorSubtype::D1 => &self.d1,
            ReceptorSubtype::D2 => &self.d2,
            ReceptorSubtype::Alpha1 => &self.alpha1,
            ReceptorSubtype::Alpha2 => &self.alpha2,
            ReceptorSubtype::Beta => &self.beta,
            ReceptorSubtype::GabaA => &self.gaba_a,
            ReceptorSubtype::GabaB => &self.gaba_b,
            ReceptorSubtype::Cb1 => &self.cb1,
            ReceptorSubtype::MuOpioid => &self.mu_opioid,
            ReceptorSubtype::Nmda => &self.nmda,
            ReceptorSubtype::Ampa => &self.ampa,
            ReceptorSubtype::Ox1 => &self.ox1,
            ReceptorSubtype::Ox2 => &self.ox2,
            ReceptorSubtype::Ht2c => &self.ht2c,
            ReceptorSubtype::NicotinicA4b2 => &self.nicotinic_a4b2,
            ReceptorSubtype::NicotinicA7 => &self.nicotinic_a7,
            ReceptorSubtype::H1 => &self.h1,
        }
    }

    /// Get a mutable receptor state by subtype.
    #[inline]
    pub fn get_mut(&mut self, subtype: ReceptorSubtype) -> &mut ReceptorState {
        match subtype {
            ReceptorSubtype::Ht1a => &mut self.ht1a,
            ReceptorSubtype::Ht2a => &mut self.ht2a,
            ReceptorSubtype::D1 => &mut self.d1,
            ReceptorSubtype::D2 => &mut self.d2,
            ReceptorSubtype::Alpha1 => &mut self.alpha1,
            ReceptorSubtype::Alpha2 => &mut self.alpha2,
            ReceptorSubtype::Beta => &mut self.beta,
            ReceptorSubtype::GabaA => &mut self.gaba_a,
            ReceptorSubtype::GabaB => &mut self.gaba_b,
            ReceptorSubtype::Cb1 => &mut self.cb1,
            ReceptorSubtype::MuOpioid => &mut self.mu_opioid,
            ReceptorSubtype::Nmda => &mut self.nmda,
            ReceptorSubtype::Ampa => &mut self.ampa,
            ReceptorSubtype::Ox1 => &mut self.ox1,
            ReceptorSubtype::Ox2 => &mut self.ox2,
            ReceptorSubtype::Ht2c => &mut self.ht2c,
            ReceptorSubtype::NicotinicA4b2 => &mut self.nicotinic_a4b2,
            ReceptorSubtype::NicotinicA7 => &mut self.nicotinic_a7,
            ReceptorSubtype::H1 => &mut self.h1,
        }
    }

    /// Whether every receptor is at rest (no occupancy history, availability
    /// exactly at baseline), so ticking with zero occupancy would change nothing.
    #[must_use]
    pub fn is_quiescent(&self) -> bool {
        [
            &self.ht1a,
            &self.ht2a,
            &self.d1,
            &self.d2,
            &self.alpha1,
            &self.alpha2,
            &self.beta,
            &self.gaba_a,
            &self.gaba_b,
            &self.cb1,
            &self.mu_opioid,
            &self.nmda,
            &self.ampa,
            &self.ox1,
            &self.ox2,
            &self.ht2c,
            &self.nicotinic_a4b2,
            &self.nicotinic_a7,
            &self.h1,
        ]
        .iter()
        .all(|r| r.is_quiescent())
    }

    /// Tick all receptors with the given occupancies.
    ///
    /// Each occupancy is the net value for that subtype in `-1.0..=1.0`;
    /// negative values denote net antagonism (see [`ReceptorState::tick`]).
    /// Receptors that are fully at rest and unoccupied are skipped.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt` is NaN or infinite.
    #[inline]
    pub fn tick_all(
        &mut self,
        occupancies: &ReceptorOccupancies,
        dt: f32,
    ) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        // One exp shared by all 19 receptors (same EMA time constant).
        let ema_alpha = occupancy_ema_alpha(dt);
        // Unrolled per field: measurably faster than looping over an array of
        // (&mut ReceptorState, f32) pairs.
        macro_rules! step {
            ($($field:ident),+ $(,)?) => {$(
                let occ = occupancies.$field;
                if occ != 0.0 || !self.$field.is_quiescent() {
                    self.$field.tick_with_ema_alpha(occ, dt, ema_alpha);
                }
            )+};
        }
        step!(
            ht1a,
            ht2a,
            d1,
            d2,
            alpha1,
            alpha2,
            beta,
            gaba_a,
            gaba_b,
            cb1,
            mu_opioid,
            nmda,
            ampa,
            ox1,
            ox2,
            ht2c,
            nicotinic_a4b2,
            nicotinic_a7,
            h1,
        );
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_receptor_state_at_baseline() {
        let r = ReceptorState::new(1.0, 604_800.0, 0.000_002, 0.000_001);
        assert!((r.availability - 1.0).abs() < f32::EPSILON);
        assert!((r.occupancy_ema - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_desensitization_under_chronic_agonist() {
        let mut r = ReceptorState::new(1.0, 259_200.0, 0.000_01, 0.000_001);
        // Chronic high occupancy for simulated days
        for _ in 0..86400 {
            // 1 day in 1-second steps
            r.tick_unchecked(0.8, 1.0);
        }
        // Availability should have decreased
        assert!(r.availability < 1.0, "avail={}", r.availability);
    }

    #[test]
    fn test_upregulation_on_withdrawal() {
        let mut r = ReceptorState::new(1.0, 259_200.0, 0.000_01, 0.000_005);
        // First desensitize
        for _ in 0..86400 {
            r.tick_unchecked(0.9, 1.0);
        }
        let desensitized = r.availability;
        assert!(desensitized < 1.0);

        // Then withdraw (zero occupancy)
        for _ in 0..172800 {
            // 2 days recovery
            r.tick_unchecked(0.0, 1.0);
        }
        // Should have recovered toward baseline
        assert!(r.availability > desensitized);
    }

    #[test]
    fn test_availability_clamped() {
        let mut r = ReceptorState::new(1.0, 100.0, 0.0, 0.1);
        // High upregulation with no occupancy, fast turnover
        for _ in 0..1000 {
            r.tick_unchecked(0.0, 1.0);
        }
        assert!(r.availability <= 1.5);
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut r = ReceptorState::new(1.0, 604_800.0, 0.000_002, 0.000_001);
        assert!(r.tick(0.5, -1.0).is_err());
    }

    #[test]
    fn test_receptor_map_default_all_available() {
        let map = ReceptorMap::default();
        assert!((map.ht1a.availability - 1.0).abs() < f32::EPSILON);
        assert!((map.d2.availability - 1.0).abs() < f32::EPSILON);
        assert!((map.gaba_a.availability - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_receptor_map_get() {
        let map = ReceptorMap::default();
        assert!((map.get(ReceptorSubtype::Ht1a).availability - 1.0).abs() < f32::EPSILON);
        assert!((map.get(ReceptorSubtype::GabaA).tau_turnover - 518_400.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_receptor_map_tick_all() {
        let mut map = ReceptorMap::default();
        let occ = ReceptorOccupancies {
            gaba_a: 0.8,
            ..Default::default()
        };
        // Tick for simulated days
        for _ in 0..86400 {
            map.tick_all(&occ, 1.0).unwrap();
        }
        // GABA-A should desensitize under chronic occupancy
        assert!(map.gaba_a.availability < 1.0);
        // Others should be near baseline (zero occupancy)
        assert!((map.ht1a.availability - 1.0).abs() < 0.01);
    }

    #[test]
    fn test_occupancies_add_clamps() {
        let mut occ = ReceptorOccupancies::default();
        occ.add(ReceptorSubtype::GabaA, 0.6);
        occ.add(ReceptorSubtype::GabaA, 0.6); // should clamp to 1.0
        assert!((occ.gaba_a - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_upregulation_does_not_apply_when_above_baseline() {
        // When availability > baseline, upregulation term should be zero
        // (the .max(0.0) in the ODE ensures this)
        let mut r = ReceptorState::new(1.0, 259_200.0, 0.0, 0.01);
        r.availability = 1.3; // artificially above baseline
        r.tick_unchecked(0.0, 86400.0); // 1 day, no occupancy
        // Should trend back toward baseline, not keep rising
        assert!(r.availability < 1.3);
        assert!(r.availability >= 1.0); // should approach but not undershoot baseline
    }

    #[test]
    fn test_zero_occupancy_maintains_baseline() {
        let mut r = ReceptorState::new(1.0, 604_800.0, 0.000_002, 0.000_001);
        for _ in 0..1000 {
            r.tick_unchecked(0.0, 1.0);
        }
        // With no occupancy, availability should stay near baseline
        assert!((r.availability - 1.0).abs() < 0.01);
    }

    #[test]
    fn test_antagonist_upregulates_above_baseline() {
        let mut r = ReceptorState::new(1.0, 259_200.0, 0.000_01, 0.000_005);
        // Chronic antagonism (negative net occupancy) for 3 days.
        for _ in 0..(3 * 86_400) {
            r.tick_unchecked(-0.8, 1.0);
        }
        assert!(r.availability > 1.0, "avail={}", r.availability);
        assert!(r.availability <= 1.5);
    }

    #[test]
    fn test_large_dt_matches_fine_steps() {
        // With the EMA already converged, one 7-day step must agree with
        // 1-second steps (exact exponential solution, no Euler overshoot).
        let mut coarse = ReceptorState::new(1.0, 172_800.0, 0.000_003, 0.000_002);
        coarse.occupancy_ema = 0.6;
        let mut fine = coarse.clone();
        coarse.tick_unchecked(0.6, 7.0 * 86_400.0);
        for _ in 0..(7 * 86_400) {
            fine.tick_unchecked(0.6, 1.0);
        }
        assert!(
            (coarse.availability - fine.availability).abs() < 1e-3,
            "coarse={} fine={}",
            coarse.availability,
            fine.availability
        );
    }

    #[test]
    fn test_crossing_baseline_within_one_step() {
        // Start upregulated, then chronic agonist: a long step crosses below
        // baseline and must land on the agonist fixed point, not overshoot.
        let mut r = ReceptorState::new(1.0, 100.0, 0.001, 0.001);
        r.availability = 1.4;
        r.occupancy_ema = 0.5;
        r.tick_unchecked(0.5, 1.0e6);
        let lambda = 1.0 / 100.0 + 0.001 * 0.5;
        let expected = 1.0 - 0.001 * 0.5 / lambda;
        assert!(
            (r.availability - expected).abs() < 1e-4,
            "{}",
            r.availability
        );
    }

    #[test]
    fn test_degenerate_time_constants_are_finite() {
        for tau in [0.0, -5.0, f32::INFINITY] {
            let mut r = ReceptorState::new(1.0, tau, 0.000_01, 0.000_005);
            r.tick_unchecked(0.5, 0.0);
            r.tick_unchecked(0.5, 10.0);
            r.tick_unchecked(-0.5, 10.0);
            assert!(r.availability.is_finite(), "tau={tau}");
        }
    }

    #[test]
    fn test_quiescent_map_is_untouched() {
        let mut map = ReceptorMap::default();
        map.tick_all(&ReceptorOccupancies::default(), 60.0).unwrap();
        assert!((map.d2.availability - 1.0).abs() < f32::EPSILON);
        assert!(map.d2.occupancy_ema.abs() < f32::EPSILON);
    }

    #[test]
    fn test_occupancies_add_floor_at_zero() {
        let mut occ = ReceptorOccupancies::default();
        occ.add(ReceptorSubtype::D2, -0.5);
        assert!(occ.d2.abs() < f32::EPSILON);
    }

    #[test]
    fn test_net_occupancy() {
        let ag = ReceptorOccupancies {
            d2: 0.3,
            ..Default::default()
        };
        let ant = ReceptorOccupancies {
            d2: 0.8,
            gaba_a: 0.1,
            ..Default::default()
        };
        let net = ReceptorOccupancies::net_of(&ag, &ant);
        assert!((net.d2 + 0.5).abs() < 1e-6);
        assert!((net.gaba_a + 0.1).abs() < 1e-6);
    }

    #[test]
    fn test_serde_roundtrip() {
        let map = ReceptorMap::default();
        let json = serde_json::to_string(&map).unwrap();
        let map2: ReceptorMap = serde_json::from_str(&json).unwrap();
        assert!((map2.ht1a.availability - map.ht1a.availability).abs() < f32::EPSILON);
    }
}
