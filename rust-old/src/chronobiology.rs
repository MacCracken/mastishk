//! Chronobiology — melatonin, cortisol rhythm, core body temperature, SCN.
//!
//! Models the suprachiasmatic nucleus (SCN) pacemaker and its downstream
//! hormonal rhythms. Light input entrains the SCN, which drives melatonin
//! synthesis (dark-phase), cortisol awakening response (CAR), and core
//! body temperature oscillation.

use crate::error::{MastishkError, validate_dt};
use serde::{Deserialize, Serialize};

/// Circadian phase state driven by the SCN pacemaker.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CircadianState {
    /// Current circadian phase (0.0–24.0 hours, 0.0 = midnight).
    pub phase_hours: f32,
    /// Melatonin level (0.0–1.0). Peaks in darkness (~2-4 AM).
    pub melatonin: f32,
    /// Circadian cortisol (0.0–1.0): rises before waking, peaks ~36 min after
    /// waking (CAR), declines through the day.
    pub cortisol_circadian: f32,
    /// Core body temperature deviation from mean (°C, typically ±0.5).
    pub temperature_deviation: f32,
    /// Light exposure (lux, used for entrainment).
    pub light_exposure: f32,
    /// Photoperiod: hours of daylight (6.0–18.0). Affects serotonin synthesis.
    /// Default 12.0 (equinox). Short photoperiod (winter) → SAD-like effects.
    #[serde(default = "default_photoperiod")]
    pub photoperiod_hours: f32,
    /// Phase at which the entity last woke up (hours). CAR peaks ~0.6 h after this.
    /// Updated by `signal_wake()` (called by [`crate::brain::BrainState::wake_up`]).
    /// Defaults to 7.0 (7 AM).
    #[serde(default = "default_wake_phase")]
    pub last_wake_phase: f32,
}

fn default_wake_phase() -> f32 {
    7.0
}

fn default_photoperiod() -> f32 {
    12.0
}

impl Default for CircadianState {
    fn default() -> Self {
        let mut state = Self {
            phase_hours: 8.0, // morning
            melatonin: 0.0,
            cortisol_circadian: 0.0,
            temperature_deviation: 0.0,
            light_exposure: 500.0,
            photoperiod_hours: default_photoperiod(),
            last_wake_phase: default_wake_phase(),
        };
        state.update_rhythms();
        state
    }
}

impl CircadianState {
    /// Advance the circadian clock by `dt` hours.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt_hours < 0.0`.
    #[inline]
    pub fn tick(&mut self, dt_hours: f32) -> Result<(), MastishkError> {
        validate_dt(dt_hours)?;
        tracing::trace!(
            dt_hours,
            phase = self.phase_hours,
            "ticking circadian clock"
        );
        // Wrap into [0, 24) even if a consumer set the phase negative.
        self.phase_hours = wrap_24(self.phase_hours + dt_hours);
        self.update_rhythms();
        Ok(())
    }

    /// Signal that the entity has just woken up. Records current phase for CAR timing.
    #[inline]
    pub fn signal_wake(&mut self) {
        self.last_wake_phase = self.phase_hours;
        tracing::debug!(wake_phase = self.last_wake_phase, "wake signaled for CAR");
    }

    /// Set photoperiod (daylight hours). Clamps to 6.0–18.0.
    #[inline]
    pub fn set_photoperiod(&mut self, hours: f32) {
        self.photoperiod_hours = hours.clamp(6.0, 18.0);
        tracing::debug!(photoperiod = self.photoperiod_hours, "photoperiod set");
    }

    /// Serotonin synthesis rate modifier from photoperiod (0.7–1.3).
    ///
    /// Light-driven tryptophan hydroxylase expression (Lambert 2002).
    /// Short photoperiod (winter, ~8h) → 0.7; equinox (12h) → 1.0; long (16h+) → 1.3.
    #[inline]
    #[must_use]
    pub fn serotonin_photoperiod_modifier(&self) -> f32 {
        0.7 + 0.6 * ((self.photoperiod_hours - 6.0) / 12.0).clamp(0.0, 1.0)
    }

    /// Set current light exposure (lux).
    #[inline]
    pub fn set_light(&mut self, lux: f32) {
        self.light_exposure = lux.max(0.0);
        tracing::debug!(lux = self.light_exposure, "light exposure set");
    }

