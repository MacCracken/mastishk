//! HPA axis — hypothalamic-pituitary-adrenal stress response.
//!
//! Models the CRH → ACTH → cortisol cascade with negative feedback,
//! chronic stress adaptation, and allostatic load accumulation.

use crate::error::{MastishkError, validate_dt};
use serde::{Deserialize, Serialize};

/// CRH clearance time constant (s).
const CRH_CLEARANCE_TAU: f32 = 900.0;
/// Time constant of cortisol feedback suppressing CRH, per unit cortisol × gain (s).
const CRH_FEEDBACK_TAU: f32 = 900.0;
/// ACTH time constant (s): plasma half-life ~10 min.
const ACTH_TAU: f32 = 866.0;
/// Cortisol plasma half-life (s): ~66 min (Weitzman 1971).
const CORTISOL_HALF_LIFE: f32 = 3960.0;
/// Steady-state cortisol excess at saturating adrenal secretion.
const ADRENAL_GAIN: f32 = 2.5;
/// ACTH level giving half-maximal adrenal secretion.
const ADRENAL_HALF_SATURATION: f32 = 0.4;
/// Pituitary glucocorticoid feedback strength (per unit cortisol excess).
const PITUITARY_FEEDBACK: f32 = 8.0;
/// Allostatic load gained per second per unit of cortisol above baseline:
/// +0.5 sustained for 10 days reaches 1.0.
const ALLOSTATIC_ACCUMULATION: f32 = 1.0 / (0.5 * 10.0 * 86_400.0);
/// Allostatic load cleared per second while cortisol is near baseline:
/// 1.0 clears in 30 days.
const ALLOSTATIC_RECOVERY: f32 = 1.0 / (30.0 * 86_400.0);
/// Sensitization (kindling) time constant (s): ~4 days.
const SENSITIZATION_TAU: f32 = 4.0 * 86_400.0;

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
        // CRH: first-order clearance plus cortisol negative feedback.
        let fb_rate = self.cortisol * self.feedback_gain / CRH_FEEDBACK_TAU;
        self.crh *= (-(1.0 / CRH_CLEARANCE_TAU + fb_rate) * dt).exp();
        self.crh = self.crh.clamp(0.0, 1.0);

        // CRH → ACTH, with fast glucocorticoid feedback at the pituitary
        // bounding ACTH under sustained drive. ACTH half-life ~10 min.
        let excess = (self.cortisol - self.cortisol_baseline).max(0.0);
        let acth_target = (self.crh * 1.67).min(1.0) / (1.0 + PITUITARY_FEEDBACK * excess);
        let acth_alpha = 1.0 - (-dt / ACTH_TAU).exp();
        self.acth += (acth_target - self.acth) * acth_alpha;
        self.acth = self.acth.clamp(0.0, 1.0);

        // ACTH → cortisol: saturating adrenal secretion against first-order
        // elimination toward the circadian baseline (half-life ~66 min;
        // Weitzman 1971). Solved exactly with ACTH held over the step.
        let k_el = core::f32::consts::LN_2 / CORTISOL_HALF_LIFE;
        let secretion = self.acth / (self.acth + ADRENAL_HALF_SATURATION);
        let cort_target = self.cortisol_baseline + ADRENAL_GAIN * secretion;
        self.cortisol = cort_target + (self.cortisol - cort_target) * (-k_el * dt).exp();
        self.cortisol = self.cortisol.clamp(0.0, 1.0);

        // Allostatic load accumulates slowly while cortisol is elevated:
        // about 10 days at +0.5 above baseline reaches 1.0 (McEwen 1998).
        if self.cortisol > self.cortisol_baseline + 0.1 {
            self.allostatic_load +=
                (self.cortisol - self.cortisol_baseline) * ALLOSTATIC_ACCUMULATION * dt;
        }
        // Slow recovery when cortisol is low: 1.0 clears in about 30 days.
        if self.cortisol < self.cortisol_baseline + 0.05 {
            self.allostatic_load = (self.allostatic_load - ALLOSTATIC_RECOVERY * dt).max(0.0);
        }

        // Stress sensitization driven by allostatic load (Post 1992 kindling)
        // High load → increased sensitization, low load → slow recovery
        let sens_target = (self.allostatic_load / 3.0).min(1.0);
        let sens_alpha = 1.0 - (-dt / SENSITIZATION_TAU).exp();
        self.sensitization += (sens_target - self.sensitization) * sens_alpha;
        self.sensitization = self.sensitization.clamp(0.0, 1.0);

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
