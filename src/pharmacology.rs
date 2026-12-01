//! Pharmacology — drug profiles, pharmacokinetics, dose-response, NT coupling.
//!
//! Models drug compounds interacting with receptor subtypes to modify
//! neurotransmitter dynamics. Supports reuptake inhibitors (SSRIs, stimulants),
//! receptor agonists/antagonists, and positive allosteric modulators (benzodiazepines).
//! Includes preset constructors for common drug classes.

use serde::{Deserialize, Serialize};

use crate::error::{MastishkError, validate_dt};
use crate::neurotransmitter::NeurotransmitterProfile;
use crate::receptor::{ReceptorMap, ReceptorOccupancies, ReceptorSubtype, TransporterType};

// ── Math Utilities ─────────────────────────────────────────────────

/// Hill equation dose-response curve.
///
/// Returns the effect magnitude (0.0–emax) for a given concentration.
/// `ec50` is the half-maximal effective concentration, `hill_coeff` controls
/// steepness, `emax` is the maximal effect.
///
/// Evaluated as `emax / (1 + (ec50/c)^n)`, algebraically equal to
/// `emax·cⁿ/(ec50ⁿ + cⁿ)` but with one `powf` instead of two, and no
/// `inf/inf = NaN` when `cⁿ` overflows.
#[inline]
#[must_use]
pub fn hill_equation(concentration: f32, ec50: f32, hill_coeff: f32, emax: f32) -> f32 {
    // `!(x > 0)` also rejects NaN.
    if !(concentration > 0.0 && ec50 > 0.0) {
        return 0.0;
    }
    emax / (1.0 + (ec50 / concentration).powf(hill_coeff))
}

// ── Drug Types ─────────────────────────────────────────────────────

/// How a drug interacts with a receptor.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[non_exhaustive]
pub enum DrugMechanism {
    /// Activates the receptor, increasing downstream signaling.
    Agonist,
    /// Blocks the receptor, reducing downstream signaling.
    Antagonist,
    /// Enhances endogenous ligand effect without direct activation (e.g., benzodiazepines on GABA-A).
    PositiveAllostericModulator,
    /// Blocks reuptake transporter, increasing synaptic transmitter concentration.
    ReuptakeInhibitor,
    /// Partial agonist — activates receptor with a ceiling below full agonism.
    /// Acts as agonist when endogenous tone is low, functional antagonist when high.
    /// The `emax` on the binding defines the intrinsic activity ceiling.
    /// Examples: buspirone (5-HT1A), buprenorphine (mu-opioid), aripiprazole (D2).
    PartialAgonist,
}

/// A drug's binding profile for a single receptor subtype.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReceptorBinding {
    /// Target receptor subtype.
    pub receptor: ReceptorSubtype,
    /// Half-maximal effective concentration (normalized 0.0–1.0).
    pub ec50: f32,
    /// Hill coefficient (steepness of dose-response curve).
    pub hill_coeff: f32,
    /// Maximal effect magnitude (0.0–1.0).
    pub emax: f32,
    /// Mechanism of action at this receptor.
    pub mechanism: DrugMechanism,
}

/// A drug's binding profile for a reuptake transporter.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TransporterBinding {
    /// Target transporter.
    pub transporter: TransporterType,
    /// Half-maximal effective concentration (normalized 0.0–1.0).
    pub ec50: f32,
    /// Hill coefficient (steepness of dose-response curve).
    pub hill_coeff: f32,
    /// Maximal reuptake inhibition (0.0–1.0).
    pub emax: f32,
}

/// Static pharmacological profile of a drug compound.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DrugProfile {
    /// Drug name.
    pub name: String,
    /// Receptor binding affinities and mechanisms (agonist, antagonist, PAM).
    pub bindings: Vec<ReceptorBinding>,
    /// Transporter binding affinities (reuptake inhibition).
    #[serde(default)]
    pub transporter_bindings: Vec<TransporterBinding>,
    /// Plasma elimination half-life (seconds).
    pub half_life: f32,
    /// Time to peak absorption (seconds).
    pub onset_delay: f32,
}

impl DrugProfile {
    /// Fluoxetine (Prozac) — SSRI. Blocks serotonin transporter (SERT).
    #[must_use]
    pub fn ssri_fluoxetine() -> Self {
        Self {
            name: "fluoxetine".into(),
            bindings: Vec::new(),
            transporter_bindings: vec![TransporterBinding {
                transporter: TransporterType::Sert,
                ec50: 0.10,
                hill_coeff: 1.5,
                emax: 0.85,
            }],
            half_life: 432_000.0, // ~5 days effective (parent + norfluoxetine metabolite)
            onset_delay: 3600.0,  // 1 hour absorption
        }
    }

    /// Sertraline (Zoloft) — SSRI. More selective SERT blocker.
    #[must_use]
    pub fn ssri_sertraline() -> Self {
        Self {
            name: "sertraline".into(),
            bindings: Vec::new(),
            transporter_bindings: vec![TransporterBinding {
                transporter: TransporterType::Sert,
                ec50: 0.08,
                hill_coeff: 1.8,
                emax: 0.90,
            }],
            half_life: 93_600.0, // ~26 hours
            onset_delay: 3600.0,
        }
    }

    /// Diazepam (Valium) — benzodiazepine. GABA-A PAM, long half-life.
    #[must_use]
    pub fn benzodiazepine_diazepam() -> Self {
        Self {
            name: "diazepam".into(),
            bindings: vec![ReceptorBinding {
                receptor: ReceptorSubtype::GabaA,
                ec50: 0.15,
                hill_coeff: 1.2,
                emax: 0.80,
                mechanism: DrugMechanism::PositiveAllostericModulator,
            }],
            transporter_bindings: Vec::new(),
            half_life: 172_800.0, // ~2 days
            onset_delay: 1800.0,  // 30 min
        }
    }

