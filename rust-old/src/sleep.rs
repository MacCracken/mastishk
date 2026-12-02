//! Sleep architecture — NREM/REM cycling, adenosine, sleep debt.
//!
//! Models the two-process model of sleep regulation (Borbély):
//! Process S (homeostatic sleep pressure from adenosine) and Process C
//! (circadian alertness from SCN). Sleep stages cycle in ~90-min ultradian
//! periods: Wake → NREM1 → NREM2 → NREM3 → NREM2 → REM → repeat.

use crate::error::{MastishkError, validate_dt};
use serde::{Deserialize, Serialize};

/// Sleep stage.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[non_exhaustive]
pub enum SleepStage {
    Wake,
    Nrem1,
    Nrem2,
    Nrem3,
    Rem,
}

/// Sleep state tracking.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SleepState {
    /// Current sleep stage.
    pub stage: SleepStage,
    /// Adenosine level (Process S) — 0.0 = fully rested, 1.0 = extreme pressure.
    pub adenosine: f32,
    /// Hours of accumulated sleep debt.
    pub sleep_debt: f32,
    /// Time in current stage (hours).
    pub time_in_stage: f32,
    /// Total sleep time in current cycle (hours).
    pub total_sleep: f32,
    /// Number of completed ultradian cycles.
    pub cycles_completed: u32,
    /// Whether the current NREM2 period is the brief return to NREM2 that
    /// follows NREM3 (REM comes next), rather than the cycle's opening NREM2.
    #[serde(default)]
    pub post_nrem3: bool,
}

impl Default for SleepState {
    fn default() -> Self {
        Self {
            stage: SleepStage::Wake,
            adenosine: 0.3,
            sleep_debt: 0.0,
            time_in_stage: 0.0,
            total_sleep: 0.0,
            cycles_completed: 0,
            post_nrem3: false,
        }
    }
}

impl SleepState {
    /// Sleep pressure (0.0–1.0) combining adenosine and debt.
    #[inline]
    #[must_use]
    pub fn sleep_pressure(&self) -> f32 {
        (self.adenosine * 0.7 + (self.sleep_debt / 24.0) * 0.3).clamp(0.0, 1.0)
    }

    /// Whether the entity is asleep (any NREM or REM stage).
    #[inline]
    #[must_use]
    pub fn is_asleep(&self) -> bool {
        self.stage != SleepStage::Wake
    }

    /// Energy recovery multiplier based on current stage.
    /// Deep sleep (NREM3) recovers most, REM moderate, lighter stages less.
    #[inline]
    #[must_use]
    pub fn recovery_multiplier(&self) -> f32 {
        match self.stage {
            SleepStage::Wake => 0.0,
            SleepStage::Nrem1 => 0.3,
            SleepStage::Nrem2 => 0.6,
            SleepStage::Nrem3 => 1.0,
            SleepStage::Rem => 0.5,
        }
    }

    /// Memory consolidation rate — highest during REM and NREM3.
    #[inline]
    #[must_use]
    pub fn consolidation_rate(&self) -> f32 {
        match self.stage {
            SleepStage::Wake => 0.0,
            SleepStage::Nrem1 => 0.1,
            SleepStage::Nrem2 => 0.3,
            SleepStage::Nrem3 => 0.7,
            SleepStage::Rem => 1.0,
        }
    }

    /// Tick adenosine (Process S) using Borbely two-process model.
    ///
    /// During wakefulness: exponential rise toward 1.0 with tau_w = 18.2 hours.
    /// During sleep: exponential decay toward 0.0 with tau_s = 4.2 hours.
    /// These are the Daan, Beersma & Borbély (1984) time constants. On a
    /// steady 16 h wake / 8 h sleep schedule, Process S cycles between
    /// ~0.62 at bedtime and ~0.09 on waking.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt_hours < 0.0`.
    #[inline]
    pub fn tick_adenosine(&mut self, dt_hours: f32) -> Result<(), MastishkError> {
        validate_dt(dt_hours)?;
        tracing::trace!(dt_hours, stage = ?self.stage, adenosine = self.adenosine, "ticking adenosine");
        if self.stage == SleepStage::Wake {
            // Process S rise: exponential approach to 1.0, tau_w = 18.2 hours
            let alpha_w = 1.0 - (-dt_hours / 18.2).exp();
            self.adenosine += (1.0 - self.adenosine) * alpha_w;
            self.sleep_debt += dt_hours.max(0.0) * 0.125; // ~1hr debt per 8hr awake
        } else {
            // Process S decay: exponential toward 0.0, tau_s = 4.2 hours
            self.adenosine *= (-dt_hours / 4.2).exp();
            self.sleep_debt = (self.sleep_debt - dt_hours * 0.25).max(0.0);
            self.total_sleep += dt_hours;
        }
        self.adenosine = self.adenosine.clamp(0.0, 1.0);
        Ok(())
    }

