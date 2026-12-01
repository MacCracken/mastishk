//! HPA axis — hypothalamic-pituitary-adrenal stress response.
//!
//! Models the CRH → ACTH → cortisol cascade with negative feedback,
//! chronic stress adaptation, and allostatic load accumulation.

use crate::error::{MastishkError, validate_dt};
use serde::{Deserialize, Serialize};

const SECONDS_PER_DAY: f32 = 86_400.0;

/// Rate constants of the HPA cascade and of the slow stress-load processes.
///
/// Defaults are physiological. The cascade constants set how a single
/// stressor plays out over hours; the three `*_days` fields set how chronic
/// stress accumulates over days to weeks. A game that wants burnout within a
/// play session can shorten the latter with
/// [`scale_load_timescales`](Self::scale_load_timescales).
///
/// A non-positive or NaN time constant (`*_tau_s`, `cortisol_half_life_s`)
/// means "instant". A non-positive or non-finite `*_days` value disables
/// that process.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct HpaKinetics {
    /// CRH first-order clearance time constant (s). Default 900 (15 min).
    pub crh_clearance_tau_s: f32,
    /// Cortisol → CRH negative-feedback time constant per unit
    /// `cortisol × feedback_gain` (s). Default 900.
    pub crh_feedback_tau_s: f32,
    /// ACTH time constant (s). Default 866 (plasma half-life ~10 min).
    pub acth_tau_s: f32,
    /// Cortisol plasma half-life (s). Default 3960 (~66 min; Weitzman 1971).
    pub cortisol_half_life_s: f32,
    /// Steady-state cortisol excess at saturating adrenal secretion.
    /// Default 2.5.
    pub adrenal_gain: f32,
    /// ACTH level giving half-maximal adrenal secretion. Default 0.4.
    pub adrenal_half_saturation: f32,
    /// Pituitary glucocorticoid feedback per unit cortisol excess. Default 8.
    pub pituitary_feedback: f32,
    /// Days of +0.5 cortisol excess for allostatic load to reach 1.0
    /// (`is_chronic`). Default 10 (McEwen 1998).
    pub allostatic_days_to_chronic: f32,
    /// Days for allostatic load to clear from 1.0 to 0 while cortisol is near
    /// baseline. Default 30.
    pub allostatic_recovery_days: f32,
    /// Sensitization (kindling) time constant (days). Default 4.
    pub sensitization_tau_days: f32,
}

impl Default for HpaKinetics {
    fn default() -> Self {
        Self {
            crh_clearance_tau_s: 900.0,
            crh_feedback_tau_s: 900.0,
            acth_tau_s: 866.0,
            cortisol_half_life_s: 3960.0,
            adrenal_gain: 2.5,
            adrenal_half_saturation: 0.4,
            pituitary_feedback: 8.0,
            allostatic_days_to_chronic: 10.0,
            allostatic_recovery_days: 30.0,
            sensitization_tau_days: 4.0,
        }
    }
}

impl HpaKinetics {
    /// Multiply the three slow stress-load timescales (allostatic build-up,
    /// allostatic recovery, sensitization) by `factor`, leaving the acute
    /// cascade unchanged. `factor = 1.0 / 24.0` makes a day of chronic stress
    /// count like the default 24 days. Non-positive or non-finite factors are
    /// ignored.
    #[must_use]
    pub fn scale_load_timescales(mut self, factor: f32) -> Self {
        if factor.is_finite() && factor > 0.0 {
            self.allostatic_days_to_chronic *= factor;
            self.allostatic_recovery_days *= factor;
            self.sensitization_tau_days *= factor;
        }
        self
    }

    /// Allostatic load gained per second per unit of cortisol excess.
    #[inline]
    fn allostatic_accumulation_rate(&self) -> f32 {
        per_second(0.5 * self.allostatic_days_to_chronic * SECONDS_PER_DAY)
    }