    /// Alprazolam (Xanax) — benzodiazepine. GABA-A PAM, short half-life.
    #[must_use]
    pub fn benzodiazepine_alprazolam() -> Self {
        Self {
            name: "alprazolam".into(),
            bindings: vec![ReceptorBinding {
                receptor: ReceptorSubtype::GabaA,
                ec50: 0.10,
                hill_coeff: 2.0,
                emax: 0.90,
                mechanism: DrugMechanism::PositiveAllostericModulator,
            }],
            transporter_bindings: Vec::new(),
            half_life: 21_600.0, // ~6 hours
            onset_delay: 900.0,  // 15 min
        }
    }

    /// Amphetamine — stimulant. Vesicular DA/NE releaser + DAT/NET reuptake blocker.
    #[must_use]
    pub fn stimulant_amphetamine() -> Self {
        Self {
            name: "amphetamine".into(),
            // Amphetamine acts as an indirect agonist via vesicular release
            bindings: vec![
                ReceptorBinding {
                    receptor: ReceptorSubtype::D1,
                    ec50: 0.15,
                    hill_coeff: 1.5,
                    emax: 0.60,
                    mechanism: DrugMechanism::Agonist,
                },
                ReceptorBinding {
                    receptor: ReceptorSubtype::D2,
                    ec50: 0.18,
                    hill_coeff: 1.5,
                    emax: 0.45,
                    mechanism: DrugMechanism::Agonist,
                },
            ],
            // Also blocks reuptake transporters
            transporter_bindings: vec![
                TransporterBinding {
                    transporter: TransporterType::Dat,
                    ec50: 0.12,
                    hill_coeff: 1.5,
                    emax: 0.85,
                },
                TransporterBinding {
                    transporter: TransporterType::Net,
                    ec50: 0.15,
                    hill_coeff: 1.3,
                    emax: 0.70,
                },
            ],
            half_life: 36_000.0, // ~10 hours
            onset_delay: 1800.0, // 30 min
        }
    }

    /// Methylphenidate (Ritalin) — stimulant. Pure DAT/NET reuptake inhibitor.
    #[must_use]
    pub fn stimulant_methylphenidate() -> Self {
        Self {
            name: "methylphenidate".into(),
            bindings: Vec::new(),
            transporter_bindings: vec![
                TransporterBinding {
                    transporter: TransporterType::Dat,
                    ec50: 0.15,
                    hill_coeff: 1.3,
                    emax: 0.75,
                },
                TransporterBinding {
                    transporter: TransporterType::Net,
                    ec50: 0.20,
                    hill_coeff: 1.2,
                    emax: 0.50,
                },
            ],
            half_life: 10_800.0, // ~3 hours
            onset_delay: 1200.0, // 20 min
        }
    }
}

// ── Active Drug ────────────────────────────────────────────────────

/// A drug currently active in the system with pharmacokinetic state.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActiveDrug {
    /// Drug pharmacological profile.
    pub profile: DrugProfile,
    /// Current plasma concentration (0.0–1.0 normalized).
    pub plasma_concentration: f32,
    /// Time since administration (seconds).
    pub time_since_admin: f32,
    /// Administered dose (0.0–1.0 normalized).
    pub dose: f32,
}

impl ActiveDrug {
    /// Create a new active drug at time of administration.
    #[must_use]
    pub fn new(profile: DrugProfile, dose: f32) -> Self {
        Self {
            profile,
            plasma_concentration: 0.0,
            time_since_admin: 0.0,
            // NaN would survive `clamp` and poison every downstream occupancy.
            dose: if dose.is_finite() {
                dose.clamp(0.0, 1.0)
            } else {
                0.0
            },
        }
    }

    /// Advance pharmacokinetics by `dt` seconds.
    ///
    /// Two-phase model: linear absorption ramp over `onset_delay` to peak
    /// concentration (`dose`), then first-order exponential elimination with
    /// rate constant `ln(2) / half_life`. A non-positive or non-finite
    /// `half_life` is treated as instant elimination after the peak.
    #[inline]
    pub(crate) fn tick_pk(&mut self, dt: f32) {
        self.time_since_admin += dt;
        if self.time_since_admin < self.profile.onset_delay {
            // Absorption phase: linear ramp to dose
            self.plasma_concentration =
                self.dose * (self.time_since_admin / self.profile.onset_delay);
        } else {
            // Elimination phase: exponential decay from peak
            let elapsed = self.time_since_admin - self.profile.onset_delay;
            let half_life = self.profile.half_life;
            self.plasma_concentration = if half_life > 0.0 && half_life.is_finite() {
                let k_elim = core::f32::consts::LN_2 / half_life;
                self.dose * (-k_elim * elapsed).exp()
            } else if elapsed > 0.0 {
                0.0
            } else {
                self.dose
            };
        }
    }

    /// Whether the drug has been effectively eliminated.
    ///
    /// Only true after the drug has passed its onset delay (absorption phase)
    /// and concentration has fallen below threshold.
    #[inline]
    #[must_use]
    pub fn is_negligible(&self) -> bool {
        self.time_since_admin > self.profile.onset_delay && self.plasma_concentration < 0.001
    }

    /// Compute occupancy at a specific receptor binding.
    #[inline]
    #[must_use]
    pub fn occupancy_at(&self, binding: &ReceptorBinding) -> f32 {
        hill_equation(
            self.plasma_concentration,
            binding.ec50,
            binding.hill_coeff,
            binding.emax,
        )
    }

    /// Compute occupancy at a specific transporter binding.
    #[inline]
    #[must_use]
    pub fn occupancy_at_transporter(&self, binding: &TransporterBinding) -> f32 {
        hill_equation(
            self.plasma_concentration,
            binding.ec50,
            binding.hill_coeff,
            binding.emax,
        )
    }
}

// ── Effect Ledger ──────────────────────────────────────────────────

/// Number of neurotransmitters a drug effect can target.
const N_TRANSMITTERS: usize = 12;

