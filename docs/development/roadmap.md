# Development Roadmap

> **Status**: Released | **Current**: 1.2.0

## Accuracy Follow-ups (P(-1) audit, 2026-11-20)

Found by the 1.2.0 external domain review and deliberately **not** changed in
1.2.0: each re-tunes timescales or mechanisms that every consumer's simulation
feels, so each needs its own decision.

- [ ] **Production/clearance NT model** — levels relax to `baseline`, so
      `synthesis_rate` modifiers (raphe 5-HT1A feedback, IDO tryptophan
      depletion, estradiol, photoperiod) only change refill speed, never the
      steady state. Model `dL/dt = P·s − k_c·L`.
- [ ] **SSRI therapeutic lag** — 5-HT1A autoreceptor desensitization under
      chronic SSRI (Blier & de Montigny 1994); SSRIs currently bind no receptor.
- [ ] **Allostatic load / sensitization timescale** — one `stress(0.8)` makes
      `is_chronic()` true after ~14 min for ~5 h; load should build over
      weeks of sustained elevation (McEwen 1998, NEJM 338:171). Sensitization
      τ is ~2.8 h, not days.
- [ ] **HPA time constants** — cortisol half-life ~66 min (Weitzman 1971) vs
      ~7 min modeled; ACTH 10–19 min; CRH lacks first-order clearance, so
      recovery takes ~3.3 h vs 60–90 min observed.
- [ ] **PK timing** — `onset_delay` (time to peak) is 2–8× short vs labels
      (fluoxetine 6–8 h, sertraline 4.5–8.4 h, alprazolam 1–2 h with t½ ~11 h,
      diazepam 1–1.5 h, amphetamine IR ~3 h, methylphenidate IR 1.5–2 h).
      Consider a Bateman absorption curve.
- [ ] **Stimulant mechanisms** — amphetamine is a DA/NE *releaser* (NE ≈ 3.5×
      more potent; Rothman 2001, Synapse 39:32), not a D1/D2 agonist; add a
      `Releaser` mechanism. Methylphenidate's NET affinity should be ≥ DAT
      (Hannestad 2010).
- [ ] **Sleep architecture** — 8 h gives N3 27.5% / REM 17% vs typical
      15–20% / 20–25%; N3 should track Process S and REM periods lengthen each
      cycle (~10 → 30–40 min).
- [ ] **Inflammation timescale** — infection-driven sickness resolves in ~5 min;
      sickness behavior lasts hours to days (Dantzer 2008).
- [ ] **Spiking fidelity** — only each neuron's last spike propagates (spikes
      lost when ISI < delay; needs per-synapse queues); `time_ms` is `f32` and
      loses ms precision after ~2–4 h simulated; LIF has no refractory period.
- [ ] **Exact region couplings** — couplings apply drive and relaxation as
      separate exponential updates; a combined exact update per coupling would
      make `BrainState` sub-stepping unnecessary.

## Backlog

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