    /// Allostatic load cleared per second near baseline.
    #[inline]
    fn allostatic_recovery_rate(&self) -> f32 {
        per_second(self.allostatic_recovery_days * SECONDS_PER_DAY)
    }
}

/// `1 / duration`, or 0 (process disabled) for a non-positive or non-finite
/// duration.
#[inline]
fn per_second(duration_s: f32) -> f32 {
    if duration_s.is_finite() && duration_s > 0.0 {
        1.0 / duration_s
    } else {
        0.0
    }
}

/// `1/τ` as a rate: 0 for an infinite τ, `+∞` ("instant") for a
/// non-positive or NaN τ.
#[inline]
fn rate(tau: f32) -> f32 {
    if tau > 0.0 { 1.0 / tau } else { f32::INFINITY }
}

/// `e^(−dt/τ)`: 1 when no time elapses (`dt ≤ 0`) or τ is infinite;
/// 0 ("instant") for a non-positive or NaN τ.
#[inline]
fn decay(dt: f32, tau: f32) -> f32 {
    if dt <= 0.0 {
        1.0
    } else if tau > 0.0 {
        (-dt / tau).exp()
    } else {
        0.0
    }
}

/// HPA axis state.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HpaState {
    /// CRH (corticotropin-releasing hormone) level (0.0–1.0).
    pub crh: f32,
    /// ACTH (adrenocorticotropic hormone) level (0.0–1.0).
    pub acth: f32,
    /// Cortisol level (0.0–1.0).
    pub cortisol: f32,
    /// Cortisol baseline — chronic stress raises this.
    pub cortisol_baseline: f32,
    /// Allostatic load — cumulative wear from chronic stress (0.0+).
    pub allostatic_load: f32,
    /// Negative feedback strength (higher = faster cortisol suppresses CRH).
    pub feedback_gain: f32,
    /// Stress sensitization / kindling (0.0–1.0). Chronic stress lowers the
    /// threshold for future HPA activation (Post 1992 kindling model).
    /// Driven by allostatic_load accumulation.
    #[serde(default)]
    pub sensitization: f32,
    /// Rate constants (physiological defaults; tunable per consumer).
    #[serde(default)]
    pub kinetics: HpaKinetics,
}

impl Default for HpaState {
    fn default() -> Self {
        Self {
            crh: 0.1,
            acth: 0.1,
            cortisol: 0.2,
            cortisol_baseline: 0.2,
            allostatic_load: 0.0,
            feedback_gain: 0.5,
            sensitization: 0.0,
            kinetics: HpaKinetics::default(),
        }
    }
}

impl HpaState {
    /// Apply a stressor (0.0–1.0 intensity). Triggers CRH release.
    ///
    /// Sensitization amplifies the effective intensity: repeated stress makes
    /// the HPA axis more reactive to future stressors (kindling effect).
    #[inline]
    pub fn stress(&mut self, intensity: f32) {
        let effective = intensity * (1.0 + self.sensitization * 0.5);
        self.crh = (self.crh + effective * 0.3).min(1.0);
        tracing::debug!(intensity, effective, crh = self.crh, "stressor applied");
    }