/// Fraction of reuptake that full transporter occupancy blocks.
const MAX_REUPTAKE_BLOCK: f32 = 0.7;
/// Baseline shift per unit of effective occupancy for a full agonist.
const AGONIST_BASELINE_GAIN: f32 = 0.3;
/// Baseline shift per unit of effective occupancy for an antagonist.
const ANTAGONIST_BASELINE_GAIN: f32 = 0.3;
/// Partial agonist push toward its ceiling when endogenous tone is below it.
const PARTIAL_AGONIST_RAISE_GAIN: f32 = 0.2;
/// Partial agonist pull toward its ceiling when endogenous tone is above it.
const PARTIAL_AGONIST_LOWER_GAIN: f32 = 0.15;
/// Ceiling of a partial agonist's target tone, as a fraction of its `emax`.
const PARTIAL_AGONIST_CEILING_SCALE: f32 = 0.5;
/// GABA-A PAM gain: multiplier contributed per unit of effective occupancy.
const PAM_GAIN: f32 = 1.5;
/// Transmitter baseline shift per unit of receptor-availability deviation
/// once all drugs are gone (withdrawal when desensitized, rebound when
/// upregulated). The shift tracks the deviation and fades as receptors recover.
const WITHDRAWAL_GAIN: f32 = 0.5;

/// Drug effects currently applied to a [`NeurotransmitterProfile`], recorded
/// so the next tick can remove exactly what was added.
///
/// Effects are recomputed from scratch every tick from current occupancies,
/// so they cannot accumulate across ticks and do not depend on tick rate.
/// Anything else that sets a baseline or clearance rate (sleep coupling, the
/// consumer) is preserved underneath.
#[derive(Debug, Clone, Serialize, Deserialize)]
struct AppliedDrugEffects {
    /// Whether any effect is currently applied (avoids scanning the arrays).
    #[serde(default)]
    active: bool,
    /// Additive offset applied to each transmitter's `baseline`.
    baseline_offset: [f32; N_TRANSMITTERS],
    /// Multiplier applied to each transmitter's `clearance_rate` (> 0).
    clearance_multiplier: [f32; N_TRANSMITTERS],
}

impl Default for AppliedDrugEffects {
    fn default() -> Self {
        Self {
            active: false,
            baseline_offset: [0.0; N_TRANSMITTERS],
            clearance_multiplier: [1.0; N_TRANSMITTERS],
        }
    }
}

impl AppliedDrugEffects {
    /// Undo the recorded effects on `nt` and reset to identity.
    #[inline]
    fn remove(&mut self, nt: &mut NeurotransmitterProfile) {
        if !self.active {
            return;
        }
        for target in TransmitterTarget::ALL {
            let i = target as usize;
            let (offset, mult) = (self.baseline_offset[i], self.clearance_multiplier[i]);
            if offset == 0.0 && mult == 1.0 {
                continue;
            }
            let state = transmitter_mut(nt, target);
            if offset != 0.0 {
                state.baseline = (state.baseline - offset).clamp(0.0, 1.0);
            }
            if mult > 0.0 && mult != 1.0 {
                state.clearance_rate /= mult;
            }
        }
        *self = Self::default();
    }

    /// Apply `pending` to `nt` (which must currently carry no drug effects)
    /// and record what was actually applied after clamping.
    #[inline]
    fn apply(&mut self, pending: &PendingEffects, nt: &mut NeurotransmitterProfile) {
        if !pending.touched {
            return;
        }
        self.active = true;
        for target in TransmitterTarget::ALL {
            let i = target as usize;
            if pending.baseline_offset[i] == 0.0 && pending.clearance_multiplier[i] == 1.0 {
                // Nothing to apply; the recorded entry is already identity.
                continue;
            }
            let state = transmitter_mut(nt, target);
            let underlying = state.baseline;
            let mut baseline = (underlying + pending.baseline_offset[i]).clamp(0.0, 1.0);
            let mult = pending.clearance_multiplier[i];
            if mult < 1.0 {
                // Reuptake blockade raises the steady state, not just the
                // decay time. Level relaxes to baseline, so the blockade has to
                // move the baseline: with a saturating readout L = c/(c + K)
                // and c ∝ production / clearance, scaling clearance by `mult`
                // maps L to L / (L + mult·(1 − L)).
                let denom = baseline + mult * (1.0 - baseline);
                if denom > 0.0 {
                    baseline = (baseline / denom).clamp(0.0, 1.0);
                }
                state.clearance_rate *= mult;
                self.clearance_multiplier[i] = mult;
            }
            state.baseline = baseline;
            self.baseline_offset[i] = baseline - underlying;
        }
    }
}

/// Effects computed for one tick before they are applied.
struct PendingEffects {
    /// Set when any entry may differ from identity.
    touched: bool,
    baseline_offset: [f32; N_TRANSMITTERS],
    clearance_multiplier: [f32; N_TRANSMITTERS],
}

impl Default for PendingEffects {
    fn default() -> Self {
        Self {
            touched: false,
            baseline_offset: [0.0; N_TRANSMITTERS],
            clearance_multiplier: [1.0; N_TRANSMITTERS],
        }
    }
}

// ── Legacy Clearance Snapshot ──────────────────────────────────────

/// Drug-free clearance rates as stored by mastishk ≤ 1.1 (`clearance_snapshot`).
///
/// Only read when loading old saves, so a state saved while a drug was active
/// gets its drug-free clearance rates back before the effect ledger takes over.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub(crate) struct ClearanceRateSnapshot {
    pub serotonin: f32,
    pub dopamine: f32,
    pub norepinephrine: f32,
    pub gaba: f32,
    pub glutamate: f32,
    pub oxytocin: f32,
    pub endorphins: f32,
    pub acetylcholine: f32,
    pub bdnf: f32,
    pub histamine: f32,
    pub endocannabinoid: f32,
    pub orexin: f32,
}

