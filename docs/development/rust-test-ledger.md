# Rust-test ledger

> **The record, frozen at 2.0.1.** `scripts/rust_test_ledger.py` generated and gated it through 2.0.0, reading the
> Rust text; 2.0.1 retired the script with the text (audit T7), and the ledger stays as the port's record. Every
> test of the frozen Rust spec (`rust-old/`, mastishk 1.3.0) ports to a Cyrius test whose doc comment names it
> (`# rust <file>: <test>`), at its module's milestone. Nothing is deferred: a test not ported yet is one whose
> milestone hasn't come. The golden corpus (`tests/golden/`) checks every ported function on its grid besides.
> mastishk 1.3.0 has no doc tests; `examples/basic.rs` is ported at M8 as `docs/examples/basic.cyr`.

**325 Rust tests:** 325 ported; none left.

| Rust file | Tests | Ported | Due, unported | Later (milestone) |
|---|---:|---:|---:|---|
| `src/autonomic.rs` | 3 | 3 | 0 | — |
| `src/biochemistry.rs` | 7 | 7 | 0 | — |
| `src/brain.rs` | 24 | 24 | 0 | — |
| `src/bridge.rs` | 15 | 15 | 0 | — |
| `src/chronobiology.rs` | 16 | 16 | 0 | — |
| `src/circuit.rs` | 16 | 16 | 0 | — |
| `src/coupling.rs` | 20 | 20 | 0 | — |
| `src/dmn.rs` | 9 | 9 | 0 | — |
| `src/eeg.rs` | 4 | 4 | 0 | — |
| `src/error.rs` | 3 | 3 | 0 | — |
| `src/gut_brain.rs` | 3 | 3 | 0 | — |
| `src/hpa.rs` | 17 | 17 | 0 | — |
| `src/inflammation.rs` | 7 | 7 | 0 | — |
| `src/neurotransmitter.rs` | 12 | 12 | 0 | — |
| `src/pharmacology.rs` | 31 | 31 | 0 | — |
| `src/receptor.rs` | 19 | 19 | 0 | — |
| `src/regions.rs` | 30 | 30 | 0 | — |
| `src/sleep.rs` | 21 | 21 | 0 | — |
| `src/spiking.rs` | 32 | 32 | 0 | — |
| `tests/integration.rs` | 36 | 36 | 0 | — |
| **Total** | **325** | **325** | **0** | |

## Where each is ported