    /// Update hormonal rhythms based on current phase.
    fn update_rhythms(&mut self) {
        let h = self.phase_hours;

        // Melatonin: peaks at ~3 AM, near zero by day, suppressed by light
        self.melatonin =
            (melatonin_curve(h) * melatonin_light_factor(self.light_exposure)).clamp(0.0, 1.0);

        // Cortisol: circadian rise toward waking plus CAR peaking ~36 min after wake
        self.cortisol_circadian = cortisol_curve(h, self.last_wake_phase);

        // Core body temperature: nadir 04:30, peak 18:00
        self.temperature_deviation = temperature_curve(h);
    }

    /// Alertness derived from circadian state (inverse melatonin, plus temperature).
    #[inline]
    #[must_use]
    pub fn alertness(&self) -> f32 {
        ((1.0 - self.melatonin) * 0.6 + (self.temperature_deviation + 0.5) * 0.4).clamp(0.0, 1.0)
    }
}

/// Wrap `x` into `[0, 24)`. Branches for the common one-period case and
/// falls back to `rem_euclid` (fmod, much slower) only for far-off values.
#[inline]
fn wrap_24(x: f32) -> f32 {
    let w = if (0.0..24.0).contains(&x) {
        x
    } else if (-24.0..0.0).contains(&x) {
        x + 24.0
    } else if (24.0..48.0).contains(&x) {
        x - 24.0
    } else {
        x.rem_euclid(24.0)
    };
    // `x + 24.0` can round up to exactly 24.0 for tiny negative x.
    if w >= 24.0 { w - 24.0 } else { w }
}

/// Wrap `hour - anchor` into `[lo, lo + 24)`.
#[inline]
fn wrapped_offset(hour: f32, anchor: f32, lo: f32) -> f32 {
    wrap_24(hour - anchor - lo) + lo
}

/// Raised-cosine ramp: 0 at `x ≤ 0`, 1 at `x ≥ 1`, zero slope at both ends.
#[inline]
fn smooth_ramp(x: f32) -> f32 {
    if x <= 0.0 {
        0.0
    } else if x >= 1.0 {
        1.0
    } else {
        0.5 * (1.0 - (x * core::f32::consts::PI).cos())
    }
}

/// Melatonin curve (0–1, before light suppression): peak at 03:00, smooth
/// onset from ~21:00 and offset by ~07:30, zero during the day.
///
/// Real melatonin is near zero from morning to evening, rising ~2 h before
/// habitual sleep (dim-light melatonin onset) and peaking around 02:00–04:00.
/// A cosine over 24 h would leave ~60% of peak at 08:00.
#[inline]
#[must_use]
fn melatonin_curve(hour: f32) -> f32 {
    const PEAK: f32 = 3.0;
    const RISE_HOURS: f32 = 6.0; // 21:00 → 03:00
    const FALL_HOURS: f32 = 4.5; // 03:00 → 07:30
    let d = wrapped_offset(hour, PEAK, -12.0);
    if d < 0.0 {
        smooth_ramp(1.0 + d / RISE_HOURS)
    } else {
        smooth_ramp(1.0 - d / FALL_HOURS)
    }
}

/// Fraction of melatonin remaining under `lux` of light exposure.
///
/// Smooth dose-response, ~50% suppression near 100 lux and saturating at ~90%
/// above a few hundred lux (Zeitzer et al. 2000, J Physiol 526:695).
#[inline]
#[must_use]
fn melatonin_light_factor(lux: f32) -> f32 {
    const HALF_LUX: f32 = 100.0;
    const MAX_SUPPRESSION: f32 = 0.9;
    let l2 = lux.max(0.0).powi(2);
    1.0 - MAX_SUPPRESSION * l2 / (l2 + HALF_LUX * HALF_LUX)
}