impl ClearanceRateSnapshot {
    fn restore(&self, profile: &mut NeurotransmitterProfile) {
        profile.serotonin.clearance_rate = self.serotonin;
        profile.dopamine.clearance_rate = self.dopamine;
        profile.norepinephrine.clearance_rate = self.norepinephrine;
        profile.gaba.clearance_rate = self.gaba;
        profile.glutamate.clearance_rate = self.glutamate;
        profile.oxytocin.clearance_rate = self.oxytocin;
        profile.endorphins.clearance_rate = self.endorphins;
        profile.acetylcholine.clearance_rate = self.acetylcholine;
        profile.bdnf.clearance_rate = self.bdnf;
        profile.histamine.clearance_rate = self.histamine;
        profile.endocannabinoid.clearance_rate = self.endocannabinoid;
        profile.orexin.clearance_rate = self.orexin;
    }
}

// ── Pharmacology State ─────────────────────────────────────────────

/// Complete pharmacological state — receptors, active drugs, and coupling logic.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PharmacologyState {
    /// Receptor availability states.
    pub receptors: ReceptorMap,
    /// Currently active drug compounds.
    pub active_drugs: Vec<ActiveDrug>,
    /// Drug effects currently applied to the neurotransmitter profile.
    #[serde(default)]
    applied: AppliedDrugEffects,
    /// Pre-1.2 drift-prevention snapshot, read from old saves only.
    #[serde(default, rename = "clearance_snapshot", skip_serializing)]
    legacy_clearance: Option<ClearanceRateSnapshot>,
    /// Cached GABA PAM multiplier from last tick.
    #[serde(default = "default_pam")]
    gaba_pam_cache: f32,
}

fn default_pam() -> f32 {
    1.0
}

impl Default for PharmacologyState {
    fn default() -> Self {
        Self {
            receptors: ReceptorMap::default(),
            active_drugs: Vec::new(),
            applied: AppliedDrugEffects::default(),
            legacy_clearance: None,
            gaba_pam_cache: 1.0,
        }
    }
}

impl PharmacologyState {
    /// Administer a drug at the given normalized dose (0.0–1.0).
    pub fn administer(&mut self, profile: DrugProfile, dose: f32) {
        tracing::debug!(drug = %profile.name, dose, "drug administered");
        self.active_drugs.push(ActiveDrug::new(profile, dose));
    }

    /// Current GABA PAM multiplier (1.0 = no PAM effect).
    #[inline]
    #[must_use]
    pub fn gaba_pam_multiplier(&self) -> f32 {
        self.gaba_pam_cache
    }

    /// Remove the drug effects applied by the last [`tick`](Self::tick),
    /// leaving `nt` as it would be without drugs.
    ///
    /// [`tick`](Self::tick) calls this itself. Call it earlier in your own
    /// update loop when other systems also adjust transmitter baselines
    /// (e.g. sleep coupling) before pharmacology runs; otherwise those systems
    /// smooth toward their targets *including* the drug offset and cancel it.
    /// [`crate::brain::BrainState::tick`] does this automatically.
    #[inline]
    pub fn remove_effects(&mut self, nt: &mut NeurotransmitterProfile) {
        if let Some(snapshot) = self.legacy_clearance.take()
            && !self.active_drugs.is_empty()
        {
            // Old save taken mid-drug: its clearance rates still include the
            // drug effect, and the ledger is empty. Restore the drug-free rates.
            snapshot.restore(nt);
        }
        self.applied.remove(nt);
    }