| Rust test | Cyrius test |
|---|---|
| `src/autonomic.rs` `test_default_parasympathetic_dominant` | `tests/autonomic.tcyr` `default_parasympathetic_dominant` |
| `src/autonomic.rs` `test_hrv_reflects_balance` | `tests/autonomic.tcyr` `hrv_reflects_balance` |
| `src/autonomic.rs` `test_serde_roundtrip` | `tests/autonomic.tcyr` `serde_roundtrip` |
| `src/biochemistry.rs` `test_apply_biochem_flux_full_blend` | `tests/biochemistry.tcyr` `apply_biochem_flux_full_blend` |
| `src/biochemistry.rs` `test_apply_biochem_flux_zero_blend` | `tests/biochemistry.tcyr` `apply_biochem_flux_zero_blend` |
| `src/biochemistry.rs` `test_compute_biochem_flux` | `tests/biochemistry.tcyr` `compute_biochem_flux` |
| `src/biochemistry.rs` `test_cortisol_kinetic` | `tests/biochemistry.tcyr` `cortisol_kinetic` |
| `src/biochemistry.rs` `test_default_precursors` | `tests/biochemistry.tcyr` `default_precursors` |
| `src/biochemistry.rs` `test_depleted_tryptophan_reduces_serotonin` | `tests/biochemistry.tcyr` `depleted_tryptophan_reduces_serotonin` |
| `src/biochemistry.rs` `test_melatonin_kinetic` | `tests/biochemistry.tcyr` `melatonin_kinetic` |
| `src/brain.rs` `test_all_values_finite_after_extended_simulation` | `tests/brain.tcyr` `all_values_finite_after_extended_simulation` |
| `src/brain.rs` `test_arousal_drops_during_sleep` | `tests/brain.tcyr` `arousal_drops_during_sleep` |
| `src/brain.rs` `test_circadian_drives_hpa_baseline` | `tests/brain.tcyr` `circadian_drives_hpa_baseline` |
| `src/brain.rs` `test_consumer_baseline_preserved` | `tests/brain.tcyr` `consumer_baseline_preserved` |
| `src/brain.rs` `test_default_creates_valid_state` | `tests/brain.tcyr` `default_creates_valid_state` |
| `src/brain.rs` `test_full_day_cycle` | `tests/brain.tcyr` `full_day_cycle` |
| `src/brain.rs` `test_loads_state_saved_before_modulation_field` | `tests/brain.tcyr` `loads_state_saved_before_modulation_field` |
| `src/brain.rs` `test_non_finite_dt_rejected_without_side_effects` | `tests/brain.tcyr` `non_finite_dt_rejected_without_side_effects` |
| `src/brain.rs` `test_outputs_independent_of_tick_rate` | `tests/brain.tcyr` `outputs_independent_of_tick_rate` |
| `src/brain.rs` `test_rem_silences_norepinephrine` | `tests/brain.tcyr` `rem_silences_norepinephrine` |
| `src/brain.rs` `test_rumination_drives_cortisol` | `tests/brain.tcyr` `rumination_drives_cortisol` |
| `src/brain.rs` `test_scale_odds` | `tests/brain.tcyr` `scale_odds` |
| `src/brain.rs` `test_serde_roundtrip` | `tests/brain.tcyr` `serde_roundtrip` |
| `src/brain.rs` `test_serotonin_synthesis_does_not_collapse` | `tests/brain.tcyr` `serotonin_synthesis_does_not_collapse` |
| `src/brain.rs` `test_sleep_rem_drives_ach_baseline` | `tests/brain.tcyr` `sleep_rem_drives_ach_baseline` |
| `src/brain.rs` `test_ssri_therapeutic_lag` | `tests/brain.tcyr` `ssri_therapeutic_lag` |
| `src/brain.rs` `test_stimulant_washout_restores_dopamine` | `tests/brain.tcyr` `stimulant_washout_restores_dopamine` |
| `src/brain.rs` `test_substepping_can_be_disabled` | `tests/brain.tcyr` `substepping_can_be_disabled` |
| `src/brain.rs` `test_synthesis_modifiers_move_steady_state` | `tests/brain.tcyr` `synthesis_modifiers_move_steady_state` |
| `src/brain.rs` `test_td_update_per_burst_independent_of_tick_rate` | `tests/brain.tcyr` `td_update_per_burst_independent_of_tick_rate` |
| `src/brain.rs` `test_tick_negative_dt_rejected` | `tests/brain.tcyr` `tick_negative_dt_rejected` |
| `src/brain.rs` `test_tick_no_panic` | `tests/brain.tcyr` `tick_no_panic` |
| `src/brain.rs` `test_tick_zero_dt` | `tests/brain.tcyr` `tick_zero_dt` |
| `src/brain.rs` `test_wake_up_anchors_car` | `tests/brain.tcyr` `wake_up_anchors_car` |
| `src/bridge.rs` `test_acetylcholine_focus` | `tests/bridge.tcyr` `acetylcholine_focus` |
| `src/bridge.rs` `test_allostatic_load_fraction` | `tests/bridge.tcyr` `allostatic_load_fraction` |
| `src/bridge.rs` `test_brain_mood_modifiers_all_finite` | `tests/bridge.tcyr` `brain_mood_modifiers_all_finite` |
| `src/bridge.rs` `test_brain_mood_modifiers_serde_roundtrip` | `tests/bridge.tcyr` `brain_mood_modifiers_serde_roundtrip` |
| `src/bridge.rs` `test_cortisol_stress_amplifier_range` | `tests/bridge.tcyr` `cortisol_stress_amplifier_range` |
| `src/bridge.rs` `test_dopamine_reward_sensitivity` | `tests/bridge.tcyr` `dopamine_reward_sensitivity` |
| `src/bridge.rs` `test_endorphin_pain_dampening_range` | `tests/bridge.tcyr` `endorphin_pain_dampening_range` |
| `src/bridge.rs` `test_gaba_glutamate_anxiety` | `tests/bridge.tcyr` `gaba_glutamate_anxiety` |
| `src/bridge.rs` `test_meditation_regulation_boost_range` | `tests/bridge.tcyr` `meditation_regulation_boost_range` |
| `src/bridge.rs` `test_melatonin_sleep_pressure` | `tests/bridge.tcyr` `melatonin_sleep_pressure` |
| `src/bridge.rs` `test_norepinephrine_arousal` | `tests/bridge.tcyr` `norepinephrine_arousal` |
| `src/bridge.rs` `test_rumination_stress_input` | `tests/bridge.tcyr` `rumination_stress_input` |
| `src/bridge.rs` `test_serotonin_mood_effect_range` | `tests/bridge.tcyr` `serotonin_mood_effect_range` |
| `src/bridge.rs` `test_sleep_debt_energy_penalty` | `tests/bridge.tcyr` `sleep_debt_energy_penalty` |
| `src/bridge.rs` `test_sleep_stage_recovery_rate` | `tests/bridge.tcyr` `sleep_stage_recovery_rate` |
| `src/chronobiology.rs` `test_alertness` | `tests/chronobiology.tcyr` `alertness` |
| `src/chronobiology.rs` `test_car_follows_wake_time` | `tests/chronobiology.tcyr` `car_follows_wake_time` |
| `src/chronobiology.rs` `test_car_rise_and_timing` | `tests/chronobiology.tcyr` `car_rise_and_timing` |
| `src/chronobiology.rs` `test_cortisol_peaks_morning` | `tests/chronobiology.tcyr` `cortisol_peaks_morning` |
| `src/chronobiology.rs` `test_light_suppresses_melatonin` | `tests/chronobiology.tcyr` `light_suppresses_melatonin` |
| `src/chronobiology.rs` `test_melatonin_near_zero_by_day` | `tests/chronobiology.tcyr` `melatonin_near_zero_by_day` |
| `src/chronobiology.rs` `test_melatonin_peaks_at_night` | `tests/chronobiology.tcyr` `melatonin_peaks_at_night` |
| `src/chronobiology.rs` `test_negative_dt_rejected` | `tests/chronobiology.tcyr` `negative_dt_rejected` |
| `src/chronobiology.rs` `test_negative_phase_wraps_into_range` | `tests/chronobiology.tcyr` `negative_phase_wraps_into_range` |
| `src/chronobiology.rs` `test_phase_wraps_at_24` | `tests/chronobiology.tcyr` `phase_wraps_at_24` |
| `src/chronobiology.rs` `test_serde_roundtrip` | `tests/chronobiology.tcyr` `serde_roundtrip` |
| `src/chronobiology.rs` `test_temperature_curve_range` | `tests/chronobiology.tcyr` `temperature_curve_range` |
| `src/chronobiology.rs` `test_temperature_nadir_before_wake` | `tests/chronobiology.tcyr` `temperature_nadir_before_wake` |
| `src/chronobiology.rs` `test_tick_advances_phase` | `tests/chronobiology.tcyr` `tick_advances_phase` |
| `src/chronobiology.rs` `test_waveforms_are_continuous` | `tests/chronobiology.tcyr` `waveforms_are_continuous` |
| `src/chronobiology.rs` `test_wrap_24_matches_rem_euclid` | `tests/chronobiology.tcyr` `wrap_24_matches_rem_euclid` |
| `src/circuit.rs` `test_activation` | `tests/circuit.tcyr` `activation` |
| `src/circuit.rs` `test_circuit_excitation` | `tests/circuit.tcyr` `circuit_excitation` |
| `src/circuit.rs` `test_circuit_inhibition` | `tests/circuit.tcyr` `circuit_inhibition` |
| `src/circuit.rs` `test_empty_circuit_tick` | `tests/circuit.tcyr` `empty_circuit_tick` |
| `src/circuit.rs` `test_hand_built_invalid_synapse_ignored` | `tests/circuit.tcyr` `hand_built_invalid_synapse_ignored` |
| `src/circuit.rs` `test_hebbian_preserves_sign` | `tests/circuit.tcyr` `hebbian_preserves_sign` |
| `src/circuit.rs` `test_hebbian_zero_weight_takes_source_sign` | `tests/circuit.tcyr` `hebbian_zero_weight_takes_source_sign` |
| `src/circuit.rs` `test_large_circuit_uses_heap_path` | `tests/circuit.tcyr` `large_circuit_uses_heap_path` |
| `src/circuit.rs` `test_negative_dt_rejected` | `tests/circuit.tcyr` `negative_dt_rejected` |
| `src/circuit.rs` `test_out_of_bounds_synapse_rejected` | `tests/circuit.tcyr` `out_of_bounds_synapse_rejected` |
| `src/circuit.rs` `test_population_tick` | `tests/circuit.tcyr` `population_tick` |
| `src/circuit.rs` `test_serde_roundtrip` | `tests/circuit.tcyr` `serde_roundtrip` |
| `src/circuit.rs` `test_tick_with_gain_amplifies` | `tests/circuit.tcyr` `tick_with_gain_amplifies` |
| `src/circuit.rs` `test_tick_with_gain_negative_dt_rejected` | `tests/circuit.tcyr` `tick_with_gain_negative_dt_rejected` |
| `src/circuit.rs` `test_tick_with_gain_one_equals_tick` | `tests/circuit.tcyr` `tick_with_gain_one_equals_tick` |
| `src/circuit.rs` `test_zero_tau_is_finite` | `tests/circuit.tcyr` `zero_tau_is_finite` |
| `src/coupling.rs` `test_apply_arousal_circuit_coupling` | `tests/coupling.tcyr` `apply_arousal_circuit_coupling` |
| `src/coupling.rs` `test_apply_sleep_nt_coupling_converges` | `tests/coupling.tcyr` `apply_sleep_nt_coupling_converges` |
| `src/coupling.rs` `test_circadian_hpa_tracks_morning` | `tests/coupling.tcyr` `circadian_hpa_tracks_morning` |
| `src/coupling.rs` `test_circadian_hpa_tracks_night` | `tests/coupling.tcyr` `circadian_hpa_tracks_night` |
| `src/coupling.rs` `test_circuit_gain_clamped_high` | `tests/coupling.tcyr` `circuit_gain_clamped_high` |
| `src/coupling.rs` `test_circuit_gain_clamped_low` | `tests/coupling.tcyr` `circuit_gain_clamped_low` |
| `src/coupling.rs` `test_circuit_gain_default_params` | `tests/coupling.tcyr` `circuit_gain_default_params` |
| `src/coupling.rs` `test_composite_arousal_asleep_nrem` | `tests/coupling.tcyr` `composite_arousal_asleep_nrem` |
| `src/coupling.rs` `test_composite_arousal_asleep_rem` | `tests/coupling.tcyr` `composite_arousal_asleep_rem` |
| `src/coupling.rs` `test_composite_arousal_awake` | `tests/coupling.tcyr` `composite_arousal_awake` |
| `src/coupling.rs` `test_composite_stress` | `tests/coupling.tcyr` `composite_stress` |
| `src/coupling.rs` `test_composite_stress_high_components` | `tests/coupling.tcyr` `composite_stress_high_components` |
| `src/coupling.rs` `test_dmn_hpa_above_threshold_stresses` | `tests/coupling.tcyr` `dmn_hpa_above_threshold_stresses` |
| `src/coupling.rs` `test_dmn_hpa_below_threshold_no_stress` | `tests/coupling.tcyr` `dmn_hpa_below_threshold_no_stress` |
| `src/coupling.rs` `test_dmn_hpa_reduces_feedback_gain` | `tests/coupling.tcyr` `dmn_hpa_reduces_feedback_gain` |
| `src/coupling.rs` `test_dmn_hpa_restores_feedback` | `tests/coupling.tcyr` `dmn_hpa_restores_feedback` |
| `src/coupling.rs` `test_sleep_nt_coupling_negative_dt` | `tests/coupling.tcyr` `sleep_nt_coupling_negative_dt` |
| `src/coupling.rs` `test_sleep_nt_targets_nrem3` | `tests/coupling.tcyr` `sleep_nt_targets_nrem3` |
| `src/coupling.rs` `test_sleep_nt_targets_rem` | `tests/coupling.tcyr` `sleep_nt_targets_rem` |
| `src/coupling.rs` `test_sleep_nt_targets_wake` | `tests/coupling.tcyr` `sleep_nt_targets_wake` |
| `src/dmn.rs` `test_meditation_depth_fades` | `tests/dmn.tcyr` `meditation_depth_fades` |
| `src/dmn.rs` `test_meditation_suppresses_dmn` | `tests/dmn.tcyr` `meditation_suppresses_dmn` |
| `src/dmn.rs` `test_negative_dt_rejected` | `tests/dmn.tcyr` `negative_dt_rejected` |
| `src/dmn.rs` `test_rest_activates_dmn` | `tests/dmn.tcyr` `rest_activates_dmn` |
| `src/dmn.rs` `test_rumination` | `tests/dmn.tcyr` `rumination` |
| `src/dmn.rs` `test_rumination_decays_with_positive_valence` | `tests/dmn.tcyr` `rumination_decays_with_positive_valence` |
| `src/dmn.rs` `test_self_referential` | `tests/dmn.tcyr` `self_referential` |
| `src/dmn.rs` `test_serde_roundtrip` | `tests/dmn.tcyr` `serde_roundtrip` |
| `src/dmn.rs` `test_task_engagement_suppresses_dmn` | `tests/dmn.tcyr` `task_engagement_suppresses_dmn` |
| `src/eeg.rs` `test_default_alpha_dominant` | `tests/eeg.tcyr` `default_alpha_dominant` |
| `src/eeg.rs` `test_serde_roundtrip` | `tests/eeg.tcyr` `serde_roundtrip` |
| `src/eeg.rs` `test_tick_toward_converges` | `tests/eeg.tcyr` `tick_toward_converges` |
| `src/eeg.rs` `test_total_power` | `tests/eeg.tcyr` `total_power` |
| `src/error.rs` `test_validate_dt_accepts_zero_and_positive` | `tests/error.tcyr` `accepts_zero_and_positive` |
| `src/error.rs` `test_validate_dt_rejects_negative` | `tests/error.tcyr` `rejects_negative` |
| `src/error.rs` `test_validate_dt_rejects_non_finite` | `tests/error.tcyr` `rejects_non_finite` |
| `src/gut_brain.rs` `test_central_serotonin_modifier_range` | `tests/gut_brain.tcyr` `central_serotonin_modifier_range` |
| `src/gut_brain.rs` `test_serde_roundtrip` | `tests/gut_brain.tcyr` `serde_roundtrip` |
| `src/gut_brain.rs` `test_vagal_stress_buffer` | `tests/gut_brain.tcyr` `vagal_stress_buffer` |
| `src/hpa.rs` `test_acute_response_timing_and_recovery` | `tests/hpa.tcyr` `acute_response_timing_and_recovery` |
| `src/hpa.rs` `test_allostatic_load` | `tests/hpa.tcyr` `allostatic_load` |
| `src/hpa.rs` `test_allostatic_load_recovers` | `tests/hpa.tcyr` `allostatic_load_recovers` |
| `src/hpa.rs` `test_cortisol_half_life` | `tests/hpa.tcyr` `cortisol_half_life` |
| `src/hpa.rs` `test_decay_helper` | `tests/hpa.tcyr` `decay_helper` |
| `src/hpa.rs` `test_default_kinetics_match_documented_values` | `tests/hpa.tcyr` `default_kinetics_match_documented_values` |
| `src/hpa.rs` `test_degenerate_kinetics_stay_finite` | `tests/hpa.tcyr` `degenerate_kinetics_stay_finite` |
| `src/hpa.rs` `test_is_chronic` | `tests/hpa.tcyr` `is_chronic` |
| `src/hpa.rs` `test_is_stressed` | `tests/hpa.tcyr` `is_stressed` |
| `src/hpa.rs` `test_negative_dt_rejected` | `tests/hpa.tcyr` `negative_dt_rejected` |
| `src/hpa.rs` `test_negative_feedback` | `tests/hpa.tcyr` `negative_feedback` |
| `src/hpa.rs` `test_old_save_gets_default_kinetics` | `tests/hpa.tcyr` `old_save_gets_default_kinetics` |
| `src/hpa.rs` `test_scaled_load_timescales_for_games` | `tests/hpa.tcyr` `scaled_load_timescales_for_games` |
| `src/hpa.rs` `test_serde_roundtrip` | `tests/hpa.tcyr` `serde_roundtrip` |
| `src/hpa.rs` `test_single_stressor_is_not_chronic` | `tests/hpa.tcyr` `single_stressor_is_not_chronic` |
| `src/hpa.rs` `test_stress_response` | `tests/hpa.tcyr` `stress_response` |
| `src/hpa.rs` `test_sustained_stress_graded_not_pinned` | `tests/hpa.tcyr` `sustained_stress_graded_not_pinned` |
| `src/inflammation.rs` `test_default_low_inflammation` | `tests/inflammation.tcyr` `default_low_inflammation` |
| `src/inflammation.rs` `test_infection_raises_cytokines` | `tests/inflammation.tcyr` `infection_raises_cytokines` |
| `src/inflammation.rs` `test_inflammation_decays` | `tests/inflammation.tcyr` `inflammation_decays` |
| `src/inflammation.rs` `test_resting_state_has_no_sickness` | `tests/inflammation.tcyr` `resting_state_has_no_sickness` |
| `src/inflammation.rs` `test_serde_roundtrip` | `tests/inflammation.tcyr` `serde_roundtrip` |
| `src/inflammation.rs` `test_time_course_hours_not_seconds` | `tests/inflammation.tcyr` `time_course_hours_not_seconds` |
| `src/inflammation.rs` `test_tryptophan_depletion` | `tests/inflammation.tcyr` `tryptophan_depletion` |
| `src/neurotransmitter.rs` `test_arousal_boundary_clamp` | `tests/neurotransmitter.tcyr` `arousal_boundary_clamp` |
| `src/neurotransmitter.rs` `test_inhibition_ratio_zero_glutamate` | `tests/neurotransmitter.tcyr` `inhibition_ratio_zero_glutamate` |
| `src/neurotransmitter.rs` `test_negative_dt_rejected` | `tests/neurotransmitter.tcyr` `negative_dt_rejected` |
| `src/neurotransmitter.rs` `test_plasticity_rate` | `tests/neurotransmitter.tcyr` `plasticity_rate` |
| `src/neurotransmitter.rs` `test_profile_default` | `tests/neurotransmitter.tcyr` `profile_default` |
| `src/neurotransmitter.rs` `test_reward_sensitivity` | `tests/neurotransmitter.tcyr` `reward_sensitivity` |
| `src/neurotransmitter.rs` `test_serde_roundtrip` | `tests/neurotransmitter.tcyr` `serde_roundtrip` |
| `src/neurotransmitter.rs` `test_stimulate_clamps` | `tests/neurotransmitter.tcyr` `stimulate_clamps` |
| `src/neurotransmitter.rs` `test_tick_all` | `tests/neurotransmitter.tcyr` `tick_all` |
| `src/neurotransmitter.rs` `test_tick_toward_baseline` | `tests/neurotransmitter.tcyr` `tick_toward_baseline` |
| `src/neurotransmitter.rs` `test_transmitter_at_baseline` | `tests/neurotransmitter.tcyr` `transmitter_at_baseline` |
| `src/neurotransmitter.rs` `test_zero_dt_is_noop` | `tests/neurotransmitter.tcyr` `zero_dt_is_noop` |
| `src/pharmacology.rs` `test_agonist_effect_independent_of_tick_rate` | `tests/pharmacology.tcyr` `agonist_effect_independent_of_tick_rate` |
| `src/pharmacology.rs` `test_amphetamine_releases_ne_more_potently_than_da` | `tests/pharmacology.tcyr` `amphetamine_releases_ne_more` |
| `src/pharmacology.rs` `test_benzodiazepine_sets_gaba_pam` | `tests/pharmacology.tcyr` `benzodiazepine_sets_gaba_pam` |
| `src/pharmacology.rs` `test_chronic_antagonist_rebound` | `tests/pharmacology.tcyr` `chronic_antagonist_rebound` |
| `src/pharmacology.rs` `test_chronic_ssri_desensitizes_serotonin_receptors` | `tests/pharmacology.tcyr` `chronic_ssri_desensitizes` |
| `src/pharmacology.rs` `test_clearance_floor_holds_across_drugs` | `tests/pharmacology.tcyr` `clearance_floor_holds_across_drugs` |
| `src/pharmacology.rs` `test_custom_clearance_preserved_through_drug_course` | `tests/pharmacology.tcyr` `custom_clearance_preserved` |
| `src/pharmacology.rs` `test_degenerate_profiles_stay_finite` | `tests/pharmacology.tcyr` `degenerate_profiles_stay_finite` |
| `src/pharmacology.rs` `test_drug_elimination_restores_clearance` | `tests/pharmacology.tcyr` `drug_elimination_restores_clearance` |
| `src/pharmacology.rs` `test_effects_fully_removed_after_washout` | `tests/pharmacology.tcyr` `effects_fully_removed_after_washout` |
| `src/pharmacology.rs` `test_empty_pharmacology_is_noop` | `tests/pharmacology.tcyr` `empty_pharmacology_is_noop` |
| `src/pharmacology.rs` `test_hill_equation_at_ec50` | `tests/pharmacology.tcyr` `hill_at_ec50` |
| `src/pharmacology.rs` `test_hill_equation_high_concentration` | `tests/pharmacology.tcyr` `hill_high_concentration` |
| `src/pharmacology.rs` `test_hill_equation_matches_classic_form_and_never_nan` | `tests/pharmacology.tcyr` `hill_matches_classic_form` |
| `src/pharmacology.rs` `test_hill_equation_steep_curve` | `tests/pharmacology.tcyr` `hill_steep_curve` |
| `src/pharmacology.rs` `test_hill_equation_zero_concentration` | `tests/pharmacology.tcyr` `hill_zero_concentration` |
| `src/pharmacology.rs` `test_legacy_save_mid_drug_restores_clearance` | `tests/pharmacology.tcyr` `legacy_save_mid_drug_restores_clearance` |
| `src/pharmacology.rs` `test_methylphenidate_net_at_least_dat` | `tests/pharmacology.tcyr` `methylphenidate_net_at_least_dat` |
| `src/pharmacology.rs` `test_negative_dt_rejected` | `tests/pharmacology.tcyr` `pharmacology_negative_dt_rejected` |
| `src/pharmacology.rs` `test_pk_absorption_phase` | `tests/pharmacology.tcyr` `pk_absorption_phase` |
| `src/pharmacology.rs` `test_pk_degenerate_profiles` | `tests/pharmacology.tcyr` `pk_degenerate_profiles` |
| `src/pharmacology.rs` `test_pk_elimination_to_negligible` | `tests/pharmacology.tcyr` `pk_elimination_to_negligible` |
| `src/pharmacology.rs` `test_pk_peak_and_elimination` | `tests/pharmacology.tcyr` `pk_peak_and_elimination` |
| `src/pharmacology.rs` `test_pk_peak_is_at_tmax` | `tests/pharmacology.tcyr` `pk_peak_is_at_tmax` |
| `src/pharmacology.rs` `test_preset_constructors` | `tests/pharmacology.tcyr` `preset_constructors` |
| `src/pharmacology.rs` `test_repeat_doses_sum_concentration` | `tests/pharmacology.tcyr` `repeat_doses_sum_concentration` |
| `src/pharmacology.rs` `test_serde_roundtrip` | `tests/pharmacology.tcyr` `pharmacology_serde_roundtrip` |
| `src/pharmacology.rs` `test_solve_rate_ratio` | `tests/pharmacology.tcyr` `solve_rate_ratio` |
| `src/pharmacology.rs` `test_ssri_raises_steady_state_serotonin` | `tests/pharmacology.tcyr` `ssri_raises_steady_state_serotonin` |
| `src/pharmacology.rs` `test_ssri_reduces_serotonin_clearance` | `tests/pharmacology.tcyr` `ssri_reduces_serotonin_clearance` |
| `src/pharmacology.rs` `test_stimulant_raises_dopamine_baseline` | `tests/pharmacology.tcyr` `stimulant_raises_dopamine_baseline` |
| `src/receptor.rs` `test_antagonist_upregulates_above_baseline` | `tests/receptor.tcyr` `antagonist_upregulates_above_baseline` |
| `src/receptor.rs` `test_availability_clamped` | `tests/receptor.tcyr` `availability_clamped` |
| `src/receptor.rs` `test_crossing_baseline_within_one_step` | `tests/receptor.tcyr` `crossing_baseline_within_one_step` |
| `src/receptor.rs` `test_degenerate_time_constants_are_finite` | `tests/receptor.tcyr` `degenerate_time_constants_are_finite` |
| `src/receptor.rs` `test_desensitization_under_chronic_agonist` | `tests/receptor.tcyr` `desensitization_under_chronic_agonist` |
| `src/receptor.rs` `test_large_dt_matches_fine_steps` | `tests/receptor.tcyr` `large_dt_matches_fine_steps` |
| `src/receptor.rs` `test_negative_dt_rejected` | `tests/receptor.tcyr` `negative_dt_rejected` |
| `src/receptor.rs` `test_net_occupancy` | `tests/receptor.tcyr` `net_occupancy` |
| `src/receptor.rs` `test_occupancies_add_clamps` | `tests/receptor.tcyr` `occupancies_add_clamps` |
| `src/receptor.rs` `test_occupancies_add_floor_at_zero` | `tests/receptor.tcyr` `occupancies_add_floor_at_zero` |
| `src/receptor.rs` `test_quiescent_map_is_untouched` | `tests/receptor.tcyr` `quiescent_map_is_untouched` |
| `src/receptor.rs` `test_receptor_map_default_all_available` | `tests/receptor.tcyr` `receptor_map_default_all_available` |
| `src/receptor.rs` `test_receptor_map_get` | `tests/receptor.tcyr` `receptor_map_get` |
| `src/receptor.rs` `test_receptor_map_tick_all` | `tests/receptor.tcyr` `receptor_map_tick_all` |
| `src/receptor.rs` `test_receptor_state_at_baseline` | `tests/receptor.tcyr` `receptor_state_at_baseline` |
| `src/receptor.rs` `test_serde_roundtrip` | `tests/receptor.tcyr` `receptor_map_serde_roundtrip` |
| `src/receptor.rs` `test_upregulation_does_not_apply_when_above_baseline` | `tests/receptor.tcyr` `upregulation_not_above_baseline` |
| `src/receptor.rs` `test_upregulation_on_withdrawal` | `tests/receptor.tcyr` `upregulation_on_withdrawal` |
| `src/receptor.rs` `test_zero_occupancy_maintains_baseline` | `tests/receptor.tcyr` `zero_occupancy_maintains_baseline` |
| `src/regions.rs` `test_amygdala_activation_decays` | `tests/regions.tcyr` `amygdala_activation_decays` |
| `src/regions.rs` `test_amygdala_fear_conditioning` | `tests/regions.tcyr` `amygdala_fear_conditioning` |
| `src/regions.rs` `test_amygdala_habituation_reduces_effective_threat` | `tests/regions.tcyr` `amygdala_habituation_reduces_effective_threat` |
| `src/regions.rs` `test_amygdala_serde_roundtrip` | `tests/regions.tcyr` `amygdala_serde_roundtrip` |
| `src/regions.rs` `test_amygdala_threat_spikes_activation` | `tests/regions.tcyr` `amygdala_threat_spikes_activation` |
| `src/regions.rs` `test_basal_ganglia_action_selection` | `tests/regions.tcyr` `basal_ganglia_action_selection` |
| `src/regions.rs` `test_basal_ganglia_habit_strengthens_on_positive_rpe` | `tests/regions.tcyr` `basal_ganglia_habit_strengthens_on_positive_rpe` |
| `src/regions.rs` `test_basal_ganglia_is_habitual` | `tests/regions.tcyr` `basal_ganglia_is_habitual` |
| `src/regions.rs` `test_basal_ganglia_reward_updates_prediction` | `tests/regions.tcyr` `basal_ganglia_reward_updates_prediction` |
| `src/regions.rs` `test_basal_ganglia_serde_roundtrip` | `tests/regions.tcyr` `basal_ganglia_serde_roundtrip` |
| `src/regions.rs` `test_cerebellum_coordination_derived` | `tests/regions.tcyr` `cerebellum_coordination_derived` |
| `src/regions.rs` `test_cerebellum_error_decays` | `tests/regions.tcyr` `cerebellum_error_decays` |
| `src/regions.rs` `test_cerebellum_motor_output_quality` | `tests/regions.tcyr` `cerebellum_motor_output_quality` |
| `src/regions.rs` `test_cerebellum_practice_improves` | `tests/regions.tcyr` `cerebellum_practice_improves` |
| `src/regions.rs` `test_cerebellum_serde_roundtrip` | `tests/regions.tcyr` `cerebellum_serde_roundtrip` |
| `src/regions.rs` `test_hippocampus_context_quality` | `tests/regions.tcyr` `hippocampus_context_quality` |
| `src/regions.rs` `test_hippocampus_encode_boosts_strength` | `tests/regions.tcyr` `hippocampus_encode_boosts_strength` |
| `src/regions.rs` `test_hippocampus_memory_formation_rate` | `tests/regions.tcyr` `hippocampus_memory_formation_rate` |
| `src/regions.rs` `test_hippocampus_serde_roundtrip` | `tests/regions.tcyr` `hippocampus_serde_roundtrip` |
| `src/regions.rs` `test_pfc_default` | `tests/regions.tcyr` `pfc_default` |
| `src/regions.rs` `test_pfc_exert_control_increases_fatigue` | `tests/regions.tcyr` `pfc_exert_control_increases_fatigue` |
| `src/regions.rs` `test_pfc_fatigue_recovers` | `tests/regions.tcyr` `pfc_fatigue_recovers` |
| `src/regions.rs` `test_pfc_impulse_control` | `tests/regions.tcyr` `pfc_impulse_control` |
| `src/regions.rs` `test_pfc_negative_dt` | `tests/regions.tcyr` `pfc_negative_dt` |
| `src/regions.rs` `test_pfc_serde_roundtrip` | `tests/regions.tcyr` `pfc_serde_roundtrip` |
| `src/regions.rs` `test_pfc_working_memory_capped` | `tests/regions.tcyr` `pfc_working_memory_capped` |
| `src/regions.rs` `test_reward_circuit_decays` | `tests/regions.tcyr` `reward_circuit_decays` |
| `src/regions.rs` `test_reward_circuit_serde_roundtrip` | `tests/regions.tcyr` `reward_circuit_serde_roundtrip` |
| `src/regions.rs` `test_reward_cue_activates_vta` | `tests/regions.tcyr` `reward_cue_activates_vta` |
| `src/regions.rs` `test_reward_provides_satiation` | `tests/regions.tcyr` `reward_provides_satiation` |
| `src/sleep.rs` `test_adenosine_clears_during_sleep` | `tests/sleep.tcyr` `adenosine_clears_during_sleep` |
| `src/sleep.rs` `test_consolidation_rate` | `tests/sleep.tcyr` `consolidation_rate` |
| `src/sleep.rs` `test_default_is_awake` | `tests/sleep.tcyr` `default_is_awake` |
| `src/sleep.rs` `test_deprivation_rebounds_slow_wave_sleep` | `tests/sleep.tcyr` `deprivation_rebounds_slow_wave_sleep` |
| `src/sleep.rs` `test_fall_asleep_transitions_to_nrem1` | `tests/sleep.tcyr` `fall_asleep_transitions_to_nrem1` |
| `src/sleep.rs` `test_full_night_completes_cycles` | `tests/sleep.tcyr` `full_night_completes_cycles` |
| `src/sleep.rs` `test_is_asleep_stages` | `tests/sleep.tcyr` `is_asleep_stages` |
| `src/sleep.rs` `test_negative_dt_rejected` | `tests/sleep.tcyr` `negative_dt_rejected` |
| `src/sleep.rs` `test_night_architecture_matches_norms` | `tests/sleep.tcyr` `night_architecture_matches_norms` |
| `src/sleep.rs` `test_no_transitions_during_wake` | `tests/sleep.tcyr` `no_transitions_during_wake` |
| `src/sleep.rs` `test_nrem3_returns_to_nrem2_before_rem` | `tests/sleep.tcyr` `nrem3_returns_to_nrem2_before_rem` |
| `src/sleep.rs` `test_one_long_step_matches_many_short_steps` | `tests/sleep.tcyr` `one_long_step_matches_many_short_steps` |
| `src/sleep.rs` `test_post_nrem3_flag_resets` | `tests/sleep.tcyr` `post_nrem3_flag_resets` |
| `src/sleep.rs` `test_recovery_multiplier` | `tests/sleep.tcyr` `recovery_multiplier` |
| `src/sleep.rs` `test_serde_roundtrip` | `tests/sleep.tcyr` `serde_roundtrip` |
| `src/sleep.rs` `test_sleep_debt_accumulates_during_wake` | `tests/sleep.tcyr` `sleep_debt_accumulates_during_wake` |
| `src/sleep.rs` `test_sleep_pressure_rises` | `tests/sleep.tcyr` `sleep_pressure_rises` |
| `src/sleep.rs` `test_stage_transitions_ignore_non_finite_dt` | `tests/sleep.tcyr` `stage_transitions_ignore_non_finite_dt` |
| `src/sleep.rs` `test_total_sleep_accumulates` | `tests/sleep.tcyr` `total_sleep_accumulates` |
| `src/sleep.rs` `test_ultradian_cycle_progresses` | `tests/sleep.tcyr` `ultradian_cycle_progresses` |
| `src/sleep.rs` `test_wake_up_transitions_to_wake` | `tests/sleep.tcyr` `wake_up_transitions_to_wake` |
| `src/spiking.rs` `test_bcm_threshold_slides_and_sign_flips` | `tests/spiking.tcyr` `bcm_threshold_slides_and_sign_flips` |
| `src/spiking.rs` `test_clock_keeps_precision_after_hours` | `tests/spiking.tcyr` `clock_keeps_precision_after_hours` |
| `src/spiking.rs` `test_driven_recurrent_network_stays_active` | `tests/spiking.tcyr` `driven_recurrent_network_stays_active` |
| `src/spiking.rs` `test_external_input_adds_to_synaptic_input` | `tests/spiking.tcyr` `external_input_adds_to_synaptic_input` |
| `src/spiking.rs` `test_external_input_drives_tonic_firing` | `tests/spiking.tcyr` `external_input_drives_tonic_firing` |
| `src/spiking.rs` `test_external_input_matches_standalone_neuron` | `tests/spiking.tcyr` `external_input_matches_standalone_neuron` |
| `src/spiking.rs` `test_external_inputs_survive_serde` | `tests/spiking.tcyr` `external_inputs_survive_serde` |
| `src/spiking.rs` `test_in_flight_spikes_survive_serde` | `tests/spiking.tcyr` `in_flight_spikes_survive_serde` |
| `src/spiking.rs` `test_input_on_directly_pushed_neuron` | `tests/spiking.tcyr` `input_on_directly_pushed_neuron` |
| `src/spiking.rs` `test_input_validation` | `tests/spiking.tcyr` `input_validation` |
| `src/spiking.rs` `test_izhikevich_huge_dt_terminates` | `tests/spiking.tcyr` `izhikevich_huge_dt_terminates` |
| `src/spiking.rs` `test_izhikevich_no_spike_without_input` | `tests/spiking.tcyr` `izhikevich_no_spike_without_input` |
| `src/spiking.rs` `test_izhikevich_presets` | `tests/spiking.tcyr` `izhikevich_presets` |
| `src/spiking.rs` `test_izhikevich_rs_spikes` | `tests/spiking.tcyr` `izhikevich_rs_spikes` |
| `src/spiking.rs` `test_izhikevich_substeps_match_manual_steps` | `tests/spiking.tcyr` `izhikevich_substeps_match_manual_steps` |
| `src/spiking.rs` `test_lif_exact_step_is_stable_for_large_dt` | `tests/spiking.tcyr` `lif_exact_step_is_stable_for_large_dt` |
| `src/spiking.rs` `test_lif_no_spike_without_input` | `tests/spiking.tcyr` `lif_no_spike_without_input` |
| `src/spiking.rs` `test_lif_old_save_gets_default_refractory` | `tests/spiking.tcyr` `lif_old_save_gets_default_refractory` |
| `src/spiking.rs` `test_lif_refractory_caps_rate` | `tests/spiking.tcyr` `lif_refractory_caps_rate` |
| `src/spiking.rs` `test_lif_refractory_holds_reset_and_splits_step` | `tests/spiking.tcyr` `lif_refractory_holds_reset_and_splits_step` |
| `src/spiking.rs` `test_lif_spikes` | `tests/spiking.tcyr` `lif_spikes` |
| `src/spiking.rs` `test_network_invalid_synapse` | `tests/spiking.tcyr` `network_invalid_synapse` |
| `src/spiking.rs` `test_network_negative_dt_rejected` | `tests/spiking.tcyr` `network_negative_dt_rejected` |
| `src/spiking.rs` `test_network_tolerates_directly_pushed_neurons_and_bad_synapses` | `tests/spiking.tcyr` `network_tolerates_directly_pushed_neurons_and_bad_synapses` |
| `src/spiking.rs` `test_overlapping_spikes_all_delivered` | `tests/spiking.tcyr` `overlapping_spikes_all_delivered` |
| `src/spiking.rs` `test_serde_roundtrip` | `tests/spiking.tcyr` `serde_roundtrip` |
| `src/spiking.rs` `test_spiking_network_propagates` | `tests/spiking.tcyr` `spiking_network_propagates` |
| `src/spiking.rs` `test_spiking_neuron_enum` | `tests/spiking.tcyr` `spiking_neuron_enum` |
| `src/spiking.rs` `test_stdp_never_flips_sign` | `tests/spiking.tcyr` `stdp_never_flips_sign` |
| `src/spiking.rs` `test_stdp_pair_counted_once` | `tests/spiking.tcyr` `stdp_pair_counted_once` |
| `src/spiking.rs` `test_stdp_strengthens_causal` | `tests/spiking.tcyr` `stdp_strengthens_causal` |
| `src/spiking.rs` `test_zero_delay_spike_is_delivered` | `tests/spiking.tcyr` `zero_delay_spike_is_delivered` |
| `tests/integration.rs` `test_age_dopamine_decline` | `tests/brain.tcyr` `age_dopamine_decline` |
| `tests/integration.rs` `test_age_pfc_maturation_curve` | `tests/brain.tcyr` `age_pfc_maturation_curve` |
| `tests/integration.rs` `test_autonomic_responds_to_threat_in_brain` | `tests/brain.tcyr` `autonomic_responds_to_threat_in_brain` |
| `tests/integration.rs` `test_benzodiazepine_amplifies_gaba_in_circuit` | `tests/brain.tcyr` `benzodiazepine_amplifies_gaba_in_circuit` |
| `tests/integration.rs` `test_brain_mood_modifiers_all_fields_finite` | `tests/bridge.tcyr` `brain_mood_modifiers_all_fields_finite` |
| `tests/integration.rs` `test_brain_state_serde_roundtrip` | `tests/brain.tcyr` `brain_state_serde_roundtrip` |
| `tests/integration.rs` `test_circadian_state_serde_roundtrip` | `tests/chronobiology.tcyr` `serde_roundtrip` |
| `tests/integration.rs` `test_circuit_serde_roundtrip` | `tests/circuit.tcyr` `circuit_serde_roundtrip` |
| `tests/integration.rs` `test_dmn_state_serde_roundtrip` | `tests/dmn.tcyr` `serde_roundtrip` |
| `tests/integration.rs` `test_drug_with_brain_state_stability_24hr` | `tests/brain.tcyr` `drug_with_brain_state_stability_24hr` |
| `tests/integration.rs` `test_eeg_delta_dominant_during_nrem3` | `tests/brain.tcyr` `eeg_delta_dominant_during_nrem3` |
| `tests/integration.rs` `test_error_display_invalid_circuit` | `tests/error.tcyr` `display_invalid_circuit` |
| `tests/integration.rs` `test_error_display_invalid_sleep_transition` | `tests/error.tcyr` `display_invalid_sleep_transition` |
| `tests/integration.rs` `test_error_display_level_out_of_range` | `tests/error.tcyr` `display_level_out_of_range` |
| `tests/integration.rs` `test_error_display_negative_time_delta` | `tests/error.tcyr` `display_negative_time_delta` |
| `tests/integration.rs` `test_full_day_subsystem_coherence` | `tests/brain.tcyr` `full_day_subsystem_coherence` |
| `tests/integration.rs` `test_full_system_24hr_stability_with_all_subsystems` | `tests/brain.tcyr` `full_system_24hr_stability_with_all_subsystems` |
| `tests/integration.rs` `test_hpa_state_serde_roundtrip` | `tests/hpa.tcyr` `serde_roundtrip` |
| `tests/integration.rs` `test_hpa_stress_cascade_propagates` | `tests/hpa.tcyr` `hpa_stress_cascade_propagates` |
| `tests/integration.rs` `test_inflammation_drives_sickness_in_brain` | `tests/brain.tcyr` `inflammation_drives_sickness_in_brain` |
| `tests/integration.rs` `test_neurotransmitter_profile_serde_roundtrip` | `tests/neurotransmitter.tcyr` `profile_serde_roundtrip` |
| `tests/integration.rs` `test_photoperiod_winter_reduces_serotonin_modifier` | `tests/brain.tcyr` `photoperiod_winter_reduces_serotonin_modifier` |
| `tests/integration.rs` `test_serde_age_profile` | `tests/brain.tcyr` `serde_age_profile` |
| `tests/integration.rs` `test_serde_bcm_rule` | `tests/spiking.tcyr` `serde_rules` |
| `tests/integration.rs` `test_serde_coupling_params` | `tests/coupling.tcyr` `serde_coupling_params` |
| `tests/integration.rs` `test_serde_drug_profile` | `tests/pharmacology.tcyr` `serde_drug_profile` |
| `tests/integration.rs` `test_serde_interoceptive_state` | `tests/brain.tcyr` `serde_interoceptive_state` |
| `tests/integration.rs` `test_serde_sex_hormone_state` | `tests/brain.tcyr` `serde_sex_hormone_state` |
| `tests/integration.rs` `test_serde_stdp_rule` | `tests/spiking.tcyr` `serde_rules` |
| `tests/integration.rs` `test_sleep_deprivation_cascade` | `tests/brain.tcyr` `sleep_deprivation_cascade` |
| `tests/integration.rs` `test_sleep_pressure_rises_during_wake` | `tests/sleep.tcyr` `sleep_pressure_rises` |
| `tests/integration.rs` `test_sleep_state_serde_roundtrip` | `tests/sleep.tcyr` `serde_roundtrip` |
| `tests/integration.rs` `test_spiking_standalone_simulation` | `tests/spiking.tcyr` `spiking_standalone_simulation` |
| `tests/integration.rs` `test_ssri_raises_serotonin_over_time` | `tests/brain.tcyr` `ssri_raises_serotonin_over_time` |
| `tests/integration.rs` `test_stress_raises_arousal` | `tests/neurotransmitter.tcyr` `stress_raises_arousal` |
| `tests/integration.rs` `test_stress_rumination_feedback` | `tests/brain.tcyr` `stress_rumination_feedback` |