    /// Initiate sleep onset. Transitions from Wake to NREM1.
    ///
    /// Only takes effect if currently awake.
    #[inline]
    pub fn fall_asleep(&mut self) {
        if self.stage == SleepStage::Wake {
            self.stage = SleepStage::Nrem1;
            self.time_in_stage = 0.0;
            self.total_sleep = 0.0;
            self.cycles_completed = 0;
            self.post_nrem3 = false;
            tracing::debug!("sleep onset");
        }
    }

    /// Wake up. Transitions any sleep stage to Wake.
    #[inline]
    pub fn wake_up(&mut self) {
        if self.stage != SleepStage::Wake {
            self.stage = SleepStage::Wake;
            self.time_in_stage = 0.0;
            self.post_nrem3 = false;
            tracing::debug!(
                cycles = self.cycles_completed,
                total_sleep = self.total_sleep,
                "woke up"
            );
        }
    }

    /// Advance sleep stage transitions based on time in stage.
    ///
    /// Models the ~90-minute ultradian cycle:
    /// NREM1 → NREM2 → NREM3 → NREM2 → REM → (cycle complete) → NREM2 → ...
    ///
    /// - **NREM3** length tracks Process S (`adenosine`): slow-wave sleep is
    ///   front-loaded, fades after the third cycle, and rebounds after sleep
    ///   deprivation. Skipped once pressure is low.
    /// - **REM** periods lengthen each cycle (~10 → ~40 min).
    /// - **NREM2** opens each cycle and fills the rest of the 90 minutes; a
    ///   brief (~9 min) return to NREM2 follows NREM3 before REM
    ///   ([`Self::post_nrem3`]).
    ///
    /// A normal night (adenosine ~0.62 at onset) gives ~17% NREM3, ~25% REM,
    /// ~56% NREM2. Does nothing during Wake.
    #[inline]
    pub fn tick_stage_transitions(&mut self, dt_hours: f32) {
        if self.stage == SleepStage::Wake {
            return;
        }
        if !(dt_hours.is_finite() && dt_hours > 0.0) {
            return;
        }
        self.time_in_stage += dt_hours;

        // A long step can span several stages: carry the time left over after
        // each transition into the next stage instead of dropping it. Bounded
        // so a pathological dt cannot spin; 8 h of sleep is ~25 transitions.
        for _ in 0..MAX_TRANSITIONS_PER_TICK {
            let Some((next, duration)) = self.next_transition() else {
                break;
            };
            if self.stage == SleepStage::Rem {
                self.cycles_completed += 1;
            }
            self.post_nrem3 = self.stage == SleepStage::Nrem3 && next == SleepStage::Nrem2;
            tracing::trace!(from = ?self.stage, to = ?next, cycle = self.cycles_completed, "sleep stage transition");
            self.stage = next;
            self.time_in_stage -= duration;
        }
    }

