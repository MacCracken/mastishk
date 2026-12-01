//! Error types for mastishk.

use thiserror::Error;

/// Errors that can occur in neuroscience computations.
#[derive(Debug, Error)]
#[non_exhaustive]
pub enum MastishkError {
    /// Neurotransmitter level out of physiological range.
    #[error("neurotransmitter level out of range: {name} = {value} (expected {min}..={max})")]
    LevelOutOfRange {
        name: String,
        value: f32,
        min: f32,
        max: f32,
    },

    /// Invalid circuit configuration.
    #[error("invalid circuit: {0}")]
    InvalidCircuit(String),

    /// Sleep stage transition not valid.
    #[error("invalid sleep transition: {from:?} -> {to:?}")]
    InvalidSleepTransition { from: String, to: String },

    /// Negative time delta.
    #[error("negative time delta: {0}")]
    NegativeTimeDelta(f32),

    /// Invalid drug parameter.
    #[error("invalid drug parameter: {0}")]
    InvalidDrugParameter(String),

    /// Time delta is NaN or infinite.
    #[error("non-finite time delta: {0}")]
    NonFiniteTimeDelta(f32),
}

/// Validate that a time delta is finite and non-negative.
///
/// A NaN `dt` would otherwise propagate into every state variable, and an
/// infinite one saturates every exponential smoother in a single step.
#[inline]
pub(crate) fn validate_dt(dt: f32) -> Result<(), MastishkError> {
    if !dt.is_finite() {
        Err(MastishkError::NonFiniteTimeDelta(dt))
    } else if dt < 0.0 {
        Err(MastishkError::NegativeTimeDelta(dt))
    } else {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_validate_dt_accepts_zero_and_positive() {
        assert!(validate_dt(0.0).is_ok());
        assert!(validate_dt(1.0).is_ok());
        assert!(validate_dt(f32::MAX).is_ok());
    }

    #[test]
    fn test_validate_dt_rejects_negative() {
        assert!(matches!(
            validate_dt(-1.0),
            Err(MastishkError::NegativeTimeDelta(_))
        ));
    }

    #[test]
    fn test_validate_dt_rejects_non_finite() {
        for dt in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert!(matches!(
                validate_dt(dt),
                Err(MastishkError::NonFiniteTimeDelta(_))
            ));
        }
    }
}
