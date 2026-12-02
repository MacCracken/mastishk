//! Neuroinflammation — microglial activation, cytokines, sickness behavior.
//!
//! Models the neuroimmune interface: infection/stress activates microglia,
//! which release pro-inflammatory cytokines (IL-1β, IL-6, TNF-α simplified
//! to a single value). Cytokines drive sickness behavior (fatigue, anhedonia)
//! and deplete tryptophan via IDO enzyme → reduced serotonin synthesis.

use serde::{Deserialize, Serialize};

use crate::error::{MastishkError, validate_dt};

/// Neuroinflammation and microglial activation state.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InflammationState {
    /// Microglial activation (0.0–1.0). Resting → activated by stress/infection.
    pub microglial_activation: f32,
    /// Pro-inflammatory cytokine level (0.0–1.0). Simplified IL-1β/IL-6/TNF-α.
    pub cytokine_level: f32,
    /// Overall neuroinflammation (0.0–1.0).
    pub neuroinflammation: f32,
    /// Sickness behavior intensity (0.0–1.0). Fatigue, anhedonia, social withdrawal.
    pub sickness_behavior: f32,
}

impl Default for InflammationState {
    fn default() -> Self {
        Self {
            microglial_activation: 0.05,
            cytokine_level: 0.05,
            neuroinflammation: 0.0,
            sickness_behavior: 0.0,
        }
    }
}

/// Resting (surveillant) microglial activation and basal cytokine level.
pub const RESTING_ACTIVATION: f32 = 0.05;
/// Microglial activation decay time constant (s): ~12 h.
const MICROGLIA_TAU: f32 = 12.0 * 3600.0;
/// Cytokine time constant (s): ~1 h, so levels peak ~2–3 h after a challenge.
const CYTOKINE_TAU: f32 = 3600.0;
/// Neuroinflammation and sickness-behavior time constants (s): ~2 h each,
/// so sickness peaks ~6–8 h after a challenge and resolves over 1–2 days.
const NEURO_TAU: f32 = 2.0 * 3600.0;
const SICKNESS_TAU: f32 = 2.0 * 3600.0;
/// Neuroinflammation per unit of cytokine excess over basal (normalized).
const NEURO_GAIN: f32 = 2.0;

impl InflammationState {
    /// Apply an infection or injury signal (0.0–1.0).
    ///
    /// Activates microglia immediately; cytokines, neuroinflammation, and
    /// sickness behavior follow over hours (Dantzer et al. 2008).
    #[inline]
    pub fn infect(&mut self, intensity: f32) {
        self.microglial_activation = (self.microglial_activation + intensity * 0.4).min(1.0);
        tracing::debug!(intensity, "infection/injury signal");
    }

    /// Tick inflammation dynamics.
    ///
    /// Microglia drive cytokines (τ ≈ 1 h); cytokines above basal drive
    /// neuroinflammation (τ ≈ 2 h), which drives sickness behavior (τ ≈ 2 h);
    /// microglia return to their surveillant state over ~12 h. A healthy
    /// resting state has zero neuroinflammation and sickness.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt` is NaN or infinite.
    #[inline]
    pub fn tick(&mut self, dt: f32) -> Result<(), MastishkError> {
        validate_dt(dt)?;

        // Microglia drive cytokines
        let cytokine_alpha = 1.0 - (-dt / CYTOKINE_TAU).exp();
        self.cytokine_level += (self.microglial_activation - self.cytokine_level) * cytokine_alpha;

        // Cytokines above basal drive neuroinflammation
        let excess =
            ((self.cytokine_level - RESTING_ACTIVATION) / (1.0 - RESTING_ACTIVATION)).max(0.0);
        let neuro_target = (excess * NEURO_GAIN).min(1.0);
        self.neuroinflammation +=
            (neuro_target - self.neuroinflammation) * (1.0 - (-dt / NEURO_TAU).exp());

        // Sickness behavior follows neuroinflammation
        self.sickness_behavior +=
            (self.neuroinflammation - self.sickness_behavior) * (1.0 - (-dt / SICKNESS_TAU).exp());

        // Microglia return toward their surveillant state
        self.microglial_activation = RESTING_ACTIVATION
            + (self.microglial_activation - RESTING_ACTIVATION) * (-dt / MICROGLIA_TAU).exp();

        self.microglial_activation = self.microglial_activation.clamp(0.0, 1.0);
        self.cytokine_level = self.cytokine_level.clamp(0.0, 1.0);
        self.neuroinflammation = self.neuroinflammation.clamp(0.0, 1.0);
        self.sickness_behavior = self.sickness_behavior.clamp(0.0, 1.0);

        tracing::trace!(cytokines = self.cytokine_level, "inflammation tick");
        Ok(())
    }