    /// Tick pharmacology: advance PK, compute occupancies, tick receptors,
    /// apply effects to neurotransmitter profile.
    ///
    /// Effects are recomputed every tick and replace (not add to) the
    /// previous tick's, so results do not depend on tick rate and vanish
    /// when the drug is eliminated. After elimination, receptor deviation
    /// from baseline produces withdrawal (desensitized) or rebound
    /// (upregulated) shifts that fade as receptors recover.
    ///
    /// # Errors
    /// Returns [`MastishkError::NegativeTimeDelta`] if `dt < 0.0`, or
    /// [`MastishkError::NonFiniteTimeDelta`] if `dt` is NaN or infinite.
    #[inline]
    pub fn tick(&mut self, dt: f32, nt: &mut NeurotransmitterProfile) -> Result<(), MastishkError> {
        validate_dt(dt)?;
        self.remove_effects(nt);

        // 1. PK, then drop eliminated drugs
        for drug in &mut self.active_drugs {
            drug.tick_pk(dt);
        }
        self.active_drugs.retain(|d| !d.is_negligible());

        let mut pending = PendingEffects::default();
        let mut gaba_pam = 1.0_f32;

        if self.active_drugs.is_empty() {
            apply_withdrawal_rebound(&self.receptors, &mut pending);
            // Receptors relax back toward baseline; skip entirely once at rest.
            if !self.receptors.is_quiescent() {
                self.receptors
                    .tick_all(&ReceptorOccupancies::default(), dt)?;
            }
        } else {
            pending.touched = true;
            let mut agonist = ReceptorOccupancies::default();
            let mut antagonist = ReceptorOccupancies::default();
            tracing::trace!(active_drugs = self.active_drugs.len(), "pharmacology tick");
            let mut reuptake_block = [0.0_f32; N_TRANSMITTERS];

            for (i, drug) in self.active_drugs.iter().enumerate() {
                let name = &drug.profile.name;
                // Repeat doses of one drug add concentrations, not effects:
                // count each drug once, at its first occurrence.
                if self.active_drugs[..i]
                    .iter()
                    .any(|d| &d.profile.name == name)
                {
                    continue;
                }
                let concentration: f32 = drug.plasma_concentration
                    + self.active_drugs[i + 1..]
                        .iter()
                        .filter(|d| &d.profile.name == name)
                        .map(|d| d.plasma_concentration)
                        .sum::<f32>();

                for binding in &drug.profile.bindings {
                    let occ = hill_equation(
                        concentration,
                        binding.ec50,
                        binding.hill_coeff,
                        binding.emax,
                    );
                    let receptor_avail = self.receptors.get(binding.receptor).availability;
                    let effective = (occ * receptor_avail).clamp(0.0, 1.0);
                    let target = receptor_to_transmitter(binding.receptor) as usize;

                    match binding.mechanism {
                        DrugMechanism::Agonist => {
                            agonist.add(binding.receptor, occ);
                            pending.baseline_offset[target] += effective * AGONIST_BASELINE_GAIN;
                        }
                        DrugMechanism::Antagonist => {
                            antagonist.add(binding.receptor, occ);
                            pending.baseline_offset[target] -= effective * ANTAGONIST_BASELINE_GAIN;
                        }
                        DrugMechanism::PositiveAllostericModulator => {
                            agonist.add(binding.receptor, occ);
                            gaba_pam += effective * PAM_GAIN;
                        }
                        DrugMechanism::PartialAgonist => {
                            // Ceiling at emax: agonist below it, functional
                            // antagonist above it (stabilizes signaling).
                            agonist.add(binding.receptor, occ);
                            let underlying =
                                transmitter_mut(nt, receptor_to_transmitter(binding.receptor))
                                    .baseline
                                    + pending.baseline_offset[target];
                            let ceiling = binding.emax * PARTIAL_AGONIST_CEILING_SCALE;
                            pending.baseline_offset[target] += if underlying < ceiling {
                                (effective * PARTIAL_AGONIST_RAISE_GAIN).min(ceiling - underlying)
                            } else {
                                -(effective * PARTIAL_AGONIST_LOWER_GAIN).min(underlying - ceiling)
                            };
                        }
                        DrugMechanism::ReuptakeInhibitor => {
                            // Legacy receptor-keyed reuptake inhibition (prefer
                            // transporter_bindings). Not a receptor ligand, so it
                            // does not drive receptor adaptation.
                            reuptake_block[target] = (reuptake_block[target] + effective).min(1.0);
                        }
                    }
                }

                for binding in &drug.profile.transporter_bindings {
                    let occ = hill_equation(
                        concentration,
                        binding.ec50,
                        binding.hill_coeff,
                        binding.emax,
                    );
                    let target = transporter_to_transmitter(binding.transporter) as usize;
                    reuptake_block[target] = (reuptake_block[target] + occ).min(1.0);
                }
            }

            // Aggregate transporter occupancy per transmitter, so the 30%
            // clearance floor holds however many drugs share a transporter.
            for (mult, &block) in pending.clearance_multiplier.iter_mut().zip(&reuptake_block) {
                *mult = 1.0 - block * MAX_REUPTAKE_BLOCK;
            }

            // 2. Receptor adaptation from net (agonist − antagonist) occupancy
            let net = ReceptorOccupancies::net_of(&agonist, &antagonist);
            self.receptors.tick_all(&net, dt)?;
        }

        // 3. Apply this tick's effects
        self.applied.apply(&pending, nt);
        self.gaba_pam_cache = gaba_pam;
        Ok(())
    }
}

// ── Helpers ────────────────────────────────────────────────────────

/// Withdrawal/rebound once no drugs are active: receptor availability below
/// baseline lowers the transmitter baseline (withdrawal), above baseline
/// raises it (rebound). Proportional to the deviation, so it fades as the
/// receptors recover instead of accumulating.
fn apply_withdrawal_rebound(receptors: &ReceptorMap, pending: &mut PendingEffects) {
    let deviation = |r: &crate::receptor::ReceptorState| r.availability - r.baseline;
    let pairs = [
        (deviation(&receptors.ht1a), TransmitterTarget::Serotonin),
        (
            0.5 * (deviation(&receptors.d1) + deviation(&receptors.d2)),
            TransmitterTarget::Dopamine,
        ),
        (deviation(&receptors.gaba_a), TransmitterTarget::Gaba),
        (
            deviation(&receptors.mu_opioid),
            TransmitterTarget::Endorphins,
        ),
    ];
    for (dev, target) in pairs {
        if dev != 0.0 {
            pending.baseline_offset[target as usize] += dev * WITHDRAWAL_GAIN;
            pending.touched = true;
        }
    }
}

/// Which transmitter a receptor subtype primarily modulates. The discriminant
/// indexes the effect-ledger arrays.
#[derive(Debug, Clone, Copy)]
enum TransmitterTarget {
    Serotonin = 0,
    Dopamine,
    Norepinephrine,
    Gaba,
    Glutamate,
    Oxytocin,
    Endorphins,
    Acetylcholine,
    Bdnf,
    Histamine,
    Endocannabinoid,
    Orexin,
}

impl TransmitterTarget {
    const ALL: [Self; N_TRANSMITTERS] = [
        Self::Serotonin,
        Self::Dopamine,
        Self::Norepinephrine,
        Self::Gaba,
        Self::Glutamate,
        Self::Oxytocin,
        Self::Endorphins,
        Self::Acetylcholine,
        Self::Bdnf,
        Self::Histamine,
        Self::Endocannabinoid,
        Self::Orexin,
    ];
}

fn receptor_to_transmitter(subtype: ReceptorSubtype) -> TransmitterTarget {
    match subtype {
        ReceptorSubtype::Ht1a | ReceptorSubtype::Ht2a | ReceptorSubtype::Ht2c => {
            TransmitterTarget::Serotonin
        }
        ReceptorSubtype::D1 | ReceptorSubtype::D2 => TransmitterTarget::Dopamine,
        ReceptorSubtype::Alpha1 | ReceptorSubtype::Alpha2 | ReceptorSubtype::Beta => {
            TransmitterTarget::Norepinephrine
        }
        ReceptorSubtype::GabaA | ReceptorSubtype::GabaB => TransmitterTarget::Gaba,
        ReceptorSubtype::Cb1 => TransmitterTarget::Endocannabinoid,
        ReceptorSubtype::MuOpioid => TransmitterTarget::Endorphins,
        ReceptorSubtype::Nmda | ReceptorSubtype::Ampa => TransmitterTarget::Glutamate,
        ReceptorSubtype::NicotinicA4b2 | ReceptorSubtype::NicotinicA7 => {
            TransmitterTarget::Acetylcholine
        }
        ReceptorSubtype::H1 => TransmitterTarget::Histamine,
        ReceptorSubtype::Ox1 | ReceptorSubtype::Ox2 => TransmitterTarget::Orexin,
    }
}