/// Cortisol curve (0–1) anchored to the wake time: a circadian component plus
/// the cortisol awakening response (CAR).
///
/// - Circadian: nadir (0.05) through the night, a smooth rise over the ~3 h
///   before waking to the waking level (0.35), then a smooth decline back to
///   the nadir ~17 h after waking (noon ≈ 50% of peak, evening ≈ 30%).
/// - CAR: a pulse `A·(t/tp)·e^(1 − t/tp)` after waking peaking at
///   `tp` = 36 min, a ~60% rise over the waking level (typical CAR is +50–160%
///   within 30–45 min of waking; Clow et al. 2004, Stalder et al. 2016).
///
/// Coupled to wake time, not clock time, so shift work and variable schedules
/// shift the whole profile.
#[inline]
#[must_use]
fn cortisol_curve(hour: f32, wake_phase: f32) -> f32 {
    const NADIR: f32 = 0.05;
    const WAKING: f32 = 0.35;
    const PRE_WAKE_RISE_HOURS: f32 = 3.0;
    const DAY_DECLINE_HOURS: f32 = 17.0;
    const CAR_AMPLITUDE: f32 = 0.22;
    const CAR_PEAK_HOURS: f32 = 0.6;

    // Hours since waking, in [-4, 20).
    let d = wrapped_offset(hour, wake_phase, -4.0);
    let circadian = if d < 0.0 {
        smooth_ramp(1.0 + d / PRE_WAKE_RISE_HOURS)
    } else {
        smooth_ramp(1.0 - d / DAY_DECLINE_HOURS)
    };
    // Beyond 25 peak-times (15 h) the pulse is < 3e-10, below f32 resolution
    // of the result, so skip the exp.
    let x = d / CAR_PEAK_HOURS;
    let car = if (0.0..25.0).contains(&x) {
        CAR_AMPLITUDE * x * (1.0 - x).exp()
    } else {
        0.0
    };
    (NADIR + (WAKING - NADIR) * circadian + car).clamp(0.0, 1.0)
}