    /// Tryptophan depletion factor (0.0–1.0). High inflammation depletes
    /// tryptophan via IDO enzyme → less serotonin synthesis substrate.
    #[inline]
    #[must_use]
    pub fn tryptophan_depletion(&self) -> f32 {
        (self.neuroinflammation * 0.6).clamp(0.0, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_default_low_inflammation() {
        let s = InflammationState::default();
        assert!(s.neuroinflammation < 0.01);
        assert!(s.sickness_behavior < 0.01);
    }

    #[test]
    fn test_infection_raises_cytokines() {
        let mut s = InflammationState::default();
        s.infect(0.8);
        // One hour after infection
        for _ in 0..60 {
            s.tick(60.0).unwrap();
        }
        assert!(s.cytokine_level > 0.15, "cytokines={}", s.cytokine_level);
        assert!(s.sickness_behavior > 0.0);
    }

    #[test]
    fn test_time_course_hours_not_seconds() {
        let mut s = InflammationState::default();
        s.infect(1.0);
        let (mut cyt_peak, mut cyt_t, mut sick_peak, mut sick_t) = (0.0, 0, 0.0, 0);
        for minute in 0..(72 * 60) {
            s.tick(60.0).unwrap();
            if s.cytokine_level > cyt_peak {
                (cyt_peak, cyt_t) = (s.cytokine_level, minute);
            }
            if s.sickness_behavior > sick_peak {
                (sick_peak, sick_t) = (s.sickness_behavior, minute);
            }
        }
        let cyt_h = cyt_t as f32 / 60.0;
        let sick_h = sick_t as f32 / 60.0;
        assert!((1.5..=4.0).contains(&cyt_h), "cytokine peak at {cyt_h} h");
        assert!(
            (4.0..=12.0).contains(&sick_h),
            "sickness peak at {sick_h} h"
        );
        assert!(sick_peak > 0.4, "sickness peak {sick_peak}");
        // Resolved within three days.
        assert!(s.sickness_behavior < 0.02, "{}", s.sickness_behavior);
    }

    #[test]
    fn test_resting_state_has_no_sickness() {
        let mut s = InflammationState::default();
        for _ in 0..(48 * 60) {
            s.tick(60.0).unwrap();
        }
        assert!(s.neuroinflammation < 1e-4 && s.sickness_behavior < 1e-4);
        assert!((s.microglial_activation - RESTING_ACTIVATION).abs() < 1e-4);
    }

    #[test]
    fn test_tryptophan_depletion() {
        let mut s = InflammationState::default();
        assert!(s.tryptophan_depletion() < 0.01);
        s.neuroinflammation = 0.8;
        assert!(s.tryptophan_depletion() > 0.3);
    }

    #[test]
    fn test_inflammation_decays() {
        let mut s = InflammationState::default();
        s.infect(1.0);
        // Microglia stay activated for hours, then settle over a day or two.
        for _ in 0..(6 * 60) {
            s.tick(60.0).unwrap();
        }
        assert!(s.microglial_activation > 0.25);
        for _ in 0..(42 * 60) {
            s.tick(60.0).unwrap();
        }
        assert!(s.microglial_activation < 0.1);
    }

    #[test]
    fn test_serde_roundtrip() {
        let s = InflammationState::default();
        let json = serde_json::to_string(&s).unwrap();
        let s2: InflammationState = serde_json::from_str(&json).unwrap();
        assert!((s2.microglial_activation - s.microglial_activation).abs() < f32::EPSILON);
    }
}