fn transporter_to_transmitter(transporter: TransporterType) -> TransmitterTarget {
    match transporter {
        TransporterType::Sert => TransmitterTarget::Serotonin,
        TransporterType::Dat => TransmitterTarget::Dopamine,
        TransporterType::Net => TransmitterTarget::Norepinephrine,
    }
}

fn transmitter_mut(
    nt: &mut NeurotransmitterProfile,
    target: TransmitterTarget,
) -> &mut crate::neurotransmitter::TransmitterState {
    match target {
        TransmitterTarget::Serotonin => &mut nt.serotonin,
        TransmitterTarget::Dopamine => &mut nt.dopamine,
        TransmitterTarget::Norepinephrine => &mut nt.norepinephrine,
        TransmitterTarget::Gaba => &mut nt.gaba,
        TransmitterTarget::Glutamate => &mut nt.glutamate,
        TransmitterTarget::Oxytocin => &mut nt.oxytocin,
        TransmitterTarget::Endorphins => &mut nt.endorphins,
        TransmitterTarget::Acetylcholine => &mut nt.acetylcholine,
        TransmitterTarget::Bdnf => &mut nt.bdnf,
        TransmitterTarget::Histamine => &mut nt.histamine,
        TransmitterTarget::Endocannabinoid => &mut nt.endocannabinoid,
        TransmitterTarget::Orexin => &mut nt.orexin,
    }
}

// ── Tests ──────────────────────────────────────────────────────────

#[cfg(test)]
mod tests {
    use super::*;

    // ── Hill equation ──────────────────────────────────────────────