    /// The stage to move to, and the duration of the current stage, if the
    /// current stage has run its course.
    fn next_transition(&self) -> Option<(SleepStage, f32)> {
        let nrem3 = self.nrem3_duration();
        let rem = self.rem_duration();
        match self.stage {
            SleepStage::Nrem1 if self.time_in_stage > NREM1_HOURS => {
                Some((SleepStage::Nrem2, NREM1_HOURS))
            }
            // Brief return to NREM2 after NREM3, then REM.
            SleepStage::Nrem2 if self.post_nrem3 => (self.time_in_stage > RETURN_NREM2_HOURS)
                .then_some((SleepStage::Rem, RETURN_NREM2_HOURS)),
            // The cycle's opening NREM2 fills what the other stages leave.
            SleepStage::Nrem2 => {
                let onset = if self.cycles_completed == 0 {
                    NREM1_HOURS
                } else {
                    0.0
                };
                let has_nrem3 = nrem3 > MIN_NREM3_HOURS;
                let ret = if has_nrem3 { RETURN_NREM2_HOURS } else { 0.0 };
                let nrem2 = (CYCLE_HOURS - nrem3 - ret - rem - onset).max(MIN_NREM2_HOURS);
                if self.time_in_stage > nrem2 {
                    let next = if has_nrem3 {
                        SleepStage::Nrem3
                    } else {
                        SleepStage::Rem
                    };
                    Some((next, nrem2))
                } else {
                    None
                }
            }
            SleepStage::Nrem3 if self.time_in_stage > nrem3 => Some((SleepStage::Nrem2, nrem3)),
            // Start a new cycle
            SleepStage::Rem if self.time_in_stage > rem => Some((SleepStage::Nrem2, rem)),
            _ => None,
        }
    }

    /// NREM3 duration (hours) for the current sleep pressure: slow-wave sleep
    /// tracks Process S (Borbély 1982), so it is long early in the night and
    /// after deprivation, and absent once pressure has dissipated.
    #[inline]
    fn nrem3_duration(&self) -> f32 {
        (NREM3_HOURS_PER_PRESSURE * (self.adenosine - NREM3_PRESSURE_FLOOR))
            .clamp(0.0, MAX_NREM3_HOURS)
    }

    /// REM duration (hours) for the current cycle: ~10 min in the first
    /// cycle, ~7 min longer each cycle, up to ~36 min.
    #[inline]
    fn rem_duration(&self) -> f32 {
        (FIRST_REM_HOURS + REM_GROWTH_HOURS * self.cycles_completed as f32).min(MAX_REM_HOURS)
    }
}

/// Nominal ultradian cycle length (hours).
const CYCLE_HOURS: f32 = 1.5;
/// NREM1 at sleep onset (hours).
const NREM1_HOURS: f32 = 0.1;
/// Return to NREM2 between NREM3 and REM (hours, 9 min).
const RETURN_NREM2_HOURS: f32 = 0.15;
/// Shortest NREM2 period per cycle (hours).
const MIN_NREM2_HOURS: f32 = 0.33;
/// NREM3 hours per unit of adenosine above the floor.
const NREM3_HOURS_PER_PRESSURE: f32 = 3.5;
/// Adenosine below which no NREM3 occurs.
const NREM3_PRESSURE_FLOOR: f32 = 0.2;
/// Longest NREM3 bout (hours).
const MAX_NREM3_HOURS: f32 = 0.75;
/// NREM3 bouts shorter than this (hours, 1 min) are skipped.
const MIN_NREM3_HOURS: f32 = 1.0 / 60.0;
/// First REM period (hours).
const FIRST_REM_HOURS: f32 = 0.17;
/// REM lengthening per completed cycle (hours).
const REM_GROWTH_HOURS: f32 = 0.12;
/// Longest REM period (hours).
const MAX_REM_HOURS: f32 = 0.6;

