# Development Roadmap

> **Status**: Released | **Current**: 2.1.0 (Cyrius, 2026-12-24) | **Next**: 2.1.x maintenance, then 2.2.x's
> modelling. The Rust crate stays on crates.io as 1.x.
>
> Done items leave this file, and the CHANGELOG keeps them: the port (M0–M8, [the port plan](mastishk-port-plan.md)
> §13), the 1.x accuracy follow-ups and API items that 1.2.1 and 1.3.0 shipped, 2.0.1's P(-1) audit, 2.0.2's
> static-data patch for bhava's re-pin, and 2.1.0's move to cyrius 6.7.24, which closed every row of the ledger of
> stand-ins (the plan's §10). What follows is open work only, by release line. 2.1.0 took the number planned for the
> modelling line, so each planned minor below is one higher than in 2.0.2's roadmap.

## 2.1.x: maintenance (no API change)

A golden row changes only where a repair needs it, and the CHANGELOG gives the reason.

### The maintainer's: retire the port's scaffolding

- The maintainer deletes `rust-old/`. Since 2.0.1 nothing reads it: the generators read `spec_values.py`, and
  `scripts/surface_parity.py` and `scripts/rust_test_ledger.py` are retired. Their records stay: 593 of 593 public
  items, 325 of 325 tests.
- The crates.io deprecation notice for 1.3.x. This is the maintainer's call on how: crates.io shows only a published
  crate's README, and the Rust crate is never re-released. **A notice, never a yank:** bhava 2.x on crates.io depends
  on `mastishk = "1"` under its `neuroscience` feature, and secureyeoman resolves it through bhava 2.0.0.

### 2.1.x performance

Each change is measured before and after in `docs/benchmarks-rust-v-cyrius.md`, and leaves every golden row
bit-identical. Speed is measured, not gated.
- **The `exp` cache** (the open decision in [`state.md`](state.md)): memoize correctly rounded `exp` by the argument's
  bits. A 16 ms BrainState step makes 79 calls with 31 distinct arguments. The circuit's 32 calls share one argument
  in 31 of them, and the spiking network's 40 LIF neurons share one argument a tick.
  - **Not as a static global table** (2.0.2). cycc counts every global toward its 131,072 B `large static data`
    advisory, and a default build keeps every global, so a memo table would reach every consumer's build whatever it
    calls (`CYRIUS_DCE=1` drops the ones no reachable code uses, since cyrius 6.7.21). A process-wide mutable cache is
    also state shared across callers.
  - Keep the memo per step, on the stack or in caller-owned scratch (31 distinct arguments a step), or in
    MskBrainState's owned memory (D8: reserved in advance, no allocation in a steady-state tick).
  - `scripts/static_data.sh` fails the gates when mastishk's own static data passes its budget (6,400 B on x86_64).
- **Call overhead** in the call-bound twins (the composites, `brain_mood_modifiers`, `pharmacology_tick_idle`). 2.1.0
  inlines the minimum, maximum and clamp, and the receptors' at-rest check, which cyrius 6.7.23's `#inline` takes. What
  is left is the one-line readings each composite calls: the same attribute where a bench shows it.

### 2.1.x: the class F model (undecided: the maintainer's call)

- **`gen.py --f32`**, which ADR 005 planned and 2.0.2 found never built. It would model 1.3.0's f32 path, at least
  `brain_mood_modifiers` over gen.py's brain states and the three bhava sessions, and report each row family's largest
  relative difference from the f64 reference and every discrete flip. It would stand on `spec_values.py` (1.3.0's
  constants, defaults and f32 types) and `mpfr_ref.py`'s binary32 primitives, so it needs no Rust text (ADR 001).
- Why it might be wanted: bhava's ADR 009 row 24 makes its neuroscience boundary class F and plans its own f32 model
  of mastishk 1.3.0 meanwhile; a model here would let bhava cite mastishk's measurement instead.
- Its size: large, since BrainState's tick must be modelled in f32, sub-steps and all.

### Consumers

- bhava's Cyrius port (3.1.3, in its own repository) pins 2.0.2 under its `neuroscience` feature. To re-pin 2.1.0 it
  needs cyrius 6.7.23 or later. bhava 2.x on crates.io stays on 1.x.

## 2.2.x: modelling and API refinements

These change results or add API, so their golden rows change on purpose, each with its reason in the CHANGELOG.
- **Exact region couplings.** Each coupling applies drive and relaxation as separate exponential updates. One exact
  update per coupling would make BrainState's sub-stepping unnecessary. Accuracy is already handled by the
  sub-stepping, so the gain is speed.
- **The SSRI late rise near saturation.** On daily sertraline (0.6), waking serotonin jumps from 0.747 to 0.876, then
  rises to 0.908 over 21 days, near the top of the normalized range (1.2.1's note). The late rise is squeezed against
  the ceiling.
- **API refinements the port surfaced**, such as parameter records for long argument lists (rasayan plans the same).
- **Non-finite inputs** (2.0.1 audit M3). As in Rust, `stimulate(NaN)` and `fire_dopamine_burst(NaN)` leave the level
  NaN for good, and a NaN or +inf onset delay keeps a drug in the tick forever: no stimulus or profile parameter is
  checked. A refusal or a guard, decided once for every input, changes the API.
- **New modelling's reference.** From 2.2 a feature has no Rust text to port. An ADR must say what stands in for the
  spec: the published formula, with its citation, modelled in gen.py before the Cyrius code. ADR 001's accuracy rule
  is unchanged.

## 2.3.x–2.7.x: completeness

From the exhaustive domain audit of 2026-03-31: each item is proven, published neuroscience with behavioural-level
significance. One theme per minor line, in dependency order. 2.3's drugs act on receptors 2.0 already has, except
mGluR5. 2.5's regions carry 2.4's modulators: NPY and CRH in the BNST, the opioids and substance P in the PAG, NE's
inverted U in the PFC subregions.

### 2.3.x: pharmacology

- Negative allosteric modulator (NAM): flumazenil (benzodiazepine reversal), mGluR5 NAMs (anxiety)
- Inverse agonism, distinct from antagonism (it reduces constitutive activity)
- CYP450 drug metabolism: isoform tags on DrugProfile, a metabolic competition model
- Buspirone preset: 5-HT1A partial agonist
- Aripiprazole preset: D2 partial agonist and 5-HT1A partial agonist
- Buprenorphine preset: mu-opioid partial agonist

### 2.4.x: neuromodulators

- Neuropeptide Y (NPY): the strongest endogenous anxiolytic, opposing CRH in the amygdala
- Vasopressin: social behaviour, pair bonding, aggression, the V1a receptor
- Dynorphin and the kappa-opioid receptor: the stress → dysphoria pathway
- Substance P and the NK1 receptor: pain-mood coupling
- NE's inverted U for the PFC (Yerkes-Dodson)

### 2.5.x: brain regions

- PFC subregions: dlPFC (working memory), vmPFC (value and emotion regulation), OFC (reversal learning)
- Periaqueductal gray (PAG): pain modulation, defensive behaviour
- Bed nucleus of the stria terminalis (BNST): sustained anxiety
- Thalamus: sensory relay, attention gating

### 2.6.x: computational models

- Drift-diffusion model (DDM): two-choice decision-making
- Rescorla-Wagner associative learning
- Wilson-Cowan population dynamics
- FitzHugh-Nagumo spiking model
- Attractor networks: working memory, pattern completion

### 2.7.x: remaining proven systems

- Adenosine as a general neuromodulator
- Glycine co-transmission, the obligate NMDA co-agonist
- Nitric oxide retrograde signalling
- The H3 histamine autoreceptor
- Astrocyte regulation of synaptic transmission

### The completeness criteria (the 2.x line)

2.0.0's figures are in parentheses.
- 30+ neuromodulators and transmitters (12)
- 25+ receptor subtypes (19)
- 14+ brain regions (10)
- Computational learning models: TD (a TdLearner in 2.0.0), Rescorla-Wagner, DDM
- The complete pharmacological mechanism set. 2.0.0 has agonist, partial agonist, antagonist, PAM, reuptake
  inhibitor and releaser; inverse agonist and NAM are missing.
- Withdrawal and rebound dynamics validated against clinical timelines. Since 1.2.0 both are reachable, and they fade
  as the receptors recover.
- Every parameter validated against published literature, with citations
- 500+ tests (325 Rust tests ported, plus the Cyrius suites' assertions and the golden corpus)
- Benchmark regression tracking with a history of three or more points (`docs/benchmarks-rust-v-cyrius.md` records
  each twin's milestones)

## Unscheduled: integration

- **A daimon client** for agent registration. It waits for daimon's Cyrius client library: daimon 2.5.6 has none.
- **A hoosh client** for LLM-powered neuroscience queries. hoosh 3.0.2 has its library, `dist/hoosh-client.cyr`. What is
  left is mastishk's side: which queries, an optional profile that carries the client, and its tests.
- **MCP tools**: `mastishk_neurotransmitters`, `mastishk_sleep`, `mastishk_stress`, `mastishk_circadian`,
  `mastishk_circuit`. bote 3.9.0 has the server library, `dist/bote-core.cyr`, and rasayan's `[lib.mcp]` is the model.
  What is left is the tools' schemas and handlers, their profile, and their golden rows.