    #[test]
    fn test_hill_equation_zero_concentration() {
        assert!((hill_equation(0.0, 0.5, 1.0, 1.0) - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_hill_equation_at_ec50() {
        // At ec50, effect should be emax/2
        let effect = hill_equation(0.5, 0.5, 1.0, 1.0);
        assert!((effect - 0.5).abs() < 0.01);
    }

    #[test]
    fn test_hill_equation_high_concentration() {
        let effect = hill_equation(10.0, 0.5, 1.0, 1.0);
        assert!(effect > 0.9);
    }

    #[test]
    fn test_hill_equation_matches_classic_form_and_never_nan() {
        for &(c, ec50, n) in &[
            (0.3_f32, 0.5_f32, 1.0_f32),
            (0.05, 0.1, 1.5),
            (2.0, 0.08, 1.8),
        ] {
            let classic = c.powf(n) / (ec50.powf(n) + c.powf(n));
            assert!((hill_equation(c, ec50, n, 1.0) - classic).abs() < 1e-6);
        }
        // c^n overflows f32 here; the classic form gives inf/inf = NaN.
        let v = hill_equation(1.0e30, 0.5, 4.0, 0.9);
        assert!((v - 0.9).abs() < 1e-6, "{v}");
        assert!(hill_equation(f32::NAN, 0.5, 1.0, 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_hill_equation_steep_curve() {
        // Hill coeff > 1 makes curve steeper
        let shallow = hill_equation(0.3, 0.5, 1.0, 1.0);
        let steep = hill_equation(0.3, 0.5, 3.0, 1.0);
        assert!(steep < shallow); // Below ec50, steeper curve gives lower effect
    }

    // ── ActiveDrug PK ──────────────────────────────────────────────

    #[test]
    fn test_pk_absorption_phase() {
        let mut drug = ActiveDrug::new(DrugProfile::ssri_fluoxetine(), 0.8);
        // At t=0, concentration is 0
        assert!(drug.plasma_concentration < f32::EPSILON);

        // Halfway through onset
        drug.tick_pk(1800.0); // 30 min, onset is 3600s
        assert!((drug.plasma_concentration - 0.4).abs() < 0.01);
    }

    #[test]
    fn test_pk_peak_and_elimination() {
        let mut drug = ActiveDrug::new(DrugProfile::benzodiazepine_alprazolam(), 1.0);
        // Absorb fully
        drug.tick_pk(900.0); // onset_delay = 900s
        assert!((drug.plasma_concentration - 1.0).abs() < 0.01);

        // After one half-life (6 hours), concentration should be ~0.5
        drug.tick_pk(21_600.0);
        assert!((drug.plasma_concentration - 0.5).abs() < 0.05);
    }

    #[test]
    fn test_pk_elimination_to_negligible() {
        let mut drug = ActiveDrug::new(DrugProfile::stimulant_methylphenidate(), 0.5);
        // Skip through many half-lives (3hr half-life, go 30 hours)
        drug.tick_pk(1200.0); // absorb
        drug.tick_pk(108_000.0); // ~10 half-lives
        assert!(drug.is_negligible());
    }

    // ── Preset drugs ───────────────────────────────────────────────

    #[test]
    fn test_preset_constructors() {
        let drugs = [
            DrugProfile::ssri_fluoxetine(),
            DrugProfile::ssri_sertraline(),
            DrugProfile::benzodiazepine_diazepam(),
            DrugProfile::benzodiazepine_alprazolam(),
            DrugProfile::stimulant_amphetamine(),
            DrugProfile::stimulant_methylphenidate(),
        ];
        for drug in &drugs {
            assert!(!drug.name.is_empty());
            assert!(
                !drug.bindings.is_empty() || !drug.transporter_bindings.is_empty(),
                "{} has no bindings",
                drug.name
            );
            assert!(drug.half_life > 0.0);
            assert!(drug.onset_delay > 0.0);
        }
    }

    // ── PharmacologyState ──────────────────────────────────────────

    #[test]
    fn test_empty_pharmacology_is_noop() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original_clearance = nt.serotonin.clearance_rate;
        pharm.tick(1.0, &mut nt).unwrap();
        assert!((nt.serotonin.clearance_rate - original_clearance).abs() < f32::EPSILON);
        assert!((pharm.gaba_pam_multiplier() - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn test_ssri_reduces_serotonin_clearance() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original_clearance = nt.serotonin.clearance_rate;

        pharm.administer(DrugProfile::ssri_fluoxetine(), 0.8);
        // Absorb past onset (3600s) and into active phase
        for _ in 0..7200 {
            pharm.tick(1.0, &mut nt).unwrap();
        }
        assert!(
            nt.serotonin.clearance_rate < original_clearance,
            "clearance={}, original={}",
            nt.serotonin.clearance_rate,
            original_clearance
        );
    }

    #[test]
    fn test_stimulant_raises_dopamine_baseline() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original_baseline = nt.dopamine.baseline;

        pharm.administer(DrugProfile::stimulant_amphetamine(), 0.7);
        // Past onset (1800s) and into active phase
        for _ in 0..3600 {
            pharm.tick(1.0, &mut nt).unwrap();
        }
        assert!(
            nt.dopamine.baseline > original_baseline,
            "baseline={}, original={}",
            nt.dopamine.baseline,
            original_baseline
        );
    }

    #[test]
    fn test_benzodiazepine_sets_gaba_pam() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();

        pharm.administer(DrugProfile::benzodiazepine_diazepam(), 0.8);
        // Past onset (1800s) and into active phase
        for _ in 0..3600 {
            pharm.tick(1.0, &mut nt).unwrap();
        }
        assert!(
            pharm.gaba_pam_multiplier() > 1.0,
            "pam={}",
            pharm.gaba_pam_multiplier()
        );
    }

    #[test]
    fn test_drug_elimination_restores_clearance() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original_clearance = nt.serotonin.clearance_rate;

        // Short-acting drug analog
        pharm.administer(
            DrugProfile {
                name: "test_ssri".into(),
                bindings: Vec::new(),
                transporter_bindings: vec![TransporterBinding {
                    transporter: TransporterType::Sert,
                    ec50: 0.1,
                    hill_coeff: 1.0,
                    emax: 0.9,
                }],
                half_life: 100.0, // very short
                onset_delay: 10.0,
            },
            0.5,
        );

        // Let it absorb and act
        for _ in 0..100 {
            pharm.tick(1.0, &mut nt).unwrap();
        }
        assert!(nt.serotonin.clearance_rate < original_clearance);

        // Let it fully eliminate (~10 half-lives)
        for _ in 0..2000 {
            pharm.tick(1.0, &mut nt).unwrap();
        }
        // Clearance should be restored
        assert!(
            (nt.serotonin.clearance_rate - original_clearance).abs() < 0.001,
            "clearance={}, expected={}",
            nt.serotonin.clearance_rate,
            original_clearance
        );
    }

    fn short_agonist() -> DrugProfile {
        DrugProfile {
            name: "test_agonist".into(),
            bindings: vec![ReceptorBinding {
                receptor: ReceptorSubtype::D1,
                ec50: 0.2,
                hill_coeff: 1.0,
                emax: 0.9,
                mechanism: DrugMechanism::Agonist,
            }],
            transporter_bindings: Vec::new(),
            half_life: 600.0,
            onset_delay: 60.0,
        }
    }

    fn run(pharm: &mut PharmacologyState, nt: &mut NeurotransmitterProfile, dt: f32, secs: f32) {
        let steps = (secs / dt).round() as usize;
        for _ in 0..steps {
            pharm.tick(dt, nt).unwrap();
        }
    }

    #[test]
    fn test_agonist_effect_independent_of_tick_rate() {
        let mut results = Vec::new();
        for dt in [0.1_f32, 1.0, 30.0] {
            let mut pharm = PharmacologyState::default();
            let mut nt = NeurotransmitterProfile::default();
            pharm.administer(DrugProfile::stimulant_amphetamine(), 0.5);
            run(&mut pharm, &mut nt, dt, 3600.0);
            results.push(nt.dopamine.baseline);
        }
        assert!(results[0] < 1.0, "agonist saturated baseline: {results:?}");
        for r in &results {
            assert!((r - results[0]).abs() < 0.01, "{results:?}");
        }
    }

    #[test]
    fn test_effects_fully_removed_after_washout() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original = nt.clone();
        pharm.administer(short_agonist(), 0.6);
        run(&mut pharm, &mut nt, 1.0, 300.0);
        assert!(nt.dopamine.baseline > original.dopamine.baseline + 0.05);

        // Eliminate (~20 half-lives), then let receptors recover for weeks.
        run(&mut pharm, &mut nt, 1.0, 12_000.0);
        assert!(pharm.active_drugs.is_empty());
        run(&mut pharm, &mut nt, 600.0, 60.0 * 86_400.0);
        assert!(
            (nt.dopamine.baseline - original.dopamine.baseline).abs() < 1e-3,
            "baseline={} original={}",
            nt.dopamine.baseline,
            original.dopamine.baseline
        );
    }

    #[test]
    fn test_custom_clearance_preserved_through_drug_course() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        nt.serotonin.clearance_rate = 0.11; // consumer-specific trait
        pharm.administer(
            DrugProfile {
                half_life: 100.0,
                onset_delay: 10.0,
                ..DrugProfile::ssri_sertraline()
            },
            0.5,
        );
        run(&mut pharm, &mut nt, 1.0, 50.0);
        assert!(nt.serotonin.clearance_rate < 0.11);
        run(&mut pharm, &mut nt, 1.0, 3000.0);
        assert!(pharm.active_drugs.is_empty());
        assert!((nt.serotonin.clearance_rate - 0.11).abs() < 1e-6);
    }

    #[test]
    fn test_ssri_raises_steady_state_serotonin() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let before = nt.serotonin.level;
        pharm.administer(DrugProfile::ssri_sertraline(), 0.8);
        for _ in 0..(4 * 3600) {
            pharm.tick(1.0, &mut nt).unwrap();
            nt.tick_all(1.0).unwrap();
        }
        assert!(
            nt.serotonin.level > before + 0.1,
            "level={} before={before}",
            nt.serotonin.level
        );
        assert!(nt.serotonin.level <= 1.0);
    }

    #[test]
    fn test_repeat_doses_sum_concentration() {
        let mut split = PharmacologyState::default();
        let mut single = PharmacologyState::default();
        let mut nt_split = NeurotransmitterProfile::default();
        let mut nt_single = NeurotransmitterProfile::default();
        split.administer(DrugProfile::ssri_fluoxetine(), 0.1);
        split.administer(DrugProfile::ssri_fluoxetine(), 0.1);
        single.administer(DrugProfile::ssri_fluoxetine(), 0.2);
        run(&mut split, &mut nt_split, 60.0, 7200.0);
        run(&mut single, &mut nt_single, 60.0, 7200.0);
        assert!(
            (nt_split.serotonin.clearance_rate - nt_single.serotonin.clearance_rate).abs() < 1e-6
        );
    }

    #[test]
    fn test_clearance_floor_holds_across_drugs() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original = nt.dopamine.clearance_rate;
        pharm.administer(DrugProfile::stimulant_amphetamine(), 1.0);
        pharm.administer(DrugProfile::stimulant_methylphenidate(), 1.0);
        run(&mut pharm, &mut nt, 1.0, 1800.0);
        assert!(nt.dopamine.clearance_rate >= original * 0.3 - 1e-6);
    }

