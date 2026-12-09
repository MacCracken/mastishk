# P(-1) audit for 2.0.1

The hardening pass on 2.0.0 (CLAUDE.md's P(-1) process), to be released as 2.0.1. This file is the audit's ledger. It
holds what was checked, every finding with its evidence, the decisions the maintainer is asked for, the repair plan by
part, and each finding's outcome as the parts land. jantu's ledger of its own 2.0.1 audit
(`jantu/docs/development/audit-2.0.1.md`) set the format.

## Method (part 1, 2026-12-04)

- **Intent read first:** the roadmap, the port plan (§10's upstream ledger, §12), the CHANGELOG and the issues folder.
- **Sweep and baseline:** nothing changed after the 2.0.0 commit (`5ec6041`, tag `2.0.0`).
  - Its gate run at M8 part 3 is the sweep: exit 0 in 616 s, the corpus of 112,786 rows on four targets, coverage 630
    of 633 functions.
  - Its release benchmark record (`docs/benchmarks-rust-v-cyrius.md`, "At the release") is the baseline.
  - On GitHub, CI on `main` and the release workflow on the tag both passed. The release carries the tarball,
    `SHA256SUMS` and the binary.
- **Deep review:** four independent reads of `src/`, each against `rust-old/` and CLAUDE.md's rules, and each
  confirming what it could with a probe program. jantu's 2.0.1 findings served as a checklist of defect classes, not as
  claims. The four reads:
  - the text layer and the input surface: `json`, `error`, `debug`, `logging`, `fmtf`'s use, and every module's JSON
    readers on hostile documents;
  - memory and math: `mathx`, `owned`, `spike_heap`, `crmath`'s edges, and the seven owned types' lifetimes;
  - the behaviour modules, first half: neurotransmitter, receptor, pharmacology, hpa, chronobiology, sleep,
    inflammation, gut_brain, autonomic;
  - the behaviour modules, second half: regions, dmn, eeg, circuit, coupling, brain, bridge, biochemistry.

  The tooling, CI and docs were reviewed by hand. The probes are kept outside the repository (`build/audit/`), and
  each finding below quotes their output.
- **Extra fuzzing:** copies of both harnesses, run once over 1,000,000 inputs each, with a new seed
  (`0x9E3779B97F4A7C15`), under `--poison=ab --bounds`. Both passed: mastishk in 253 s, biochemistry in 71 s.
- **Upstream:** cyrius is still at 6.7.18. rasayan, kimiya and pravash are at their vendored 2.0.1, impetus at 2.0.0,
  and all three vendoring checks pass (crmath, str_debug, fmtf). No stand-in (L1, L2, L4, L5) can be retired yet.

## Findings

Categories:
- **bug**: wrong behaviour reachable through the public API;
- **hardening**: robustness against hostile or extreme input, or a latent defect;
- **divergence**: differs from what the spec or the ADRs say;
- **perf**: bit-identical speed;
- **doc**, **rule**, **tooling**, **test**.

"Rust the same" marks hardening where 1.3.0 behaves identically, so a repair changes a transcribed behaviour.

### Memory and contracts

| ID | Where | Category | Finding | Evidence | Part |
|---|---|---|---|---|---|
| S1 | `_msk_buf_push` (`src/owned.cyr:131`) and `msk_spiking_network_add_neuron` (`src/spiking.cyr:547`); through them `msk_drug_profile_add_binding`, `_add_transporter_binding`, `msk_spiking_network_push_neuron`, `_push_synapse`, and the moves `msk_circuit_add_population`, `msk_pharmacology_state_administer` | **bug** (memory safety) | A push reserves before it reads its argument. Pushing an element of the same container, as in Rust's `net.add_neuron(net.neurons[0].clone())`, therefore reads freed memory. It is silent below 4 KiB; above that the old block is unmapped and the process faults | probes: 64 neurons, then neuron 0 added: exit 139. 128 bindings, then binding 0: exit 139. Poisoned build: the pushed neuron's kind and `v` read `0xa5a5…`; a circuit's own population moved back in has name pointer `0xa5a5…` | 2 |
| S2 | the clones of DrugProfile, ActiveDrug, PharmacologyState and BrainState; `add_binding` on an emptied profile (probe) and `add_population` on a dropped circuit (reading: `alloc_via(0, …)`); `msk_pharmacology_state_administer` | hardening | An emptied value (moved-from or dropped: owner 0) faults when it is cloned or grown in four of the seven owned types, while Circuit, NeuralPopulation and SpikingNetwork fall back to the freelist. Administering a moved-from profile again is accepted as a nameless drug with half-life 0; Rust refuses the reuse at compile time | probes: cloning a moved-from profile, a dropped PharmacologyState, a dropped BrainState and a dropped ActiveDrug each exit 139. A dropped circuit and network clone with tag 0. A second administer answers Ok, with 2 drugs and the second named "" | 2 |
| S3 | `msk_spiking_neuron_izhikevich`, `_lif` (`src/spiking.cyr:253, 262`); `msk_active_drug_new` (`src/pharmacology.cyr:888`) | hardening (low) | These constructors zero `*out` before copying an argument that may lie inside it, so `msk_spiking_neuron_lif(&sn, &sn.lif)` yields a zeroed payload | probe: `v_rest` bits 0, expected `0xc050400000000000` | 2 |
| S4 | `msk_brain_state_tick`, at step 22 (`_msk_circuit_propagate`) | **bug** (contract) | A circuit past 32 populations grows its input scratch on the first tick after it grows. If that allocation is refused, the tick returns `MSK_ERR_OUT_OF_MEMORY` after steps 0–21 (and any earlier sub-steps) have been applied. The tick's doc lists only the dt errors, "with the brain unchanged", and the migration guide promises that a failing function leaves its state as it was. Rust aborts here | probe: 40 populations, the circuit's allocator refusing: code 8; circadian phase 8 → 8.000139; cortisol baseline 0.2 → 0.216; the ledger's multiplier moved; sleep and EEG not stepped | 2 |
| S5 | the six presets' docs (`src/pharmacology.cyr:732–841`); `docs/guides/migration-2.0.md:186` | doc | "Err(MSK_ERR_OUT_OF_MEMORY) with *out untouched": `_msk_dp_preset_end` drops the half-built profile, which zeroes `*out` | reading (the presets are wired to the freelist, so no probe can make them fail) | 2 |
| S6 | the docs of `msk_circuit_clone` and `msk_pharmacology_state_clone` | doc | Both say the deep copy is made "on src's allocator". In fact each population's name and each drug's profile is copied on its own recorded owner, consistently with the drops | reading | 2 |

### The text layer and logging

| ID | Where | Category | Finding | Evidence | Part |
|---|---|---|---|---|---|
| J1 | `_msk_jr_parse` (`src/json.cyr:242`), every `msk_*_from_json_a` | bug (low) | A tree allocation refused on the caller's arena is answered `MSK_ERR_DESERIALIZE`, not `MSK_ERR_OUT_OF_MEMORY`, so a too-small arena reads as a malformed document | probe: a valid TransmitterState on a 64-byte arena gives "Deserialize (bayan: out of memory in object)"; on 64 KiB it reads | 3 |
| J2 | `msk_log_init` → the stdlib's `getenv` (`lib/io.cyr`, `_env_load`); SECURITY.md | doc, hardening | The first read of `MASTISHK_LOG` loads all of `/proc/self/environ` into a heap block kept for the process's life, other variables' secrets included. Each call also leaks a copy of the value. SECURITY.md says the library opens no files | probe: `_env_len` −1 → 3,515; the block holds `AUDIT_SECRET=hunter2`; 1,000 inits grow the heap by 8,008 bytes | 3 |
| J3 | SECURITY.md, its Threads and JSON readers rows | doc | Beyond the two words it lists, every JSON read writes bayan's `_json_err_msg` and `_json_err_pos`, and `msk_log_init` writes log.cyr's level and getenv's lazy cache (a plain check-then-store). Invalid UTF-8 in an unread string value is accepted, as serde_json does, where the row says it is refused | reading; probe: bad UTF-8 in an unknown member reads Ok | 3 |
| J4 | `msk_log_init` and `_msk_log_apply` (`src/logging.cyr:180`), against `logging.rs:17–20` | divergence | Rust's `try_init` leaves the first subscriber in place. The port's later call replaces sakshi's process-wide level, overriding one the host set (to INFO when `MASTISHK_LOG` is unset). Only a source comment records this, not ADR 002 | reading | 3 |
| J5 | every non-`_a` `msk_*_from_json`; `docs/guides/usage.md`, "Serialization" | doc, hardening | The default form builds the tree on the global heap, which never frees: about 39 KB per read of a 6.6 KB brain document, and 20× a 2 MB one. The guide presents it as the restore call with no caveat | probes: 100 read-and-drop cycles grew the heap by 3,941,608 bytes; a 2,000,099-byte document grew it by 40,778,408 | 3 |
| J6 | `msk_log_init_with_level(0)`, `msk_log_level_of(0, n, …)`, `msk_log_parse(0, n > 0)` (`src/logging.cyr:152–196`) | hardening | A null C string faults (`strlen(0)`, `load8(0)`). These are the text API's only inputs without a null guard; Rust's `&str` cannot be null | reading | 3 |
| J7 | `lib/math.cyr` `_f64_parse_n`, reached through `bayan_f64_parse` | divergence (upstream) | The exponent's accumulator keeps six digits, so an exponent of 10⁶ or more is misread. `0.<999,999 zeros>1e1000000`, exactly 1, reads as 0.0, and `1<10⁶ zeros>e-1000000` is refused; serde_json reads both as 1.0. ADR 004 says bayan's parse is correctly rounded | probes: the 10⁵-scale cases read 1.0; the 10⁶ cases read 0.0 and are refused | 3 (draft, ADR 004 row) |
| J8 | ADR 004's mapped table; `docs/guides/migration-2.0.md:274` | doc | An integer below −2⁶³ in an f64 field is refused (bayan's i64 range), which "integers at or past 2⁶³" does not describe | probe: −2⁶³ − 1 refused, −2⁶³ read | 3 |
| L1 | `msk_circuit_add_population` (`src/circuit.cyr:271`), `msk_pharmacology_state_administer` (`src/pharmacology.cyr:1619`) | divergence (low) | The DEBUG event ("population added", "drug administered") is emitted before the push, so a refused push is logged as done. Rust's push aborts instead, so it never logs one that didn't happen | probe: "population added name=kept idx=0", then code 8 with 0 populations | 3 |
| L2 | `msk_circuit_add_synapse` (`src/circuit.cyr:298`), `msk_spiking_network_add_synapse` (`src/spiking.cyr:604`), `_msk_spiking_network_input_fail` (`:662`), `msk_spiking_network_set_inputs` (`:710`) | rule (low) | A refusal's reason text is formatted before the level test, and `_msk_fail_text` gates only the emission | reading | 3 |
| T8 | `msk_active_drug_from_json`, `msk_region_coupling_params_from_json`, `msk_transmitter_state_from_json` | test | No suite enters these three readers (coverage 630 of 633) | `cyrius coverage --exec --verbose` | 3 |

### The behaviour modules

The four reads found no wrong value on any path the corpus covers. These are edges, docs and rules.

| ID | Where | Category | Finding | Evidence | Part |
|---|---|---|---|---|---|
| M1 | `_msk_melatonin_light_factor` (`src/chronobiology.cyr:105`), `msk_circadian_state_set_light` | hardening (Rust the same) | 0.9·l²/(l² + 100²) overflows to inf/inf = NaN for lux ≥ ~1.34·10¹⁵⁴ or +inf. Melatonin and alertness then stay NaN until the light changes. The limit is 0.9, and the Hill equation guards its own inf/inf case | probes: `set_light(+inf)` and `set_light(1e160)` give melatonin NaN; the golden row `melatonin_light_factor(inf)` is NaN | D2 |
| M2 | `_msk_drug_effects_remove` / `_apply` (`src/pharmacology.cyr:1403, 1434`) | hardening (Rust the same) | A document whose ledger is inactive but carries offsets is accepted. `remove` skips it and `apply` keeps it, so the stale offset is later subtracted from a baseline nothing added to. Rust can never write such a ledger | probe: a glutamate baseline of 0.5 is 0 after three ticks of fluoxetine | D2 |
| M3 | `msk_active_drug_is_negligible`, `msk_transmitter_state_stimulate`, `msk_neurotransmitter_profile_fire_dopamine_burst` | hardening (Rust the same) | A NaN or +inf `onset_delay` is never eliminated: the drug stays in the tick and withdrawal never starts. `stimulate(NaN)` leaves the level NaN for good | probes: a NaN onset is still active after 365 daily ticks; the level is NaN 1,000 min after `stimulate(NaN)` | D2 |
| M4 | `_msk_ph_binding` (`src/pharmacology.cyr:1722`); ADR 002 row 9 | doc, test | The tick skips a binding whose receptor, mechanism or transporter is outside its enum. That is safe, but row 9 does not record it and no test ticks one | probe: 1,200 ticks with receptors 19 and −1, mechanism 6 and transporter 3: none refused, the baseline unchanged, the JSON writes "Unknown" | 4 |
| M5 | `#pure` | rule (low) | `#pure` is missing on `msk_hpa_kinetics_eq`, the two allostatic rates, `_msk_absorption_relative_concentration`, `_msk_solve_rate_ratio`, `_msk_ph_deviation`, `_msk_ph_seen_before` and the four `msk_*_name` functions | reading | 4 |
| M6 | comments and docs | doc | Eight statements the code contradicts; see the list below | probes and reading | 4 |
| M7 | `_msk_brain_state_step` and the couplings | perf | A 16 ms step makes 79 `exp` calls with 31 distinct arguments; `1 − exp(−0.1·dt)` alone appears in four couplings and several region ticks. A per-step memo would save about 48 × 45 ns ≈ 2.2 µs of the 6.4 µs step | the benchmark record's figures | D5 |

M6's eight statements:
- `src/hpa.cyr:5–7`: "a non-positive or non-finite `*_days` value disables that process" holds for the two allostatic
  rates, not for `sensitization_tau_days`. A τ of 0, a negative τ or NaN makes sensitization jump to load/3; only
  +inf disables it (probe).
- `src/pharmacology.cyr:98–100`: Coincident is used "at or beyond 1/ke". The switch is at ke·Tmax ≥ 0.98, so a Tmax of
  985 with 1/ke = 1000 peaks at 1000 (probe).
- `src/coupling.cyr:479`: "NREM3 highest". REM is highest, at 1.0 against NREM3's 0.7.
- `src/brain.cyr:215`: "peaks around 25". The logistic rises until 60: 0.891 at 25, 0.99999 at 60.
- `src/regions.cyr:1350`: "an infinite one, ±inf". +inf gives a = 1 (probe).
- `src/mathx.cyr:51`: `_msk_clamp`'s "every call site has literal or constant bounds". `src/receptor.cyr:209` clamps to
  `dt`; that is safe, because every caller has already refused a bad dt.
- `src/pharmacology.cyr:2051`: says `gaba_pam_cache` is not read. It is read.
- `docs/architecture/overview.md:96`: "keep the source's own step numbers". Its list renumbers them (testosterone is
  "8" there, 7.5 in the source).

### Tooling

| ID | Where | Category | Finding | Evidence | Part |
|---|---|---|---|---|---|
| T1 | `scripts/gates.sh:176`, the lint loop | tooling | `cyrius lint` refuses to parse `src/brain.cyr` and `src/pharmacology.cyr` alone ("lint checks were NOT run", exit 1). The gate greps the output, which matches neither of its patterns, so both pass unlinted. Linting the bundle works: `dist/mastishk.cyr`, 0 warnings | run | 5 |
| T2 | `src/main.cyr`; `[build] entry`; CI's Build step; the gates' build and vet; `release.yml` | tooling | The entry point includes no module. `build/mastishk` is 1,137,536 bytes, 16 more than a program that prints "x", and `cyrius vet src/main.cyr` reports "no dependencies". So the build and vet gates check none of the library, and the 2.0.0 release attached this scaffold binary. `cyrius vet dist/mastishk.cyr` vets all 8 dependencies. The comment still says the modules "join as they land" | run | 5, D4 |
| T3 | `.github/workflows/ci.yml` | tooling | CI doesn't count warnings (the gates fail on one, and `cyrius test` must be warning-free). It also runs neither the per-file fmt/lint/doc loop nor the bundles' lint and vet | reading | 5 |
| T4 | `scripts/gates.sh`, CLAUDE.md, ADR 004 | tooling, doc | `scripts/vendor_fmtf.py --check` passes (impetus `809ea0f`), but no gate runs it. CLAUDE.md's list of generated and vendored files leaves out `src/fmtf.cyr`, and ADR 004 says fmtf comes from rasayan 2.0.1 | run | 5 |
| T5 | `scripts/gates.sh` | tooling | The milestone skips (coverage "until M1", the probes "M0 part 3a", surface parity and the ledger "M1") would now pass a deleted tool as SKIP. The fuzz step uses `--poison`; `--poison=ab` also catches overreads, and passes (1,000,000 inputs above) | reading | 5 |
| T6 | port plan §10 | tooling | `scripts/upstream_ledger.py --check` is named, but was never written. Nothing fails when an `UPSTREAM(Ln)` marker and its ledger row disagree; there are six markers in `src/` (L1 ×2, L2 ×2, L4, L5) | grep | 5 |
| T7 | the tooling's reads of `rust-old/` | tooling | `gen.py` (through `rustsrc.py`), `p2_layout.py`, `p6_f32_stall.py`, `surface_parity.py` and `rust_test_ledger.py` read it, and CI regenerates the corpus with gen.py. Deleting the directory first fails CI. The tag `1.3.0` holds the same `src/` and `examples/`, byte for byte | grep; every file compared with `git show` | 6, D3 |
| T9 | `scripts/gates.sh:190` (`cyrius audit`) and the per-file doc loop | tooling | Found in part 2. The audit step prints the last 8 lines that match `ok:\|FAIL\|error\|passed\|failed\|undocumented`, and the benchmarks named `error: …` fill them. The step failed with no cause shown; the cause, "4 undocumented public fns", came 1,200 lines earlier. The doc loop checks `src/` and `docs/examples/` only, so an undocumented test function shows only through the audit | part 2's first gates: `cyrius audit (exit 1)` with four bench lines; run alone, it names four suites' `main` | 5 |
| T10 | `scripts/probes/p2_layout.cyr`; the gates' lint loop | tooling | Found in part 5. The probe includes `build/probes/p2_layout.cyr`, which its generator writes when the probes run. On a fresh checkout, as on CI, lint cannot parse the probe, and 2.0.0's loop passed the refusal silently (T1's class). The working tree hid it: earlier gate runs had left the file | part 5's negative-control copy, built without `build/` | 5 |

### Checked, no finding

- **Transcription:** every tick and method of the 17 behaviour modules and spiking matches `rust-old`, statement by
  statement: operation order, guards, clamps, NaN and ±0, unary minus, the sums' order and `powi(2)` as `x * x`. This
  covers the sleep transition loop, the absorption Newton solve (at most 9 iterations below 0.98), BrainState's
  sub-stepping and its 24 stages, the spiking steps, the refractory split, STDP and its shortcut, and std's BinaryHeap
  (`sift_up`, `sift_down_to_bottom`, the tie direction).
- **The generated data** matches Rust: the transmitter and receptor tables, the Defaults, the six presets and the sleep
  arms.
- **`validate_dt`:** NaN and ±inf are refused first, then a negative dt, before any mutation, and −0 passes.
- **Logging:** all 64 events have Rust's target, message, fields and level, and each is gated before any field is
  formatted (L2's refusal texts aside). No raw span is used.
- **Hostile documents:** these are all handled as serde_json does or ADR 004 records:
  - numbers past range;
  - duplicate keys;
  - sequence forms of the wrong length;
  - trailing content, a BOM, `NaN`, leading zeros and raw control bytes;
  - truncation, and keys with escapes.

  `*out` is untouched on every refusal, and every partial buffer is dropped. Time is linear: a 21 MB object of 10⁶ keys
  reads in 3.5 s, and a 1 MB mantissa in 54 ms.
- **Writers:** every reserve bound holds against the worst case. The refusal texts fit their 160-byte stack builders
  (at most 109 bytes).
- **Memory:**
  - Size arithmetic cannot wrap: counts are capped at 2³⁰.
  - Every `_drop` can run twice.
  - A clone refused at each allocation in turn leaks nothing and leaves `*dst` untouched, in plain and poisoned builds.
  - Every Rust type that derives Clone and owns a buffer has a `_clone` (all seven).
  - No tick allocates in steady state; S4's scratch grows only on the first tick after a circuit grows.
- **Math:** `crmath` handles all 31 of C99 Annex F's `pow` special cases, and `exp`, `ln` and `cos` at their edges.
  `_msk_fmod` and `_msk_f64_to_u64` give 0 mismatches against Python over 200,000 patterns.
- **Rules:** none of these appears in `src/`:
  - `+?`, `-?`, `*?`, `unwrap`, `panic`, `vec_push`, `alloc_reset`, `f64_min`, `f64_max`;
  - `%` on an f64, `0.0 - x` for a negation, or a truth test on an f64.

  `#must_use` is on every pure function and every out-pointer Result. `fmt --check` and `doc --check` are clean on
  every file.

## Decisions

- **D1 (S2): an emptied value is the empty value.**
  - A clone of an emptied value is an emptied value, as Circuit, NeuralPopulation and SpikingNetwork already behave.
  - Growing one takes the freelist, in every owned type. Today even those three fault on growth.
  - Administering an emptied profile, or wrapping one in an ActiveDrug, is refused with
    `MSK_ERR_INVALID_DRUG_PARAMETER` and changes nothing.

  This is the recommendation: no code that works today changes its answer. Part 2 needs it.

  **As built (part 2):** taken, with two details settled in the code.
  - A clone of an emptied value is an empty value whose owner is the freelist, which is what the three types above
    already gave. It is not an emptied value, so its drop and growth need no special case.
  - `msk_active_drug_new` does not refuse. It returns no Result, as Rust's `ActiveDrug::new` returns `Self`, and
    refusing would change its signature. An ActiveDrug built from an emptied profile holds the empty profile; it is
    safe to clone, tick and drop. `administer`, the only path into a PharmacologyState, refuses.
- **D2 (M1–M3): the Rust-same hardening.** The recommendation:
  - **M1:** guard the light factor's overflow with its limit, 0.9, as the Hill equation guards its own. One golden row
    changes (`melatonin_light_factor(inf)`), and an ADR 002 row records it.
  - **M2:** refuse a document whose inactive ledger carries any offset. Rust cannot write one, so no valid document
    changes.
  - **M3:** keep Rust's behaviour, and document it. NaN in, NaN out is consistent across the API; a NaN guard on every
    stimulus is a 2.1 API question.
- **D3 (T7): the spec's text after `rust-old/` is gone.**
  - The recommendation: read it from the tag `1.3.0` (`git show 1.3.0:<path>`). The text stays exact and no new
    artifact is added. CI's checkout then fetches the tag.
  - The alternative is a committed extract of what the tooling reads, which is jantu's choice. Here gen.py reads whole
    function bodies, so the extract would be most of the text.

  **Revised by the maintainer (part 6):** neither. Both keep Rust text as an input to the build, which the
  maintainer had asked never to happen: the port brought over functionality, and the oracle's reference was always
  accuracy, not the language. The tooling stops reading Rust instead. The *values* the generators took from the text
  are frozen into `scripts/oracle/spec_values.py`; the bookkeeping scripts and the probes that parsed the text
  retire.
- **D4 (T2): the entry point and the release binary.**
  - The recommendation: the gates and CI lint and vet both bundles.
  - `src/main.cyr` stays a scaffold, and its comment says so.
  - `release.yml` attaches the two bundles in place of the scaffold binary, which links none of the library. Every
    sibling ships the same scaffold, so this is the maintainer's call.
- **D5 (M7): the `exp` cache.** The open decision in `state.md`; the audit adds the brain step's repeats. It stays on
  the roadmap's 2.0.x performance line, and is not a 2.0.1 repair.
  - A constraint added at 2.0.2: not as a static global table. cycc counts every global toward its `large static data`
    advisory (131,072 B), and dead-code elimination keeps them all, so a memo table reaches every consumer's build (a
    64 KB memo would put bhava's core plus `neuroscience` back over the line). A process-wide mutable cache would also
    be state shared across callers. The memo lives per step, on the stack or in caller-owned scratch, or in
    MskBrainState's owned memory; `scripts/static_data.sh` gates mastishk's static data against its budget.
- **D6 (J2): the environment read.** The recommendation: read `MASTISHK_LOG` from the process's initial environment
  block, if the stdlib exposes it, with no heap copy and no `/proc` read. Otherwise document the cache in SECURITY.md.
  Part 3 finds out which.

## Repair plan

| Part | Scope | Proof |
|---|---|---|
| 1 | this audit; the roadmap by release line | — |
| 2 | memory and contracts: S1 (a push copies its argument before it reserves), S2 (D1), S3, S4 (the circuit's scratch reserved before step 0), S5, S6 | the probes as suite tests; poisoned runs; the corpus unchanged |
| 3 | the text layer and logging: J1–J8 (J7 as an upstream draft and an ADR 004 row; D6), L1, L2, T8 | tests; the corpus unchanged |
| 4 | the modules: M1–M3 (D2), M4–M6 | tests; the corpus unchanged except D2's row |
| 5 | tooling: T1–T6, T9, T10 (D4) | the gates, including a negative control for each new check |
| 6 | the spec's text onto the tag (T7, D3); the post-review benchmarks; the CHANGELOG, `VERSION` 2.0.1 and the final gates | gates; CI |

## Outcomes

Part 1 is the audit itself.

### Part 2 (2026-12-05): memory and contracts

S1–S6 are repaired. No golden row changed.

- **S1.** `_msk_buf_push` and `msk_spiking_network_add_neuron` follow an argument that lies in their own buffer to
  its address after the reserve (`_msk_buf_follow`).
  - The plan said "copies its argument before it reserves". That would need a stack temporary as large as the
    largest element on every push. Following the address costs one comparison, and copies the same bytes.
  - The circuit's `add_population` and the pharmacology's `administer` move their argument. They empty a same-buffer
    source at its new address, so moving an own element in stays memory-safe and empties its old slot.
- **S2 (D1).** Every owned type's clone takes the freelist when its source's owner is 0. Every growth path records
  the freelist as the owner first: `add_binding`, `add_transporter_binding`, `add_population`, `add_neuron`,
  `push_neuron`, `push_synapse`, `set_input`, `set_inputs` and `administer`. `administer` refuses an emptied profile
  before its DEBUG event, so a refusal emits nothing.
- **S3.** The two tagged neuron constructors and `msk_active_drug_new` copy their argument to a stack temporary
  before they clear `*out`.
- **S4.** The tick reserves the circuit's scratch (`_msk_circuit_reserve_scratch`) after the dt checks and before
  step 0. `_msk_circuit_propagate` still calls it, so a bare circuit tick is unchanged.
- **S5.** The six presets build into a local `MskDrugProfile`. `_msk_dp_preset_end` copies it to `*out` on success,
  and drops it on a refusal.
- **S6.** The circuit's and the pharmacology state's clone docs; ADR 002 row 4; the migration guide's memory section.

Proof:
- **Tests.** 40 assertions from the probes, in four suites: pharmacology +19, spiking +8, circuit +7, brain +6.
  - Each same-buffer push and move runs while its buffer moves past 4 KiB.
  - Each emptied type is cloned and grown.
  - The refused tick is compared with the brain before it, byte for byte, plain and sub-stepped.
- **Negative control.** The new tests against 2.0.0's `src/` (a copy of the tree in `build/audit/neg`): all four
  suites die with SIGSEGV, and brain's also fails its sub-stepped comparison.
- **Poison mode.** `cyrius test -D CYRIUS_POISON` passes all 25 files. The corpus passes poisoned too: 111,512 rows
  ok and 16 accepted, and biochemistry's 1,258 ok.
- **The probes.** The 64-neuron alias probe exits 0, and its poisoned reads are the right values. All five
  emptied-clone probes return Ok. A second `administer` of a moved profile is refused, with 1 drug kept. The S3
  probe keeps its payload. The S4 probe gets code 8 with every field unchanged.
- **The gates** pass (1,098 s), warning-free, with no golden row changed. The corpus passes on x86_64 ELF (plain and
  `--bounds`), PE and aarch64: 111,512 rows ok and 16 accepted, plus biochemistry's 1,258 ok. Coverage is 630 of 633
  functions, as before (T8). The first run failed only in `cyrius audit`: inserting each new group above `fn main()`
  had left `main`'s doc comment on the new function, in four suites. Finding the cause took a rerun (T9).
- **Benchmarks.** Three `cyrius bench` runs at a load of 2.2–2.4, against the release record's five runs at
  2.25–2.91. Every twin's median is within −5.9% to +0.5% of its 2.0.0 figure; the two composites, at 44 and 16 ns,
  are at the bench's 1 ns resolution. The brain tick's extra reserve call does not show. No speed claim is made: the
  window is not the release's.

### Part 3 (2026-12-05): the text layer and logging

J1–J8, L1, L2 and T8 are repaired or recorded. No golden row changed.

- **J1.** The readers' parse is `_msk_jr_doc(a, buf, n): Result`. It returns `Err(MSK_ERR_OUT_OF_MEMORY)` when bayan's
  error is one of its "out of memory …" texts, and `Err(MSK_ERR_DESERIALIZE)` otherwise. A script rewrote the 53
  readers alike: each binds the parse, and refuses with its code before it reads a field. `_msk_jr_parse` stays, as a
  wrapper the tests, the fuzz harness and the bench use to build trees.
- **J2 (D6).** The stdlib exposes no Linux initial-stack `envp`: only its macOS and agnos entry code keeps the init
  stack pointer. `env_block()` reads the same cached `/proc/self/environ` copy. So D6 takes its fallback, and
  SECURITY.md documents the cache. The cache holds the bytes the kernel put on the process's initial stack, which stay
  there for the process's life, so it exposes nothing new to the process's own memory. The per-call leak is repaired:
  `MASTISHK_LOG` is read once per process (`_msk_log_env_value`).
- **J3.** The parse runs bayan's reentrant form, its state on the stack, so a read writes none of bayan's globals.
  This made the parity harness's gap test wrong: it read `bayan_json_last_error()` after the reader. It now parses the
  row's document again by bayan's recording form. Its old reading was stale for a document the pre-pass refused (a raw
  control byte never reached bayan); the 16 accepted rows are the same either way. SECURITY.md's threads row lists the
  process-wide values, and its JSON row the UTF-8 rule as built.
- **J4.** ADR 002 row 8 records it. The behaviour stays: the suites call init repeatedly, and a host that sets its
  own level calls init first or not at all.
- **J5.** The usage guide documents the default form's heap growth and shows the `_a` form on an arena reset per read
  (a doc-checked example). Measured on the 6,652-byte brain document: 100 default restores grow the global heap by
  3,941,600 bytes, and 100 arena restores by 0. SECURITY.md's JSON row says so.
- **J6.** `_msk_log_list` refuses a negative length and a null `p` with a positive one, and `_msk_log_default`
  refuses a null default.
- **J7.** cyrius already has the issue open (`2026-11-17-f64-parse-drops-exponent-digits-past-six.md`, from pramana's
  audit). pramana and bodh carry a pre-pass stand-in. The draft is an addendum, with mastishk's measurements through
  `msk_transmitter_state_from_json`. ADR 004 gains a seventh mapped row; it is the only one that reads a wrong value
  instead of refusing. mastishk carries no stand-in: the maintainer chose to keep it documented (2026-12-05), and the
  upstream fix will repair it with no change here.
- **J8.** ADR 004's mapped row and the migration guide name integers below −2⁶³.
- **L1.** The events follow the push and read the moved value. The fix found a third site of the same shape,
  `msk_circuit_add_synapse`.
- **L2.** Each of the four refusals builds its reason in a helper's frame, only when DEBUG passes.
- **T8.** Suite tests enter the three readers' default forms.

Proof:
- **Tests.** 45 assertions in seven suites: json +12, logging +9, neurotransmitter +6, pharmacology +7, circuit +7,
  coupling +3, spiking +1. The logging suite also passes with `MASTISHK_LOG` set to `info`, `mastishk=debug` and
  `bogus`.
- **Negative control.** The public-API groups against part 2's `src/` (`build/audit/neg3`): J1 fails in the
  neurotransmitter, pharmacology and coupling suites, and L1 in pharmacology and circuit. L2 changes the cost, not the
  output, so spiking passes there. The json and logging groups call new private helpers. Instead, a probe of the null
  texts on part 2's bundle exits 139, and 0 now.
- **The probes.** J2's: 1,000 inits with `MASTISHK_LOG=info` grow the heap by 8,008 bytes on 2.0.0, by 0 now. J7's
  confirms the two shapes on the current bundle.
- **Poison mode.** `cyrius test -D CYRIUS_POISON` passes all 25 files, warning-free; the corpus is unchanged.
- **The gates** pass (569 s), warning-free, the corpus unchanged on all four runs. Coverage is 633 of 633 functions,
  from 630: T8's three readers are entered. The doc examples are 23 of 23, the usage guide's arena example among them.
- **Benchmarks.** Three `cyrius bench` runs at a load of 2.25–2.67. Every twin's median is within −2.2% to +1.8% of
  its 2.0.0 figure. The one changed hot path, the JSON read, is +0.2% for a TransmitterState (3,098 ns) and +1.6% for
  the brain document. The ticks, which part 3 did not touch, moved +2–4% against part 2's runs, so that spread is the
  window's. No speed claim is made.

### Part 4 (2026-12-05): the behaviour modules

M1–M6 are repaired or recorded, on D2 as recommended. Five golden rows change on purpose, each reviewed in a diff of
the whole corpus before the digests were rewritten.

- **M1.** `_msk_melatonin_light_factor` returns 1 − 0.9 where l² is not finite, and gen.py's `cs_light_factor` does
  the same. The ledger expected one changed row; four change (1e155, 1e300, f64::MAX and +inf, NaN →
  0.09999999999999998). 1e154 already gave that value, so the guard continues the curve exactly. No tick or trajectory
  row moved. ADR 002 row 26.
- **M2.** `_msk_applied_from_node` refuses an inactive ledger that is not the identity (`_msk_drug_effects_is_identity`:
  every offset ±0, every multiplier 1), and gen.py's `serde_applied` refuses the same. One row changes: the reader row
  that drops `active` from an active ledger, which 2.0.0 read, is now `E:Deserialize`. ADR 002 row 27.
- **M3.** Documented in the three functions, with a 2.1.x roadmap item for a guard on non-finite inputs.
- **M4.** ADR 002 row 9 records the skip; a suite test ticks five such bindings.
- **M5.** `#pure` on thirteen functions: the eleven listed, with all six enum-name functions where the audit counted
  four (`msk_eeg_band_name` and `msk_spiking_neuron_name` too). `#pure` checks only calls to `#io` / `#alloc`
  functions, and the warning-free build confirms none.
- **M6.** All eight corrected, each checked against the code first. Two wordings needed a second look:
  - the Coincident absorption's 1/ke is the latest peak on the solve's branch (ka ≥ ke), not of first-order kinetics
    in general;
  - `_msk_clamp` has one non-constant bound (`dt`), whose two callers refuse a bad dt first.

  The overview's step list now carries the source's numbers, 0–24 with 7.5 and 12.5.

Proof:
- **Tests.** 16 assertions: pharmacology +11, chronobiology +5.
- **Negative control.** On part 3's source (`build/audit/neg4`) the light group fails 4 of its 5 checks. A probe that
  writes a 9.0 offset into an inactive ledger reads on part 3's bundle and is refused now (`build/audit/text/p14`). The
  pharmacology group uses the new identity helper, so it does not build there.
- **Poison mode** passes all 25 files, warning-free. `gen --check`: 112,786 rows, 0 differences.
- **The gates** pass (597 s), warning-free, with the same corpus on all four runs: 111,512 rows ok and 16 accepted,
  and biochemistry's 1,258. Coverage is 633 of 633 functions; the doc examples are 23 of 23.
- **Benchmarks.** Three `cyrius bench` runs at a load of 2.42–2.85. Every twin's median is within −1.0% to +1.4% of
  its 2.0.0 figure. The one changed hot path, the circadian tick with M1's guard, is 359 and 312 ns against part 3's
  356 and 310 (+0.8%, +0.6%), within the window's spread. No speed claim is made.

### Part 5 (2026-12-05): tooling

T1–T6, T9 and T10 are repaired, on D4 as recommended. No library code changed: `src/main.cyr`'s comment only.

- **T1, T2, T3, T9: `scripts/hygiene.sh`**, run by the gates and by CI.
  - It checks fmt, lint and doc on 95 files: `src/`, the tests, benches and fuzz harnesses, the probes and the
    examples. The doc check covers the tests too (T9).
  - A file that lint refuses fails, unless it is a `src/` module that a `cyrius.cyml` bundle lists. Today that is
    `src/brain.cyr` and `src/pharmacology.cyr`, which need other modules' types and constants.
  - Then it lints and vets both bundles: lint must print `0 warnings`, and vet `0 untrusted, 0 missing`. This
    replaces the gates' inline loop and the vet of `src/main.cyr` (T2).
- **T2, D4.** `src/main.cyr` stays the `[build]` entry, with a comment saying it links no module. `release.yml`
  checks the bundles current and attaches `mastishk-<tag>.cyr` and `mastishk-biochemistry-<tag>.cyr`, in
  `SHA256SUMS`, in place of the scaffold binary (akshara's form).
- **T3.** CI's test step counts warning lines outside `lib/` and fails on one, under `set -o pipefail`. It runs the
  hygiene script, the ledger check and `--poison=ab`.
- **T4.** The gates run `vendor_fmtf.py --check` where `../impetus` exists; CI has no sibling checkouts. CLAUDE.md
  lists `src/fmtf.cyr` and the new checks, and vets the bundles. ADR 004 names impetus.
- **T5.** The coverage, probe, surface-parity and test-ledger steps run unconditionally, so a missing tool fails
  instead of passing as a SKIP. The SKIPs left are the three that need a sibling checkout (rasayan's two
  cross-checks, pravash's, impetus's). Both fuzz runs use `--poison=ab`.
- **T6.** `scripts/upstream_ledger.py` is pramana's, unchanged but for its paths. The port plan's §10 ledger takes
  its form: a status column, each request as a backticked `<repo>:<path>`, the L2 stand-in as its two files, and
  the retired L3 as a closed row. It passes: 5 rows and 6 notes, every request present upstream.
- **T9.** The audit step shows its test and bench summaries, and then its own fmt, lint and docs lines.
- **T10.** Found by the negative-control copy, which had no `build/`. `p2_layout.cyr` includes the structs its
  generator writes there, so on a fresh checkout lint could not parse it; 2.0.0's loop passed the refusal, and the
  working tree hid it. `hygiene.sh` runs the generator first, as `run.sh` does.

Negative controls, each in a copy of the tree (`build/audit/neg5`) and each restored before the next:
- **T1:** a 130-character line in `src/brain.cyr`. 2.0.0's loop passes it. Hygiene fails both bundles' lint, naming
  the line.
- **T1:** an unparseable `src/` module that no bundle lists fails as refused.
- **T9:** an undocumented function in `tests/eeg.tcyr` fails hygiene's doc check. The gates' new audit lines show
  "1 undocumented public fns".
- **T6:** a removed `UPSTREAM(L5)` note, an unknown `UPSTREAM(L9)`, and L2 marked closed each fail with the cause.
- **T4:** a planted function in `src/fmtf.cyr` makes `vendor_fmtf.py --check` exit 1 as stale.
- **T3:** a test that stores an integer into an f64 slot passes `cyrius test` (exit 0). CI's count finds the
  warning, and the step exits 1.
- **T5:** a missing `surface_parity.py` exits 2, which the gates' `run` records as a failure.

Not controlled: vet's refusal, which needs an untrusted or missing dependency, and `--poison=ab` catching an
overread, which needs a planted overread.
- **The gates** pass (602 s) with the new steps: `vendor_fmtf` current; hygiene on 95 files and both bundles, 0
  failures; `--poison=ab` (7.9 s, against 4.0 s for one pattern); the audit's own lines (format, lint, docs all ok);
  the ledger, 0 failures. The corpus is the same on all four runs, and coverage is 633 of 633.
- **Benchmarks.** No library code changed, so the gates' own bench run stands in for the three quiet runs. Its
  printed lines are at the release figures within the load (3.8): `composite_arousal` 46 ns, `composite_stress`
  17 ns, `brain_mood_modifiers` 222 ns against 217.

### Part 6 (2026-12-05): the tooling stops reading Rust

T7 is repaired, on D3 as the maintainer revised it: nothing in the repository reads, compiles or runs Rust. The
plan's tag-based reading would have kept the Rust text as a permanent input to the build, which the maintainer had
asked never to happen, and was dropped before any change was made.

- **The freeze.** A one-off script, kept out of the repository, found `gen.py`'s boundary with the text: 43 functions
  whose values the models and writers use. It recorded their 117 values during a full generation and wrote them to
  `scripts/oracle/spec_values.py`, a Python literal with exact floats, in insertion order.
  - The values are names, field lists, literals, presets, targets, Display formats and doc comments. None is Rust
    code: the constants' Rust expression text and source lines were dropped.
  - `spk_literal` took a Rust pattern, so its four callers were frozen instead.
  - Each boundary function is now a lookup that returns a copy, keeping its docstring and its cache. The 13 internal
    extractors, the `*_src()` functions and the ten transcription checks, with their call sites, are gone.
  - Two refactors came first, each verified byte for byte: `display_variant` split into its format data
    (`error_format`) and its renderer, and `receptor_data`'s two field lists moved behind `rc_struct_names`.
- **The proof.** `gen --check` gives 0 differences from the frozen values. Every output was then compared with the
  original run line by line: 43 of 46 files change, each in the one line naming its source and nowhere else. The
  golden digests were rewritten for that line, and the bundles carry the same header change.
- **`rustsrc.py` → `textform.py`.** Its readers of the Rust text are deleted. What stays models Rust's text forms of a
  value (serde_json's and Display's f64 text, Debug's rendering): the JSON and Debug rows need it, and json_xcheck and
  debug_xcheck compare it with rustc's and serde_json's recordings, 0 differences.
- **Retired:** `surface_parity.py` and `rust_test_ledger.py` (their records stay: 593 of 593, 325 of 325, the ledger
  now a frozen document); probes p2 and p6, which parsed the text (their results stay in port-parity §3 and ADR 005),
  and with p2, part 5's T10 step. The remaining probes cite `1.3.0's <file>.rs` where they cited `rust-old/src/`.
- **Docs.** CLAUDE.md's rules say nothing may read Rust, and the constants come from `spec_values.py`. ADR 001 has a
  2.0.1 note. The port plan, the README, CONTRIBUTING, SECURITY.md, the guides, the overview, the oracle's README and
  the roadmap describe the state as it is.
- **The gates without Rust.** In a copy of the tree with no `rust-old/` and no `.git` (`build/audit/norust`), the
  full gates pass (569 s): `gen --check` 0 differences, the corpus the same on all four runs (111,512 ok, 16
  accepted), hygiene on 94 files and both bundles, the probes, coverage 633 of 633, the ledger, the doc examples. The
  first such run failed `distlib --check`: the bundles carry the data files' header line, and were regenerated. The
  sibling cross-checks, which that copy cannot reach, pass in the working tree: json_xcheck, debug_xcheck and
  logging_xcheck, 0 differences.

### Part 7 (2026-12-05): the release

- **The post-review benchmarks**: five `cyrius bench` runs on the final code, at a load of 1.27–2.11, as the 2.0.0
  release took five. Every twin's median is 0.9–5.9% under its 2.0.0 figure: 9.8× (`pharmacology_tick_idle`) to
  18.1× (`brain_state_tick`) Rust's. 2.0.1 touched no hot path beyond three guards, and each part's three-run check
  found no change past its window's spread. So the uniform shift is this quieter window's, and no speed claim is
  made. Recorded in `docs/benchmarks-rust-v-cyrius.md`, "At 2.0.1".
- **The release:** `VERSION` 2.0.1, the CHANGELOG's `[2.0.1]` section, `tag = "2.0.1"` in the consumers' snippets, and
  the bundles restamped. The final gates follow.

The audit's 33 findings are all repaired or recorded: S1–S6, J1–J8, L1, L2, M1–M7 (M7 as D5, on the roadmap) and
T1–T10.
- **The final gates** pass on the release tree: `gen --check` 0 differences, the corpus the same on all four runs
  (111,512 ok, 16 accepted; biochemistry 1,258), the three cross-checks 0 differences, both bundles current at 2.0.1,
  hygiene and the ledger 0 failures, coverage 633 of 633, the doc examples 23 of 23. The release workflow's version
  check and changelog extraction pass when run locally against the tag name 2.0.1.
- **CI's first run on GitHub** failed in the Test step after both test runs had passed (25 of 25 files, the corpus
  0 failing). The step's new warning count was a `grep` pipeline, which exits 1 when nothing matches. GitHub runs a
  step under `bash -e -o pipefail`, so a clean run ended the step before it printed the count. Part 5's negative
  control had planted a warning, so it never ran the clean case under `-e`. The count is now one `awk`, which exits 0
  either way. Under that shell, locally: the old count exits 1 on a clean log; the new one passes a clean log, fails
  on a mastishk warning, and passes a `lib/` one. Every CI step's script then ran under that shell in a copy of the
  tree with no `rust-old/`, `.git` or sibling checkouts.