    /// Tick the cascade: CRH drives ACTH, ACTH drives cortisol,
    /// cortisol feeds back to suppress CRH and ACTH.
    ///
    /// An acute stressor (`stress(0.8)`) raises cortisol ~1.7× with a peak
    /// ~50 min later and returns toward baseline over ~3 h, set by the ~66 min
    /// cortisol half-life. Allostatic load builds over days to weeks of
    /// sustained elevation, not from single stressors.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`.
    #[inline]
    pub fn tick(&mut self, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        tracing::trace!(
            dt,
            cortisol = self.cortisol,
            crh = self.crh,
            allostatic_load = self.allostatic_load,
            "ticking HPA axis"
        );
        if dt == 0.0 {
            // Every update below is a no-op for zero elapsed time.
            return Ok(());
        }
        let k = &self.kinetics;

        // CRH: first-order clearance plus cortisol negative feedback, as one
        // combined rate (one exp).
        let drive = self.cortisol * self.feedback_gain;
        let feedback_rate = if drive > 0.0 {
            drive * rate(k.crh_feedback_tau_s)
        } else {
            0.0
        };
        let crh_rate = rate(k.crh_clearance_tau_s) + feedback_rate;
        self.crh = (self.crh * (-crh_rate * dt).exp()).clamp(0.0, 1.0);

        // CRH → ACTH, with fast glucocorticoid feedback at the pituitary
        // bounding ACTH under sustained drive.
        let excess = (self.cortisol - self.cortisol_baseline).max(0.0);
        let acth_target = (self.crh * 1.67).min(1.0) / (1.0 + k.pituitary_feedback * excess);
        let acth_keep = decay(dt, k.acth_tau_s);
        self.acth = (acth_target + (self.acth - acth_target) * acth_keep).clamp(0.0, 1.0);

        // ACTH → cortisol: saturating adrenal secretion against first-order
        // elimination toward the circadian baseline. Solved exactly with ACTH
        // held over the step.
        let half_sat = k.adrenal_half_saturation.max(f32::EPSILON);
        let secretion = self.acth / (self.acth + half_sat);
        let cort_target = self.cortisol_baseline + k.adrenal_gain * secretion;
        let cort_keep = decay(dt, k.cortisol_half_life_s / core::f32::consts::LN_2);
        self.cortisol = (cort_target + (self.cortisol - cort_target) * cort_keep).clamp(0.0, 1.0);

        // Allostatic load accumulates slowly while cortisol is elevated
        // (default: 10 days at +0.5 above baseline reaches 1.0; McEwen 1998).
        if self.cortisol > self.cortisol_baseline + 0.1 {
            self.allostatic_load +=
                (self.cortisol - self.cortisol_baseline) * k.allostatic_accumulation_rate() * dt;
        }
        // Slow recovery when cortisol is low (default: 1.0 clears in 30 days).
        if self.cortisol < self.cortisol_baseline + 0.05 {
            self.allostatic_load =
                (self.allostatic_load - k.allostatic_recovery_rate() * dt).max(0.0);
        }

        // Stress sensitization driven by allostatic load (Post 1992 kindling)
        // High load → increased sensitization, low load → slow recovery
        let sens_target = (self.allostatic_load / 3.0).min(1.0);
        let sens_keep = decay(dt, k.sensitization_tau_days * SECONDS_PER_DAY);
        self.sensitization =
            (sens_target + (self.sensitization - sens_target) * sens_keep).clamp(0.0, 1.0);

        Ok(())
    }

    /// Whether the HPA axis is in an acute stress response.
    #[inline]
    #[must_use]
    pub fn is_stressed(&self) -> bool {
        self.cortisol > self.cortisol_baseline + 0.15
    }