/// Upper bound on stage transitions processed in one `tick_stage_transitions`.
const MAX_TRANSITIONS_PER_TICK: usize = 64;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_one_long_step_matches_many_short_steps() {
        let mut coarse = SleepState::default();
        coarse.fall_asleep();
        let mut fine = coarse.clone();
        coarse.tick_adenosine(7.5).unwrap();
        coarse.tick_stage_transitions(7.5);
        for _ in 0..450 {
            fine.tick_adenosine(1.0 / 60.0).unwrap();
            fine.tick_stage_transitions(1.0 / 60.0);
        }
        assert!(
            coarse.cycles_completed.abs_diff(fine.cycles_completed) <= 1,
            "coarse {} vs fine {}",
            coarse.cycles_completed,
            fine.cycles_completed
        );
        assert!(coarse.cycles_completed >= 3);
    }

    #[test]
    fn test_stage_transitions_ignore_non_finite_dt() {
        let mut s = SleepState::default();
        s.fall_asleep();
        s.tick_stage_transitions(f32::INFINITY);
        s.tick_stage_transitions(f32::NAN);
        assert_eq!(s.stage, SleepStage::Nrem1);
        assert!(s.time_in_stage.is_finite());
    }

    #[test]
    fn test_default_is_awake() {
        let s = SleepState::default();
        assert_eq!(s.stage, SleepStage::Wake);
        assert!(!s.is_asleep());
    }

    #[test]
    fn test_sleep_pressure_rises() {
        let mut s = SleepState::default();
        let initial = s.sleep_pressure();
        s.tick_adenosine(8.0).unwrap();
        assert!(s.sleep_pressure() > initial);
    }

    #[test]
    fn test_adenosine_clears_during_sleep() {
        let mut s = SleepState {
            adenosine: 0.8,
            stage: SleepStage::Nrem3,
            ..Default::default()
        };
        s.tick_adenosine(4.0).unwrap();
        assert!(s.adenosine < 0.8);
    }

    #[test]
    fn test_recovery_multiplier() {
        let mut s = SleepState::default();
        assert!((s.recovery_multiplier() - 0.0).abs() < f32::EPSILON);
        s.stage = SleepStage::Nrem3;
        assert!((s.recovery_multiplier() - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_serde_roundtrip() {
        let s = SleepState::default();
        let json = serde_json::to_string(&s).unwrap();
        let s2: SleepState = serde_json::from_str(&json).unwrap();
        assert_eq!(s2.stage, SleepStage::Wake);
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut s = SleepState::default();
        assert!(s.tick_adenosine(-1.0).is_err());
    }

    #[test]
    fn test_consolidation_rate() {
        let mut s = SleepState::default();
        assert!((s.consolidation_rate() - 0.0).abs() < f32::EPSILON);
        s.stage = SleepStage::Rem;
        assert!((s.consolidation_rate() - 1.0).abs() < f32::EPSILON);
        s.stage = SleepStage::Nrem3;
        assert!((s.consolidation_rate() - 0.7).abs() < f32::EPSILON);
    }

    #[test]
    fn test_total_sleep_accumulates() {
        let mut s = SleepState {
            stage: SleepStage::Nrem2,
            ..Default::default()
        };
        s.tick_adenosine(4.0).unwrap();
        assert!((s.total_sleep - 4.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_sleep_debt_accumulates_during_wake() {
        let mut s = SleepState::default();
        s.tick_adenosine(8.0).unwrap();
        assert!(s.sleep_debt > 0.0);
    }

    #[test]
    fn test_is_asleep_stages() {
        let mut s = SleepState::default();
        assert!(!s.is_asleep());
        for stage in [
            SleepStage::Nrem1,
            SleepStage::Nrem2,
            SleepStage::Nrem3,
            SleepStage::Rem,
        ] {
            s.stage = stage;
            assert!(s.is_asleep());
        }
    }

    #[test]
    fn test_fall_asleep_transitions_to_nrem1() {
        let mut s = SleepState::default();
        s.fall_asleep();
        assert_eq!(s.stage, SleepStage::Nrem1);
    }

    #[test]
    fn test_wake_up_transitions_to_wake() {
        let mut s = SleepState {
            stage: SleepStage::Nrem3,
            ..Default::default()
        };
        s.wake_up();
        assert_eq!(s.stage, SleepStage::Wake);
    }

    #[test]
    fn test_ultradian_cycle_progresses() {
        let mut s = SleepState::default();
        s.fall_asleep();
        // Simulate 2 hours of sleep in 1-minute steps
        for _ in 0..120 {
            s.tick_stage_transitions(1.0 / 60.0);
            // Also tick adenosine to advance total_sleep
            s.tick_adenosine(1.0 / 60.0).unwrap();
        }
        // Should have progressed past NREM1 into deeper stages
        assert_ne!(s.stage, SleepStage::Nrem1);
        assert!(s.is_asleep());
    }

    #[test]
    fn test_full_night_completes_cycles() {
        let mut s = SleepState::default();
        s.fall_asleep();
        // Simulate 8 hours of sleep in 1-minute steps
        for _ in 0..480 {
            s.tick_stage_transitions(1.0 / 60.0);
            s.tick_adenosine(1.0 / 60.0).unwrap();
        }
        // Should have completed at least 3 cycles (~90 min each, 8hr = ~5 cycles)
        assert!(s.cycles_completed >= 3, "cycles={}", s.cycles_completed);
    }

    fn night(adenosine_at_onset: f32) -> (f32, f32, f32, Vec<f32>, Vec<f32>) {
        let mut s = SleepState {
            adenosine: adenosine_at_onset,
            ..Default::default()
        };
        s.fall_asleep();
        let dt = 1.0 / 60.0;
        let (mut n2, mut n3, mut rem) = (0.0, 0.0, 0.0);
        let (mut n3_by_cycle, mut rem_by_cycle) = (vec![0.0; 8], vec![0.0; 8]);
        for _ in 0..480 {
            s.tick_adenosine(dt).unwrap();
            s.tick_stage_transitions(dt);
            let c = (s.cycles_completed as usize).min(7);
            match s.stage {
                SleepStage::Nrem2 => n2 += dt,
                SleepStage::Nrem3 => {
                    n3 += dt;
                    n3_by_cycle[c] += dt;
                }
                SleepStage::Rem => {
                    rem += dt;
                    rem_by_cycle[c] += dt;
                }
                _ => {}
            }
        }
        (n2 / 8.0, n3 / 8.0, rem / 8.0, n3_by_cycle, rem_by_cycle)
    }

    #[test]
    fn test_night_architecture_matches_norms() {
        // Young adult norms: N3 ~15–20%, REM ~20–25%, N2 ~45–55%+.
        let (n2, n3, rem, n3_cycles, rem_cycles) = night(0.62);
        assert!((0.13..=0.22).contains(&n3), "N3 {n3}");
        assert!((0.20..=0.28).contains(&rem), "REM {rem}");
        assert!((0.45..=0.62).contains(&n2), "N2 {n2}");
        // N3 front-loaded: the first two cycles hold most of it.
        let total: f32 = n3_cycles.iter().sum();
        assert!((n3_cycles[0] + n3_cycles[1]) / total > 0.8);
        assert!(n3_cycles[3] < 1e-6, "N3 in cycle 4: {}", n3_cycles[3]);
        // REM periods lengthen across the night.
        assert!(rem_cycles[3] > 2.0 * rem_cycles[0], "{rem_cycles:?}");
    }

    #[test]
    fn test_nrem3_returns_to_nrem2_before_rem() {
        let mut s = SleepState {
            adenosine: 0.62,
            ..Default::default()
        };
        s.fall_asleep();
        let mut sequence = vec![s.stage];
        for _ in 0..(4 * 60) {
            s.tick_adenosine(1.0 / 60.0).unwrap();
            s.tick_stage_transitions(1.0 / 60.0);
            if *sequence.last().unwrap() != s.stage {
                sequence.push(s.stage);
            }
        }
        use SleepStage::*;
        assert_eq!(&sequence[..6], &[Nrem1, Nrem2, Nrem3, Nrem2, Rem, Nrem2]);
        // REM is never entered straight from NREM3.
        assert!(!sequence.windows(2).any(|w| w == [Nrem3, Rem]));
    }

    #[test]
    fn test_post_nrem3_flag_resets() {
        let mut s = SleepState {
            adenosine: 0.62,
            ..Default::default()
        };
        s.fall_asleep();
        for _ in 0..(3 * 60) {
            if s.stage == SleepStage::Nrem2 && s.post_nrem3 {
                break;
            }
            s.tick_adenosine(1.0 / 60.0).unwrap();
            s.tick_stage_transitions(1.0 / 60.0);
        }
        assert!(s.post_nrem3, "never reached the post-NREM3 NREM2");
        s.wake_up();
        assert!(!s.post_nrem3);
    }

    #[test]
    fn test_deprivation_rebounds_slow_wave_sleep() {
        let (_, normal, _, _, _) = night(0.62);
        let (_, deprived, _, _, _) = night(0.85);
        let (_, short, _, _, _) = night(0.4);
        assert!(deprived > normal + 0.05, "{deprived} vs {normal}");
        assert!(short < normal, "{short} vs {normal}");
    }

    #[test]
    fn test_no_transitions_during_wake() {
        let mut s = SleepState::default();
        s.tick_stage_transitions(1.0);
        assert_eq!(s.stage, SleepStage::Wake);
    }
}
