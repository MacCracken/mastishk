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
    /// Releasing agent: drives transporter-mediated efflux of the transmitter
    /// (amphetamine class, via VMAT2/TAAR1). The binding's `receptor` only
    /// selects the transmitter (any receptor of it); the drug does not bind
    /// that receptor. Raises the transmitter's baseline (scaled by its mean
    /// receptor availability, so tolerance develops) and acts as an indirect
    /// agonist at all of that transmitter's receptors.
    Releaser,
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
    /// Time to peak plasma concentration, Tmax (seconds). Absorption follows
    /// a first-order (Bateman) curve whose rate is chosen to peak here.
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
            onset_delay: 21_600.0, // Tmax 6–8 h (label)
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
            half_life: 93_600.0,   // ~26 hours
            onset_delay: 21_600.0, // Tmax 4.5–8.4 h (label)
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
            half_life: 172_800.0, // ~2 days (excludes desmethyldiazepam, 30–100 h)
            onset_delay: 4500.0,  // Tmax 1–1.5 h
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
            half_life: 39_600.0, // ~11 hours (6.3–26.9 h; label)
            onset_delay: 5400.0, // Tmax 1–2 h
        }
    }

    /// Amphetamine — stimulant. DA/NE releasing agent (VMAT2/TAAR1-driven
    /// transporter efflux) and competitive DAT/NET substrate (reuptake block).
    ///
    /// Releases NE ~3.5× more potently than DA (Rothman et al. 2001, Synapse
    /// 39:32); negligible direct D1/D2 affinity.
    #[must_use]
    pub fn stimulant_amphetamine() -> Self {
        Self {
            name: "amphetamine".into(),
            // `receptor` selects the transmitter released (D1 → dopamine,
            // Alpha1 → norepinephrine); amphetamine does not bind them.
            bindings: vec![
                ReceptorBinding {
                    receptor: ReceptorSubtype::D1,
                    ec50: 0.15,
                    hill_coeff: 1.5,
                    emax: 0.60,
                    mechanism: DrugMechanism::Releaser,
                },
                ReceptorBinding {
                    receptor: ReceptorSubtype::Alpha1,
                    ec50: 0.045,
                    hill_coeff: 1.5,
                    emax: 0.60,
                    mechanism: DrugMechanism::Releaser,
                },
            ],
            // Also blocks reuptake transporters (competitive substrate)
            transporter_bindings: vec![
                TransporterBinding {
                    transporter: TransporterType::Dat,
                    ec50: 0.12,
                    hill_coeff: 1.5,
                    emax: 0.85,
                },
                TransporterBinding {
                    transporter: TransporterType::Net,
                    ec50: 0.10,
                    hill_coeff: 1.3,
                    emax: 0.70,
                },
            ],
            half_life: 36_000.0,   // ~10 hours
            onset_delay: 10_800.0, // Tmax ~3 h (immediate release)
        }
    }

    /// Methylphenidate (Ritalin) — stimulant. Pure DAT/NET reuptake inhibitor;
    /// no release.
    #[must_use]
    pub fn stimulant_methylphenidate() -> Self {
        Self {
            name: "methylphenidate".into(),
            bindings: Vec::new(),
            // NET occupied at lower doses than DAT: PET ED50 0.14 vs
            // 0.25 mg/kg (Hannestad et al. 2010, Biol Psychiatry 68:854).
            transporter_bindings: vec![
                TransporterBinding {
                    transporter: TransporterType::Dat,
                    ec50: 0.15,
                    hill_coeff: 1.3,
                    emax: 0.75,
                },
                TransporterBinding {
                    transporter: TransporterType::Net,
                    ec50: 0.085,
                    hill_coeff: 1.3,
                    emax: 0.75,
                },
            ],
            half_life: 10_800.0, // ~3 hours
            onset_delay: 7200.0, // Tmax 1.5–2 h (immediate release)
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
    /// One-compartment model with first-order absorption and elimination
    /// (Bateman function), normalized so the peak concentration equals `dose`
    /// at `onset_delay` (Tmax). See [`Absorption`] for degenerate parameters.
    #[cfg(test)]
    pub(crate) fn tick_pk(&mut self, dt: f32) {
        let absorption = Absorption::for_profile(&self.profile);
        self.tick_pk_with(dt, absorption);
    }

    /// [`Self::tick_pk`] with a precomputed absorption profile.
    #[inline]
    fn tick_pk_with(&mut self, dt: f32, absorption: Absorption) {
        self.time_since_admin += dt;
        self.plasma_concentration =
            self.dose * absorption.relative_concentration(self.time_since_admin);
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

// ── Absorption ─────────────────────────────────────────────────────

/// Plasma concentration time course (relative to the peak) for one profile.
///
/// - `Bateman`: `norm·(e^(−ke·t) − e^(−ka·t))`, with `ka` solved so the
///   peak falls at Tmax (`ln(ka/ke)/(ka − ke) = Tmax`).
/// - `Coincident`: the `ka = ke` limit, `(t/T)·e^(1 − t/T)` with `T = 1/ke`.
///   Used when the requested Tmax is at or beyond `1/ke`, the longest Tmax
///   first-order kinetics can produce for that half-life.
/// - `Instant`: no absorption phase (`Tmax ≤ 0`), `e^(−ke·t)`.
/// - `RampThenGone`: no valid half-life; linear rise to the peak at Tmax,
///   then eliminated.
#[derive(Debug, Clone, Copy, PartialEq)]
enum Absorption {
    Bateman { ka: f32, ke: f32, norm: f32 },
    Coincident { tmax: f32 },
    Instant { ke: f32 },
    RampThenGone { tmax: f32 },
}

impl Absorption {
    fn for_profile(profile: &DrugProfile) -> Self {
        Self::new(profile.onset_delay, profile.half_life)
    }

    fn new(tmax: f32, half_life: f32) -> Self {
        if !(half_life > 0.0 && half_life.is_finite()) {
            return Self::RampThenGone { tmax };
        }
        let ke = core::f32::consts::LN_2 / half_life;
        if !(tmax > 0.0 && tmax.is_finite()) {
            return Self::Instant { ke };
        }
        let x = ke * tmax;
        // Near x = 1 the root approaches the double root r = 1 and the
        // Bateman difference loses precision; the coincident limit is exact
        // there to within the tolerance.
        if x >= 0.98 {
            return Self::Coincident { tmax: 1.0 / ke };
        }
        let r = solve_rate_ratio(x);
        let ka = r * ke;
        let peak = (-ke * tmax).exp() - (-ka * tmax).exp();
        if peak > 0.0 && peak.is_finite() {
            Self::Bateman {
                ka,
                ke,
                norm: 1.0 / peak,
            }
        } else {
            Self::Coincident { tmax: 1.0 / ke }
        }
    }

    #[inline]
    fn relative_concentration(self, t: f32) -> f32 {
        let c = match self {
            Self::Bateman { ka, ke, norm } => norm * ((-ke * t).exp() - (-ka * t).exp()),
            Self::Coincident { tmax } => {
                let x = t / tmax;
                x * (1.0 - x).exp()
            }
            Self::Instant { ke } => (-ke * t).exp(),
            Self::RampThenGone { tmax } => {
                if t < tmax {
                    t / tmax
                } else if t <= tmax {
                    1.0
                } else {
                    0.0
                }
            }
        };
        if c.is_finite() {
            c.clamp(0.0, 1.0)
        } else {
            0.0
        }
    }
}

/// Solve `ln(r) = x·(r − 1)` for `r > 1`, given `0 < x < 1`.
///
/// `r = ka/ke`. Newton's method from above the root converges monotonically
/// because the function is concave; ≤ 9 iterations for `x ≤ 0.98`.
fn solve_rate_ratio(x: f32) -> f32 {
    let mut r = (2.0 / x) * (2.0 / x).ln().max(1.0);
    for _ in 0..30 {
        let f = r.ln() - x * (r - 1.0);
        let fp = 1.0 / r - x;
        if fp >= 0.0 {
            break;
        }
        let next = r - f / fp;
        if next.is_nan() || next <= 1.0 {
            break;
        }
        let done = (next - r).abs() <= 1e-6 * r;
        r = next;
        if done {
            break;
        }
    }
    r
}

/// Small memo of solved absorption profiles keyed by `(Tmax, half_life)` bits.
#[derive(Debug, Clone, Default)]
struct AbsorptionCache {
    entries: Vec<(u32, u32, Absorption)>,
}

impl AbsorptionCache {
    const MAX_ENTRIES: usize = 32;

    #[inline]
    fn get(&mut self, profile: &DrugProfile) -> Absorption {
        let key = (profile.onset_delay.to_bits(), profile.half_life.to_bits());
        if let Some(&(_, _, a)) = self.entries.iter().find(|(t, h, _)| (*t, *h) == key) {
            return a;
        }
        let a = Absorption::for_profile(profile);
        if self.entries.len() >= Self::MAX_ENTRIES {
            self.entries.clear();
        }
        self.entries.push((key.0, key.1, a));
        a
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
/// Baseline shift per unit of effective release for a releasing agent.
const RELEASER_BASELINE_GAIN: f32 = 0.3;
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
    /// Solved absorption profiles (derived data; rebuilt on demand).
    #[serde(skip)]
    absorption: AbsorptionCache,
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
            absorption: AbsorptionCache::default(),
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
            let absorption = self.absorption.get(&drug.profile);
            drug.tick_pk_with(dt, absorption);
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
            // Transmitter elevation from release and reuptake blockade drives
            // agonist-like adaptation at that transmitter's own receptors.
            let mut indirect = [0.0_f32; N_TRANSMITTERS];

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
                            // transporter_bindings). Not a receptor ligand.
                            reuptake_block[target] = (reuptake_block[target] + effective).min(1.0);
                        }
                        DrugMechanism::Releaser => {
                            let t = receptor_to_transmitter(binding.receptor);
                            let avail = mean_availability(&self.receptors, t);
                            pending.baseline_offset[target] +=
                                (occ * avail).clamp(0.0, 1.0) * RELEASER_BASELINE_GAIN;
                            indirect[target] = (indirect[target] + occ).min(1.0);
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

            // Indirect agonism: the fraction of reuptake blocked (plus any
            // release) acts on every receptor of the transmitter, so chronic
            // SSRIs, stimulants and releasers desensitize them (tolerance,
            // withdrawal, and the SSRI 5-HT1A autoreceptor lag).
            for target in TransmitterTarget::ALL {
                let i = target as usize;
                let drive = (indirect[i] + reuptake_block[i] * MAX_REUPTAKE_BLOCK).min(1.0);
                if drive > 0.0 {
                    for &receptor in transmitter_receptors(target) {
                        agonist.add(receptor, drive);
                    }
                }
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
    // Postsynaptic receptors only: 5-HT1A is the raphe autoreceptor, whose
    // desensitization acts through raphe firing instead (see BrainState).
    let pairs = [
        (deviation(&receptors.ht2a), TransmitterTarget::Serotonin),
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

/// Receptor subtypes through which a transmitter acts (for indirect agonism).
fn transmitter_receptors(target: TransmitterTarget) -> &'static [ReceptorSubtype] {
    match target {
        TransmitterTarget::Serotonin => &[
            ReceptorSubtype::Ht1a,
            ReceptorSubtype::Ht2a,
            ReceptorSubtype::Ht2c,
        ],
        TransmitterTarget::Dopamine => &[ReceptorSubtype::D1, ReceptorSubtype::D2],
        TransmitterTarget::Norepinephrine => &[
            ReceptorSubtype::Alpha1,
            ReceptorSubtype::Alpha2,
            ReceptorSubtype::Beta,
        ],
        _ => &[],
    }
}

/// Mean availability of a transmitter's receptors (1.0 if none are modeled).
fn mean_availability(receptors: &ReceptorMap, target: TransmitterTarget) -> f32 {
    let subtypes = transmitter_receptors(target);
    if subtypes.is_empty() {
        return 1.0;
    }
    subtypes
        .iter()
        .map(|&r| receptors.get(r).availability)
        .sum::<f32>()
        / subtypes.len() as f32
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
        let mut drug = ActiveDrug::new(DrugProfile::ssri_sertraline(), 0.8);
        // At t=0, concentration is 0
        assert!(drug.plasma_concentration < f32::EPSILON);

        // First-order absorption rises fast then rounds off: well over half
        // the peak by Tmax/2, and exactly the dose at Tmax.
        drug.tick_pk(10_800.0);
        let half = drug.plasma_concentration;
        assert!(half > 0.5 * 0.8 && half < 0.8, "{half}");
        drug.tick_pk(10_800.0);
        assert!((drug.plasma_concentration - 0.8).abs() < 1e-3);
    }

    #[test]
    fn test_pk_peak_is_at_tmax() {
        for profile in [
            DrugProfile::ssri_fluoxetine(),
            DrugProfile::ssri_sertraline(),
            DrugProfile::benzodiazepine_diazepam(),
            DrugProfile::benzodiazepine_alprazolam(),
            DrugProfile::stimulant_amphetamine(),
            DrugProfile::stimulant_methylphenidate(),
        ] {
            let tmax = profile.onset_delay;
            let a = Absorption::for_profile(&profile);
            assert!(matches!(a, Absorption::Bateman { .. }), "{}", profile.name);
            let at = |t: f32| a.relative_concentration(t);
            assert!(
                (at(tmax) - 1.0).abs() < 1e-3,
                "{}: {}",
                profile.name,
                at(tmax)
            );
            assert!(
                at(0.9 * tmax) < at(tmax) && at(1.1 * tmax) < at(tmax),
                "{}",
                profile.name
            );
        }
    }

    #[test]
    fn test_pk_peak_and_elimination() {
        let mut drug = ActiveDrug::new(DrugProfile::benzodiazepine_alprazolam(), 1.0);
        drug.tick_pk(5400.0); // Tmax 1.5 h
        assert!((drug.plasma_concentration - 1.0).abs() < 0.01);

        // After one half-life (11 hours), concentration should be ~0.5
        drug.tick_pk(39_600.0);
        assert!((drug.plasma_concentration - 0.5).abs() < 0.05);
    }

    #[test]
    fn test_pk_degenerate_profiles() {
        // Tmax beyond 1/ke: falls back to the ka = ke limit, peak 1 at 1/ke.
        let a = Absorption::new(10_000.0, 3600.0);
        assert!(matches!(a, Absorption::Coincident { .. }));
        let t_peak = 3600.0 / core::f32::consts::LN_2;
        assert!((a.relative_concentration(t_peak) - 1.0).abs() < 1e-4);
        // No absorption phase.
        let a = Absorption::new(0.0, 3600.0);
        assert!((a.relative_concentration(0.0) - 1.0).abs() < 1e-6);
        assert!((a.relative_concentration(3600.0) - 0.5).abs() < 1e-4);
        // Invalid half-life: ramp to peak, then gone.
        let a = Absorption::new(100.0, 0.0);
        assert!((a.relative_concentration(50.0) - 0.5).abs() < 1e-6);
        assert!(a.relative_concentration(101.0) < f32::EPSILON);
        for t in [0.0, 1.0, 1e9, f32::MAX] {
            for a in [
                Absorption::new(21_600.0, 432_000.0),
                Absorption::new(1.0, 1.0),
                Absorption::new(f32::NAN, 10.0),
            ] {
                let c = a.relative_concentration(t);
                assert!((0.0..=1.0).contains(&c), "{a:?} at {t}: {c}");
            }
        }
    }

    #[test]
    fn test_solve_rate_ratio() {
        for x in [1e-4_f32, 0.035, 0.0945, 0.46, 0.9, 0.97] {
            let r = solve_rate_ratio(x);
            assert!(r > 1.0);
            assert!(
                (r.ln() / (r - 1.0) - x).abs() < 1e-4 * x.max(0.01),
                "x={x} r={r}"
            );
        }
    }

    #[test]
    fn test_pk_elimination_to_negligible() {
        let mut drug = ActiveDrug::new(DrugProfile::stimulant_methylphenidate(), 0.5);
        // Skip through many half-lives (3hr half-life, go 30 hours)
        drug.tick_pk(7200.0); // absorb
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
    fn test_amphetamine_releases_ne_more_potently_than_da() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        let (da0, ne0) = (nt.dopamine.baseline, nt.norepinephrine.baseline);
        // Low dose: NE release (lower EC50) dominates.
        pharm.administer(DrugProfile::stimulant_amphetamine(), 0.08);
        run(&mut pharm, &mut nt, 60.0, 3.0 * 3600.0);
        let da_rise = nt.dopamine.baseline - da0;
        let ne_rise = nt.norepinephrine.baseline - ne0;
        assert!(ne_rise > da_rise, "NE +{ne_rise} vs DA +{da_rise}");
        // A releaser does not occupy D1 as a ligand, but its dopamine drive
        // still adapts D1/D2 (indirect agonism).
        assert!(pharm.receptors.d1.occupancy_ema > 0.0);
        assert!(pharm.receptors.d2.occupancy_ema > 0.0);
    }

    #[test]
    fn test_methylphenidate_net_at_least_dat() {
        let mph = DrugProfile::stimulant_methylphenidate();
        let ec50 = |t: TransporterType| {
            mph.transporter_bindings
                .iter()
                .find(|b| b.transporter == t)
                .map(|b| b.ec50)
                .unwrap_or(f32::MAX)
        };
        assert!(ec50(TransporterType::Net) <= ec50(TransporterType::Dat));
    }

    #[test]
    fn test_chronic_ssri_desensitizes_serotonin_receptors() {
        let mut pharm = PharmacologyState::default();
        let mut nt = NeurotransmitterProfile::default();
        for _ in 0..14 {
            pharm.administer(DrugProfile::ssri_sertraline(), 0.6);
            run(&mut pharm, &mut nt, 300.0, 86_400.0);
        }
        // Two weeks of reuptake blockade: 5-HT1A autoreceptors desensitize.
        assert!(
            pharm.receptors.ht1a.availability < 0.8,
            "{}",
            pharm.receptors.ht1a.availability
        );
        // Transporter-only drug: no direct ligand at dopamine receptors.
        assert!((pharm.receptors.d1.availability - 1.0).abs() < 1e-6);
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