    /// Chronic stress indicator — allostatic load above threshold.
    #[inline]
    #[must_use]
    pub fn is_chronic(&self) -> bool {
        self.allostatic_load > 1.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_stress_response() {
        let mut h = HpaState::default();
        h.stress(0.8);
        assert!(h.crh > 0.2);
        // Tick 20 minutes (cascade needs ~15 min to propagate)
        for _ in 0..1200 {
            h.tick(1.0).unwrap();
        }
        assert!(h.cortisol > h.cortisol_baseline);
    }

    #[test]
    fn test_negative_feedback() {
        let mut h = HpaState::default();
        h.stress(1.0);
        // 30 minutes for feedback to take effect
        for _ in 0..1800 {
            h.tick(1.0).unwrap();
        }
        // CRH should be suppressed by cortisol feedback
        assert!(h.crh < 0.5);
    }

    #[test]
    fn test_allostatic_load() {
        let mut h = HpaState::default();
        // Repeated stress over 1 hour
        for _ in 0..3600 {
            h.stress(0.5);
            h.tick(1.0).unwrap();
        }
        assert!(h.allostatic_load > 0.0);
    }

    #[test]
    fn test_serde_roundtrip() {
        let h = HpaState::default();
        let json = serde_json::to_string(&h).unwrap();
        let h2: HpaState = serde_json::from_str(&json).unwrap();
        assert!((h2.cortisol - h.cortisol).abs() < f32::EPSILON);
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut h = HpaState::default();
        assert!(h.tick(-1.0).is_err());
    }

    #[test]
    fn test_is_stressed() {
        let mut h = HpaState::default();
        assert!(!h.is_stressed());
        h.stress(1.0);
        // ~45 minutes for cortisol to approach its peak
        for _ in 0..2700 {
            h.tick(1.0).unwrap();
        }
        assert!(h.is_stressed());
    }

    #[test]
    fn test_acute_response_timing_and_recovery() {
        let mut h = HpaState::default();
        let base = h.cortisol;
        h.stress(0.8);
        let (mut peak, mut t_peak) = (base, 0);
        for t in 0..(5 * 3600) {
            h.tick(1.0).unwrap();
            if h.cortisol > peak {
                peak = h.cortisol;
                t_peak = t;
            }
        }
        let rise = peak / base;
        assert!((1.4..=2.5).contains(&rise), "peak ×{rise}");
        let minutes = t_peak as f32 / 60.0;
        assert!((30.0..=70.0).contains(&minutes), "peak at {minutes} min");
        // After 5 h the excess has mostly cleared (66 min half-life).
        assert!(h.cortisol - base < 0.15 * (peak - base), "{}", h.cortisol);
    }

    #[test]
    fn test_cortisol_half_life() {
        // No ACTH drive: excess decays with a ~66 min half-life.
        let mut h = HpaState {
            crh: 0.0,
            acth: 0.0,
            cortisol: 0.6,
            ..Default::default()
        };
        h.tick(3960.0).unwrap();
        // Half the 0.4 excess remains; feedback keeps ACTH at zero.
        assert!((h.cortisol - 0.4).abs() < 0.02, "{}", h.cortisol);
    }

    #[test]
    fn test_sustained_stress_graded_not_pinned() {
        let run = |input: f32| {
            let mut h = HpaState::default();
            for _ in 0..(6 * 60) {
                h.stress(input);
                h.tick(60.0).unwrap();
            }
            h.cortisol
        };
        let mild = run(0.02);
        let severe = run(0.8);
        assert!(mild < severe, "mild {mild} severe {severe}");
        assert!(severe < 0.99, "pinned at {severe}");
    }

    #[test]
    fn test_single_stressor_is_not_chronic() {
        let mut h = HpaState::default();
        h.stress(0.8);
        for _ in 0..(24 * 60) {
            h.tick(60.0).unwrap();
        }
        assert!(!h.is_chronic(), "load {}", h.allostatic_load);
        assert!(h.allostatic_load < 0.05);
    }

    #[test]
    fn test_is_chronic() {
        let mut h = HpaState::default();
        assert!(!h.is_chronic());
        // Sustained stress for two weeks
        for _ in 0..(14 * 24 * 60) {
            h.stress(0.3);
            h.tick(60.0).unwrap();
        }
        assert!(h.is_chronic(), "load {}", h.allostatic_load);
        assert!(h.sensitization > 0.2, "sensitization {}", h.sensitization);
    }

    #[test]
    fn test_default_kinetics_match_documented_values() {
        let k = HpaKinetics::default();
        assert!((k.cortisol_half_life_s - 3960.0).abs() < f32::EPSILON);
        assert!((k.allostatic_days_to_chronic - 10.0).abs() < f32::EPSILON);
        // 10 days at +0.5 reaches exactly 1.0.
        let load = 0.5 * k.allostatic_accumulation_rate() * 10.0 * SECONDS_PER_DAY;
        assert!((load - 1.0).abs() < 1e-4);
    }

    #[test]
    fn test_scaled_load_timescales_for_games() {
        let fast = |h: &mut HpaState| {
            h.kinetics = HpaKinetics::default().scale_load_timescales(1.0 / 24.0);
        };
        let mut h = HpaState::default();
        fast(&mut h);
        // ~14 hours of sustained stress now reaches what took two weeks.
        for _ in 0..(14 * 60) {
            h.stress(0.3);
            h.tick(60.0).unwrap();
        }
        assert!(h.is_chronic(), "load {}", h.allostatic_load);
        // The acute cascade is unchanged by the scaling.
        let scaled = HpaKinetics::default().scale_load_timescales(0.01);
        assert!((scaled.cortisol_half_life_s - 3960.0).abs() < f32::EPSILON);
        // Invalid factors are ignored.
        assert_eq!(
            HpaKinetics::default().scale_load_timescales(-1.0),
            HpaKinetics::default()
        );
    }

    #[test]
    fn test_degenerate_kinetics_stay_finite() {
        let mut h = HpaState {
            kinetics: HpaKinetics {
                crh_clearance_tau_s: 0.0,
                acth_tau_s: -1.0,
                cortisol_half_life_s: f32::NAN,
                adrenal_half_saturation: 0.0,
                allostatic_days_to_chronic: 0.0,
                allostatic_recovery_days: f32::INFINITY,
                sensitization_tau_days: -3.0,
                ..HpaKinetics::default()
            },
            ..HpaState::default()
        };
        h.stress(1.0);
        for dt in [0.0, 1.0, 3600.0] {
            h.tick(dt).unwrap();
            for v in [
                h.crh,
                h.acth,
                h.cortisol,
                h.allostatic_load,
                h.sensitization,
            ] {
                assert!(v.is_finite(), "dt={dt}: {h:?}");
            }
        }
    }

    #[test]
    fn test_decay_helper() {
        assert!((decay(0.0, -1.0) - 1.0).abs() < f32::EPSILON); // no time, no change
        assert!(decay(1.0, 0.0).abs() < f32::EPSILON); // instant
        assert!((decay(1.0, f32::INFINITY) - 1.0).abs() < f32::EPSILON);
        assert!((decay(900.0, 900.0) - (-1.0_f32).exp()).abs() < 1e-6);
        // Zero feedback gain must not wipe CRH even with an "instant" τ.
        let mut h = HpaState {
            feedback_gain: 0.0,
            kinetics: HpaKinetics {
                crh_feedback_tau_s: 0.0,
                ..HpaKinetics::default()
            },
            ..HpaState::default()
        };
        h.stress(1.0);
        let crh = h.crh;
        h.tick(1.0).unwrap();
        assert!(h.crh > 0.99 * crh);
    }

    #[test]
    fn test_old_save_gets_default_kinetics() {
        let json = r#"{"crh":0.1,"acth":0.1,"cortisol":0.2,"cortisol_baseline":0.2,
            "allostatic_load":0.0,"feedback_gain":0.5,"sensitization":0.0}"#;
        let h: HpaState = serde_json::from_str(json).unwrap();
        assert_eq!(h.kinetics, HpaKinetics::default());
        // Partially specified kinetics fill the rest from defaults.
        let json = r#"{"crh":0.1,"acth":0.1,"cortisol":0.2,"cortisol_baseline":0.2,
            "allostatic_load":0.0,"feedback_gain":0.5,"kinetics":{"acth_tau_s":600.0}}"#;
        let h: HpaState = serde_json::from_str(json).unwrap();
        assert!((h.kinetics.acth_tau_s - 600.0).abs() < f32::EPSILON);
        assert!((h.kinetics.cortisol_half_life_s - 3960.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_allostatic_load_recovers() {
        let mut h = HpaState {
            allostatic_load: 1.0,
            ..Default::default()
        };
        // Two weeks without stress
        for _ in 0..(14 * 24) {
            h.tick(3600.0).unwrap();
        }
        assert!(h.allostatic_load < 0.6, "{}", h.allostatic_load);
        assert!(h.allostatic_load > 0.4, "recovery should take weeks");
    }
}