    #[test]
    fn test_chronic_antagonist_rebound() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let original = nt.dopamine.baseline;
        let antipsychotic = DrugProfile {
            name: "test_d2_antagonist".into(),
            bindings: vec![ReceptorBinding {
                receptor: ReceptorSubtype::D2,
                ec50: 0.1,
                hill_coeff: 1.0,
                emax: 0.9,
                mechanism: DrugMechanism::Antagonist,
            }],
            transporter_bindings: Vec::new(),
            half_life: 86_400.0,
            onset_delay: 3600.0,
        };
        // Daily dosing for three weeks.
        for _ in 0..21 {
            pharm.administer(antipsychotic.clone(), 0.8);
            run(&mut pharm, &mut nt, 60.0, 86_400.0);
        }
        assert!(pharm.receptors.d2.availability > 1.0, "D2 not upregulated");
        // Stop: once eliminated, supersensitive D2 → rebound above baseline.
        run(&mut pharm, &mut nt, 60.0, 30.0 * 86_400.0);
        assert!(pharm.active_drugs.is_empty());
        assert!(nt.dopamine.baseline > original, "no rebound");
    }

    #[test]
    fn test_legacy_save_mid_drug_restores_clearance() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        pharm.administer(DrugProfile::ssri_fluoxetine(), 0.8);
        run(&mut pharm, &mut nt, 60.0, 7200.0);
        let expected = nt.serotonin.clearance_rate;

        // Rebuild the state as mastishk 1.1 would have saved it: effects baked
        // into the profile, a drug-free snapshot, and no ledger.
        let mut json: serde_json::Value = serde_json::to_value(&pharm).unwrap();
        let obj = json.as_object_mut().unwrap();
        obj.remove("applied");
        let snapshot = serde_json::json!({
            "serotonin": 0.03, "dopamine": 0.05, "norepinephrine": 0.06,
            "gaba": 0.03, "glutamate": 0.04, "oxytocin": 0.02, "endorphins": 0.03,
            "acetylcholine": 0.04, "bdnf": 0.005, "histamine": 0.06,
            "endocannabinoid": 0.02, "orexin": 0.05
        });
        obj.insert("clearance_snapshot".into(), snapshot);
        let mut old: PharmacologyState = serde_json::from_value(json).unwrap();
        old.tick(1.0, &mut nt).unwrap();
        // Not reduced twice: drug-free rate restored, then the drug applied once.
        assert!(
            (nt.serotonin.clearance_rate - expected).abs() < 1e-4,
            "{} vs {expected}",
            nt.serotonin.clearance_rate
        );
        // The legacy field is not written back out.
        let out = serde_json::to_string(&old).unwrap();
        assert!(!out.contains("clearance_snapshot"));
    }

    #[test]
    fn test_degenerate_profiles_stay_finite() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        pharm.administer(
            DrugProfile {
                half_life: 0.0,
                onset_delay: 0.0,
                ..DrugProfile::ssri_sertraline()
            },
            0.5,
        );
        pharm.administer(DrugProfile::benzodiazepine_alprazolam(), f32::NAN);
        run(&mut pharm, &mut nt, 1.0, 10.0);
        assert!(nt.serotonin.clearance_rate.is_finite());
        assert!(nt.gaba.baseline.is_finite());
        assert!(pharm.gaba_pam_multiplier().is_finite());
    }

    #[test]
    fn test_negative_dt_rejected() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        assert!(pharm.tick(-1.0, &mut nt).is_err());
    }

    #[test]
    fn test_serde_roundtrip() {
        let mut pharm = PharmacologyState::default();
        pharm.administer(DrugProfile::ssri_fluoxetine(), 0.5);
        let json = serde_json::to_string(&pharm).unwrap();
        let pharm2: PharmacologyState = serde_json::from_str(&json).unwrap();
        assert_eq!(pharm2.active_drugs.len(), 1);
        assert!(
            (pharm2.receptors.ht1a.availability - pharm.receptors.ht1a.availability).abs()
                < f32::EPSILON
        );
    }
}