/// Core body temperature deviation (±0.5 °C): nadir at 04:30, peak at 18:00.
///
/// Asymmetric (13.5 h rise, 10.5 h fall) with zero slope at both extremes.
/// The minimum falls late in the sleep period, ~2 h before habitual waking
/// (Baehr, Revelle & Eastman 2000, J Sleep Res 9:117).
#[inline]
#[must_use]
fn temperature_curve(hour: f32) -> f32 {
    const NADIR: f32 = 4.5;
    const RISE_HOURS: f32 = 13.5; // 04:30 → 18:00
    let d = wrapped_offset(hour, NADIR, 0.0);
    if d < RISE_HOURS {
        smooth_ramp(d / RISE_HOURS) - 0.5
    } else {
        smooth_ramp(1.0 - (d - RISE_HOURS) / (24.0 - RISE_HOURS)) - 0.5
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn max_by_hour(f: impl Fn(f32) -> f32) -> (f32, f32) {
        (0..2400)
            .map(|i| i as f32 / 100.0)
            .map(|h| (h, f(h)))
            .fold(
                (0.0, f32::MIN),
                |best, x| if x.1 > best.1 { x } else { best },
            )
    }

    fn assert_continuous(f: impl Fn(f32) -> f32, name: &str) {
        let mut prev = f(0.0);
        for i in 1..=4800 {
            let v = f(i as f32 / 200.0);
            assert!(
                (v - prev).abs() < 0.01,
                "{name} jumps near hour {}",
                i as f32 / 200.0
            );
            prev = v;
        }
    }

    #[test]
    fn test_car_rise_and_timing() {
        let wake = 7.0;
        let waking = cortisol_curve(wake, wake);
        let (peak_hour, peak) = max_by_hour(|h| cortisol_curve(h, wake));
        let rise = peak / waking - 1.0;
        assert!((0.5..=1.6).contains(&rise), "CAR rise {rise}");
        let minutes_after = (peak_hour - wake) * 60.0;
        assert!(
            (25.0..=50.0).contains(&minutes_after),
            "CAR peak {minutes_after} min"
        );
        // Diurnal decline: noon well below peak, midnight at nadir.
        assert!(cortisol_curve(12.0, wake) < 0.65 * peak);
        assert!(cortisol_curve(0.0, wake) < 0.2 * peak);
    }

    #[test]
    fn test_car_follows_wake_time() {
        let (early, _) = max_by_hour(|h| cortisol_curve(h, 5.0));
        let (late, _) = max_by_hour(|h| cortisol_curve(h, 10.0));
        assert!(((late - early) - 5.0).abs() < 0.1);
    }

    #[test]
    fn test_temperature_nadir_before_wake() {
        let (min_hour, _) = max_by_hour(|h| -temperature_curve(h));
        assert!((4.0..=5.0).contains(&min_hour), "nadir at {min_hour}");
        let (max_hour, _) = max_by_hour(temperature_curve);
        assert!((17.0..=19.0).contains(&max_hour), "peak at {max_hour}");
    }

    #[test]
    fn test_melatonin_near_zero_by_day() {
        assert!(melatonin_curve(8.0) < 0.05);
        assert!(melatonin_curve(15.0) < f32::EPSILON);
        assert!(melatonin_curve(20.0) < 0.05);
        let (peak_hour, peak) = max_by_hour(melatonin_curve);
        assert!((2.5..=3.5).contains(&peak_hour) && peak > 0.99);
    }

    #[test]
    fn test_waveforms_are_continuous() {
        assert_continuous(melatonin_curve, "melatonin");
        assert_continuous(temperature_curve, "temperature");
        assert_continuous(|h| cortisol_curve(h, 7.0), "cortisol");
        assert_continuous(|h| cortisol_curve(h, 23.0), "cortisol (late wake)");
        // Light suppression has no step at 100 lux.
        let below = melatonin_light_factor(99.0);
        let above = melatonin_light_factor(101.0);
        assert!((below - above).abs() < 0.02);
        assert!((melatonin_light_factor(0.0) - 1.0).abs() < f32::EPSILON);
        assert!((melatonin_light_factor(100.0) - 0.55).abs() < 0.01);
    }

    #[test]
    fn test_wrap_24_matches_rem_euclid() {
        for i in -2000..2000 {
            let x = i as f32 * 0.137;
            let w = wrap_24(x);
            assert!((0.0..24.0).contains(&w), "{x} -> {w}");
            let r = x.rem_euclid(24.0);
            let r = if r >= 24.0 { r - 24.0 } else { r };
            assert!(
                (w - r).abs() < 1e-4 || (w - r).abs() > 23.999,
                "{x}: {w} vs {r}"
            );
        }
        assert!(wrap_24(-1e-9) < 24.0);
    }

    #[test]
    fn test_negative_phase_wraps_into_range() {
        let mut c = CircadianState {
            phase_hours: -3.0,
            ..Default::default()
        };
        c.tick(1.0).unwrap();
        assert!((c.phase_hours - 22.0).abs() < 1e-4, "{}", c.phase_hours);
    }

    #[test]
    fn test_melatonin_peaks_at_night() {
        let night = melatonin_curve(3.0);
        let noon = melatonin_curve(15.0);
        assert!(night > noon);
    }

    #[test]
    fn test_cortisol_peaks_morning() {
        let morning = cortisol_curve(8.0, 7.0); // wake at 7, check at 8 (peak)
        let midnight = cortisol_curve(0.0, 7.0);
        assert!(morning > midnight);
    }

    #[test]
    fn test_tick_advances_phase() {
        let mut c = CircadianState::default();
        c.tick(6.0).unwrap();
        assert!((c.phase_hours - 14.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_light_suppresses_melatonin() {
        let mut dark = CircadianState {
            phase_hours: 3.0,
            light_exposure: 0.0,
            ..Default::default()
        };
        dark.tick(0.0).unwrap();
        let dark_mel = dark.melatonin;

        let mut bright = CircadianState {
            phase_hours: 3.0,
            light_exposure: 1000.0,
            ..Default::default()
        };
        bright.tick(0.0).unwrap();
        assert!(bright.melatonin < dark_mel);
    }

    #[test]
    fn test_serde_roundtrip() {
        let c = CircadianState::default();
        let json = serde_json::to_string(&c).unwrap();
        let c2: CircadianState = serde_json::from_str(&json).unwrap();
        assert!((c2.phase_hours - c.phase_hours).abs() < f32::EPSILON);
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut c = CircadianState::default();
        assert!(c.tick(-1.0).is_err());
    }

    #[test]
    fn test_alertness() {
        // Morning alertness should be high
        let mut morning = CircadianState::default(); // phase 8.0
        morning.tick(0.0).unwrap();
        let morning_alert = morning.alertness();

        // Middle of night alertness should be low
        let mut night = CircadianState {
            phase_hours: 3.0,
            light_exposure: 0.0,
            ..Default::default()
        };
        night.tick(0.0).unwrap();
        let night_alert = night.alertness();

        assert!(morning_alert > night_alert);
    }

    #[test]
    fn test_phase_wraps_at_24() {
        let mut c = CircadianState {
            phase_hours: 23.0,
            ..Default::default()
        };
        c.tick(3.0).unwrap();
        assert!((c.phase_hours - 2.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_temperature_curve_range() {
        // Temperature deviation should be within ±0.5°C
        for hour in 0..24 {
            let t = temperature_curve(hour as f32);
            assert!((-0.5..=0.5).contains(&t), "temp at hour {hour}: {t}");
        }
    }
}
