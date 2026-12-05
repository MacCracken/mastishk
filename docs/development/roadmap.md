# Development Roadmap

> **Status**: Released | **Current**: 2.0.0 (Cyrius). The Rust crate stays on crates.io as 1.x.
>
> **Done**: the port to Cyrius, released as 2.0.0 (2026-12-04) under
> [mastishk-port-plan.md](mastishk-port-plan.md). The items below predate the port; plan §12 places them.

## After 2.0.0 (plan §12)

- **2.0.x** (no API change):
  - the maintainer deletes `rust-old/`, after the generators read the spec from the tag `1.3.0` instead
    ([`state.md`](state.md) says what reads it);
  - `scripts/surface_parity.py` and `scripts/rust_test_ledger.py` retire, and their records stay;
  - bhava moves to 2.0, in its own repository, as a Cyrius port or through the JSON boundary;
  - the upstream drafts in [`issues/`](issues/) are filed and followed;
  - performance work, beginning with the open `exp` cache decision ([`state.md`](state.md)).
- **2.1.x**: the open accuracy follow-up below (exact region couplings), the SSRI late-rise caveat near saturation,
  and the API refinements the port surfaced, such as parameter records for long argument lists.
- **2.2.x onward**: the "Road to v2.0" list below (pharmacology, neuromodulators, regions, computational models).
  Its version label predates the port, so it moves behind 2.0.0.
- A deprecation notice for crates.io 1.3.x.

## Accuracy Follow-ups (P(-1) audit, 2026-11-20)

Found by the 1.2.0 external domain review. Eight landed in 1.2.1; see the
CHANGELOG for numbers and citations.

- [x] **Production/clearance steady state** (1.2.1) — the serotonin synthesis
      multiplier (raphe, IDO depletion, estradiol, photoperiod, gut) now
      shifts the steady-state baseline through the production/clearance odds
      mapping, not just refill speed.
- [x] **SSRI therapeutic lag** (1.2.1) — reuptake blockade drives indirect
      agonism at 5-HT receptors; 5-HT1A autoreceptors desensitize over ~2
      weeks and raphe feedback weakens (Blier & de Montigny 1994).
- [x] **Allostatic load / sensitization timescale** (1.2.1) — load builds over
      ~10 days of sustained elevation and clears over ~30 days; sensitization
      τ ≈ 4 days.
- [x] **HPA time constants** (1.2.1) — cortisol t½ 66 min, ACTH t½ 10 min, CRH
      first-order clearance, saturating adrenal output with pituitary feedback.
- [x] **PK timing** (1.2.1) — label Tmax values and Bateman absorption.
- [x] **Stimulant mechanisms** (1.2.1) — `DrugMechanism::Releaser`;
      amphetamine releases NE ~3.5× more potently than DA; methylphenidate
      NET ≥ DAT.
- [x] **Sleep architecture** (1.2.1) — N3 tracks Process S, REM lengthens per
      cycle; ~17% N3 / ~25% REM on a normal night.
- [x] **Inflammation timescale** (1.2.1) — cytokines peak ~2.5 h, sickness
      ~6–8 h, resolved within 2–3 days.
- [x] **Spiking event queue + f64 clock** (1.2.1) — every spike is delivered;
      no precision loss over long runs.
- [x] **LIF refractory period** (1.3.0) — `LifNeuron::refractory_ms`, default 2 ms.
- [x] **NREM2 return after NREM3** (1.3.0) — `SleepState::post_nrem3`; cycles
      run NREM2 → NREM3 → NREM2 → REM.
- [ ] **Exact region couplings** — couplings apply drive and relaxation as
      separate exponential updates; a combined exact update per coupling would
      make `BrainState` sub-stepping unnecessary (performance only; accuracy is
      already handled by sub-stepping).
- [x] **Allostatic/HPA tunables** (1.3.0) — `HpaState::kinetics`
      (`HpaKinetics`), with `scale_load_timescales` for game pacing.

## Backlog

### Simulation API

- [x] `SpikingNetwork` external input currents (1.3.0) and an active-network
      benchmark (`spiking_network_100n_active_tick_0_5ms`).

### AI Integration

- [ ] Daimon client for agent registration
- [ ] Hoosh client for LLM-powered neuroscience queries
- [ ] MCP tools: `mastishk_neurotransmitters`, `mastishk_sleep`, `mastishk_stress`, `mastishk_circadian`, `mastishk_circuit`

---

# Road to v2.0 — World-Class Completeness

> Based on exhaustive domain audit (2026-03-31). Every item below represents proven,
> published neuroscience with behavioral-level significance.

## Pharmacological Completeness

- [ ] Negative allosteric modulator (NAM) — flumazenil (BZD reversal), mGluR5 NAMs (anxiety)
- [ ] Inverse agonism — distinct from antagonism (reduces constitutive activity)
- [ ] CYP450 drug metabolism — isoform tags on DrugProfile, metabolic competition model
- [ ] Buspirone preset — 5-HT1A partial agonist
- [ ] Aripiprazole preset — D2 partial agonist + 5-HT1A partial agonist
- [ ] Buprenorphine preset — mu-opioid partial agonist

## Neuromodulator Completeness

- [ ] Neuropeptide Y (NPY) — strongest endogenous anxiolytic, opposes CRH in amygdala
- [ ] Vasopressin — social behavior, pair bonding, aggression, V1a receptor
- [ ] Dynorphin + kappa-opioid receptor — stress→dysphoria pathway
- [ ] Substance P + NK1 receptor — pain-mood coupling
- [ ] NE inverted-U for PFC — Yerkes-Dodson

## Brain Region Expansion

- [ ] PFC subregions: dlPFC (working memory), vmPFC (value/emotion regulation), OFC (reversal learning)
- [ ] Periaqueductal gray (PAG) — pain modulation, defensive behavior
- [ ] Bed nucleus of stria terminalis (BNST) — sustained anxiety
- [ ] Thalamus — sensory relay, attention gating

## Computational Models

- [ ] Drift-diffusion model (DDM) — two-choice decision-making
- [ ] Rescorla-Wagner associative learning
- [ ] Wilson-Cowan population dynamics
- [ ] FitzHugh-Nagumo spiking model
- [ ] Attractor networks — working memory, pattern completion

## Remaining Proven Systems

- [ ] Adenosine as general neuromodulator
- [ ] Glycine co-transmission — obligate NMDA co-agonist
- [ ] Nitric oxide retrograde signaling
- [ ] H3 histamine autoreceptor
- [ ] Astrocyte regulation of synaptic transmission

## v2.0 Criteria

- [ ] 30+ neuromodulators/transmitters
- [ ] 25+ receptor subtypes
- [ ] 14+ brain regions
- [ ] Computational learning models (TD, Rescorla-Wagner, DDM)
- [ ] Complete pharmacological mechanism set (agonist, partial agonist, antagonist, inverse agonist, PAM, NAM, reuptake inhibitor)
- [ ] Withdrawal/rebound dynamics validated against clinical timelines (1.2.0: both are now reachable and fade with receptor recovery)
- [ ] All parameters validated against published literature with citations
- [ ] 500+ tests
- [ ] Benchmark regression tracking with 3+ point history
