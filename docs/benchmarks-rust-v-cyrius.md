# Benchmarks: Rust 1.3.0 against the Cyrius port

The record of every Rust criterion benchmark's Cyrius twin (port plan §9; CLAUDE.md: "never skip benchmarks"). Speed
is measured, not gated: the port computes f64 with correctly rounded `exp` (D1, ADR 003) where Rust computes f32
with its libm, so a ratio says what accuracy costs, not that one side is wrong.

- **Rust:** 1.3.0's own record (its `benchmarks.md` at commit `01d7a03`, 2026-12-01T19:53:58Z, from its
  `bench-history.csv`), copied into this table. It is frozen: no Rust is run or read (ADR 001).
- **Cyrius:** `cyrius bench` (`tests/mastishk.bcyr`), x86_64, 6.7.18 (the 2.1.0 section: 6.7.24), one batch of 10⁶ iterations (10⁵ for slow
  ones), the clock read subtracted. The bench file names each twin with its Rust number.

| Benchmark | Rust 1.3.0 | Cyrius | Ratio | Twin since | Notes |
|---|---:|---:|---:|---|---|
| `neurotransmitter_tick_all` | 67.07 ns | 774 ns | 11.5× | M2a part 1 | Median of three quiet runs at M5a (771–774 ns; the `hpa_tick` control at 330–331 ns). M2a part 1's 938 ns was taken under load (M3 part 2's quiet runs had 775–828 ns). 13 correctly rounded `exp` calls per tick, at ~51 ns each (probe P11), are about 660 ns of it; the clone is a 392-byte struct assignment. Inside the plan's revised 3–12× (§3.4) |
| `receptor_map_tick_occupied` | 64.00 ns | 667 ns | 10.4× | M2a part 3 | Median of three quiet runs at M5a (667–668 ns). 688 ns (682–690) at M2b part 3a, after it hand-inlined the quiescence check; 774 ns (719–786) before. One shared `exp` for the EMA factor and one per occupied receptor (five), about 300 ns at ~51 ns each; the other 14 take the quiescent fast path. One ReceptorState's tick alone: 162–197 ns under agonist (two `exp` calls) |
| `hpa_tick` | 29.17 ns | 329 ns | 11.3× | M3 part 1 | Median of three quiet runs (328–335 ns; load average under 1.3), at the start of M3 part 2. Part 1 had measured 612 ns at a load average of ~18 from another project's runs and recorded it as provisional. In the quiet runs the four twins above ran 3–17% under their recorded figures (`neurotransmitter_tick_all` 775–828 ns), so ratios between twins measured on different days are approximate. Four correctly rounded `exp` calls are most of it: CRH's combined rate, and the ACTH, cortisol and sensitization decays, whose arguments recur at a fixed `dt` (an `exp`-cache candidate). The clone is a 136-byte struct assignment. `#inline` on `per_second`, `rate` and `decay` changed nothing (612 → 612 ns, back to back, under load) and was not kept. Inside the plan's revised 3–12× |
| `circuit_tick_4pop_5syn` | 95.22 ns | 1,158 ns | 12.2× | M4 part 4 | Median of three quiet runs at M5a (1,154–1,159 ns). 1,207 ns (1,205–1,209) at M4 part 4, at a load of ~4.3 with the `hpa_tick` control at 345–348 ns. The circuit (five populations, five synapses) is cloned, ticked at dt 0.016 and dropped per iteration, as Rust's `clone` then `tick`: the deep clone and drop (seven freelist allocations and frees, and the copies) are ~680 ns, the tick ~430 ns (five correctly rounded `exp`). 2,425 ns before the copies went word-at-a-time (ledger L4); the stdlib's byte-loop `memcpy` / `memset` were most of the clone. Just over the plan's revised 3–12× |
| `circuit_tick_32pop_64syn_inplace` | 166.16 ns | 2,983 ns | 18.0× | M4 part 4 | Median of three quiet runs at M5a (2,968–2,986 ns). 3,120 ns (3,109–3,120) at M4 part 4, at a load of ~4.3. Ticked in place: 32 correctly rounded `exp` calls (one per population, ~43 ns each: ~1.4 µs) of which 31 share one argument (every population has τ 0.1), each population's step (~30 ns besides its `exp`), and 64 synapses. An `exp` cache keyed by the argument's bits would remove 31 of the 32 calls (the open decision). Over the plan's revised 3–12× |
| `pharmacology_tick_3drugs` | 271.47 ns | 3,897 ns | 14.4× | M2b part 3a | Median of three quiet runs at M5a (3,875–3,910 ns). 4,067 ns (4,067–4,086) at M4 part 4 at a load of ~4.3, after its `memcpy` / `memset` went word-at-a-time (ledger L4; 4,373–4,412 ns back to back before, at the same load). Earlier: 4,419 ns (4,404–4,517) after M2b part 3a's inlining, 4,911 ns before it. Six correctly rounded `pow` (the Hill curves, ~150 ns each) and about ten `exp` (two per drug's PK step, the EMA factor, each adapting receptor) are most of it. Over the plan's revised 3–12× |
| `pharmacology_tick_idle` | 20.82 ns | 212 ns | 10.2× | M2b part 3a | Median of three quiet runs at M5a (211–212 ns). 219 ns (217–221) at M2b part 3a; 318 ns before the inlining. No transcendental: the ledger reset, the four withdrawal deviations and the 19-receptor quiescence check, all call overhead |
| `spiking_network_100n_300syn_tick_0_5ms` | 350.39 ns | 5,402 ns | 15.4× | M5b part 1 | Median of three (5,387–5,526 ns) at a load of 2.4–3.6, the `hpa_tick` control at 332–342 ns. Ticked in place at 0.5 ms; the ten kicked spikes die out at once, so this is the quiet network: no spike, no delivery, no STDP. Its 100 neuron steps are most of it: 60 Izhikevich at ~37 ns (one Euler step, no transcendental) and 40 LIF at ~61 ns (one correctly rounded `exp`), ~4.7 µs; the rest is the buffers brought into step and the loop. Over the plan's revised 3–12× |
| `spiking_network_100n_active_tick_0_5ms` | 850.04 ns | 8,993 ns | 10.6× | M5b part 1 | Median of three (8,946–9,221 ns), as above; settled for 50,000 ticks first, then ticked in place at ~1.1 spikes a tick: the neuron steps, delivery and queueing through the spike heap, and STDP over 300 synapses on most ticks (2.96 µs a pass, 6.14 µs before its exact shortcut; ADR 002 row 19). The 40 LIF neurons share one `exp` argument a tick, so the open `exp` cache would save ~1.7 µs. Inside the plan's revised 3–12× |
| `brain_state_tick` | 534.23 ns | 9,936 ns | 18.6× | M6 part 3b | Median of three (9,921–10,148) at a load of 2.5–3.3, `hpa_tick` at 335–339 ns: a clone of the test brain (3.27 µs: the 2,760-byte state, the absorption cache and the populations' names copied, their allocations freed by the drop) and one 16 ms tick (6.4 µs) |
| `brain_state_tick_with_drugs` | 785.70 ns | 12,657 ns | 16.1× | M6 part 3b | Median of three (12,633–12,956): the clone with two drugs (3.89 µs) and a tick with both active (8.7 µs) |
| `brain_state_tick_inplace` | 458.33 ns | 6,422 ns | 14.0× | M6 part 3b | Median of three (6,401–6,565). A 16 ms step makes 79 correctly rounded `exp` calls (31 distinct arguments; ~45 ns each, about 3.6 µs) and ~25 nested ticks and couplings, each a call with its dt check, against Rust's inlined f32 |
| `brain_state_tick_with_drugs_inplace` | 651.72 ns | 8,713 ns | 13.4× | M6 part 3b | Median of three (8,701–8,941): the two drugs' PK and the receptor map's tick on top of the step |
| `brain_state_tick_60s_substepped` | 27,045 ns | 390,224 ns | 14.4× | M6 part 3b | Median of three (385,148–391,079), 1,000 iterations: 60 one-second steps of 6.5 µs |
| `brain_mood_modifiers` | 18.13 ns | 221 ns | 12.2× | M7 part 1 | Median of three (217–222) at a load of 2.1–2.9, `hpa_tick` at 335–341 ns, on Rust's brain_with_drugs() state: 28 fields, each a bridge function's call (a region's reading or a clamp under most), about 40 calls in all where Rust inlines every one |
| `composite_arousal` | 2.98 ns | 46 ns | 15.4× | M6 part 1 | Median of three (46 ns each run) at a load of 2.5–3.2, the `hpa_tick` control at 336–340 ns. On BrainState::default()'s states, which are the module Defaults (BrainState derives Default). Awake, so it takes the long branch: `is_asleep`, the profile's arousal, the circadian alertness and the sleep pressure, three of them with a NaN-correct clamp, then its own clamp, eight calls at ~3 ns each (the empty call is 3 ns) and no transcendental. Rust inlines all of it into a few flops. Over the plan's revised 3–12×: call overhead, not arithmetic |
| `composite_stress` | 1.13 ns | 17 ns | 15.0× | M6 part 1 | Median of three (17 ns each run), as above: three loads, five flops, `_msk_min` and `_msk_clamp`. Over the revised 3–12× for the same reason as `composite_arousal` |

## At the release (2.0.0, 2026-12-04)

All 17 twins measured in one build (the one being tagged) and in one window: five `cyrius bench` runs on x86_64
(6.7.18), 11:58 to 12:37, at a load average of 2.25–2.91. Each figure is the median of the five. The table above
holds each twin's history, taken at different milestones on different days, so its ratios compare only roughly (see
`hpa_tick`'s note). These ratios compare with one another.

| Benchmark | Rust 1.3.0 | Cyrius 2.0.0 | Five runs | Ratio | The record above |
|---|---:|---:|---:|---:|---|
| `neurotransmitter_tick_all` | 67.07 ns | 786 ns | 769–833 | 11.7× | 774 ns, +1.6% |
| `receptor_map_tick_occupied` | 64.00 ns | 677 ns | 663–700 | 10.6× | 667 ns, +1.5% |
| `hpa_tick` | 29.17 ns | 334 ns | 331–435 | 11.5× | 329 ns, +1.5% |
| `circuit_tick_4pop_5syn` | 95.22 ns | 1,161 ns | 1,129–1,164 | 12.2× | 1,158 ns, +0.3% |
| `circuit_tick_32pop_64syn_inplace` | 166.16 ns | 3,037 ns | 2,951–3,138 | 18.3× | 2,983 ns, +1.8% |
| `pharmacology_tick_3drugs` | 271.47 ns | 3,987 ns | 3,910–4,107 | 14.7× | 3,897 ns, +2.3% |
| `pharmacology_tick_idle` | 20.82 ns | 209 ns | 206–414 | 10.0× | 212 ns, −1.4% |
| `spiking_network_100n_300syn_tick_0_5ms` | 350.39 ns | 5,406 ns | 5,269–6,188 | 15.4× | 5,402 ns, +0.1% |
| `spiking_network_100n_active_tick_0_5ms` | 850.04 ns | 9,023 ns | 8,819–9,043 | 10.6× | 8,993 ns, +0.3% |
| `brain_state_tick` | 534.23 ns | 9,916 ns | 9,762–9,963 | 18.6× | 9,936 ns, −0.2% |
| `brain_state_tick_with_drugs` | 785.70 ns | 12,655 ns | 12,472–12,744 | 16.1× | 12,657 ns, 0.0% |
| `brain_state_tick_inplace` | 458.33 ns | 6,375 ns | 6,258–6,478 | 13.9× | 6,422 ns, −0.7% |
| `brain_state_tick_with_drugs_inplace` | 651.72 ns | 8,641 ns | 8,461–8,669 | 13.3× | 8,713 ns, −0.8% |
| `brain_state_tick_60s_substepped` | 27,045 ns | 381,671 ns | 372,612–385,287 | 14.1× | 390,224 ns, −2.2% |
| `brain_mood_modifiers` | 18.13 ns | 217 ns | 210–218 | 12.0× | 221 ns, −1.8% |
| `composite_arousal` | 2.98 ns | 46 ns | 45–46 | 15.4× | 46 ns, 0.0% |
| `composite_stress` | 1.13 ns | 17 ns | 16–17 | 15.0× | 17 ns, 0.0% |

- **The range:** 10.0× (`pharmacology_tick_idle`) to 18.6× (`brain_state_tick`). Six twins are inside the plan's
  revised 3–12×, and eleven are over it. The rows above say where each twin's time goes:
  - in the ticks, mostly correctly rounded `exp`, whose arguments repeat at a fixed `dt`, and `pow` in the Hill
    curves; the deep clones add to it in the brain and circuit twins;
  - in the composites, `brain_mood_modifiers` and the idle pharmacology tick, calls that Rust inlines.

  The two remedies below address these.
- **Against the record:** every figure is within 2.3% of the record above, which was taken at the milestone that
  wrote or last changed each twin. Nothing since has moved one.
- **Why five runs:** three twins each had one disturbed run (`pharmacology_tick_idle` 414 ns, `hpa_tick` 435 ns, the
  quiet spiking network 6,188 ns). After three runs the idle twin's median was 275 ns. Its other four runs are
  206–209 ns, in line with M5a's 211–212.

## At 2.0.1 (2026-12-05)

The post-review record of the P(-1) audit (`docs/development/audit-2.0.1.md`): five `cyrius bench` runs on the
2.0.1 code, in one window (09:51 to 09:54, x86_64, 6.7.18), at a load average of 1.27–2.11. Each figure is the
median of the five.

| Benchmark | Rust 1.3.0 | Cyrius 2.0.1 | Five runs | Ratio | 2.0.0 |
|---|---:|---:|---:|---:|---|
| `neurotransmitter_tick_all` | 67.07 ns | 764 ns | 761–770 | 11.4× | 786 ns, −2.8% |
| `receptor_map_tick_occupied` | 64.00 ns | 658 ns | 658–661 | 10.3× | 677 ns, −2.8% |
| `hpa_tick` | 29.17 ns | 327 ns | 325–328 | 11.2× | 334 ns, −2.1% |
| `circuit_tick_4pop_5syn` | 95.22 ns | 1,130 ns | 1,127–1,145 | 11.9× | 1,161 ns, −2.7% |
| `circuit_tick_32pop_64syn_inplace` | 166.16 ns | 3,000 ns | 2,990–3,028 | 18.1× | 3,037 ns, −1.2% |
| `pharmacology_tick_3drugs` | 271.47 ns | 3,843 ns | 3,830–3,864 | 14.2× | 3,987 ns, −3.6% |
| `pharmacology_tick_idle` | 20.82 ns | 203 ns | 203–204 | 9.8× | 209 ns, −2.9% |
| `spiking_network_100n_300syn_tick_0_5ms` | 350.39 ns | 5,276 ns | 5,216–5,337 | 15.1× | 5,406 ns, −2.4% |
| `spiking_network_100n_active_tick_0_5ms` | 850.04 ns | 8,757 ns | 8,722–8,896 | 10.3× | 9,023 ns, −2.9% |
| `brain_state_tick` | 534.23 ns | 9,670 ns | 9,634–9,743 | 18.1× | 9,916 ns, −2.5% |
| `brain_state_tick_with_drugs` | 785.70 ns | 12,309 ns | 12,241–12,320 | 15.7× | 12,655 ns, −2.7% |
| `brain_state_tick_inplace` | 458.33 ns | 6,200 ns | 6,189–6,252 | 13.5× | 6,375 ns, −2.7% |
| `brain_state_tick_with_drugs_inplace` | 651.72 ns | 8,451 ns | 8,355–8,519 | 13.0× | 8,641 ns, −2.2% |
| `brain_state_tick_60s_substepped` | 27,045 ns | 374,280 ns | 370,787–376,171 | 13.8× | 381,671 ns, −1.9% |
| `brain_mood_modifiers` | 18.13 ns | 215 ns | 211–217 | 11.9× | 217 ns, −0.9% |
| `composite_arousal` | 2.98 ns | 45 ns | 44–45 | 15.1× | 46 ns, −2.2% |
| `composite_stress` | 1.13 ns | 16 ns | 16–16 | 14.2× | 17 ns, −5.9% |

- **No speed claim.** Every twin is 0.9–5.9% under its 2.0.0 figure, and the composites sit at the bench's 1 ns
  resolution. But 2.0.1 changed no hot path beyond three guards: the brain tick's scratch reserve (S4), the light
  factor's overflow test (M1) and the reader's parse (J1). And this window was quieter, at a load of 1.27–2.11
  against the release's 2.25–2.91. The uniform shift is the window's. The audit's parts each measured the same twins
  in three runs against the 2.0.0 record and found no change past the window's spread.
- **The range:** 9.8× (`pharmacology_tick_idle`) to 18.1× (`brain_state_tick`, the 32-population circuit). The
  remedies below are unchanged; the `exp` cache stays on the 2.0.x performance line (audit D5).

## At 2.0.2 (2026-12-09)

2.0.2 moves kimiya's six tables and the Debug escape table from writable globals to `const` string literals
(CHANGELOG 2.0.2). A table read compiles to the same instructions either way, an absolute address and a load, and
no hot path gained an instruction. pow's new signaling-NaN test is on its special-case path only. So this is an A/B
of the 2.0.1 and 2.0.2 code, not a new absolute record.
- **Method:** both bench binaries were built the same way from `tests/mastishk.bcyr`, one on 2.0.1's `src/` and one
  on 2.0.2's. They ran in rotation four times, on x86_64 with 6.7.18. The host was shared with sibling libraries'
  gate runs, at a load of 6.2 falling to 2.7.
- **Reading the table:** each figure is the median of the four runs. The range is 2.0.2's four runs, and the ratio
  is 2.0.2's figure against Rust's. The absolute figures run 2–5% above 2.0.1's quiet-window record above, which is
  the host's load.

| Benchmark | Rust 1.3.0 | 2.0.1 code | 2.0.2 code | 2.0.2 runs | Change | Ratio |
|---|---:|---:|---:|---:|---:|---:|
| `neurotransmitter_tick_all` | 67.07 ns | 806 ns | 800 ns | 781–820 | -0.7% | 11.9× |
| `receptor_map_tick_occupied` | 64.00 ns | 694 ns | 700 ns | 671–787 | +0.7% | 10.9× |
| `pharmacology_tick_3drugs` | 271.47 ns | 4,074 ns | 4,118 ns | 3,955–4,149 | +1.1% | 15.2× |
| `pharmacology_tick_idle` | 20.82 ns | 215 ns | 212 ns | 207–219 | -1.2% | 10.2× |
| `hpa_tick` | 29.17 ns | 343 ns | 340 ns | 332–354 | -0.7% | 11.7× |
| `circuit_tick_4pop_5syn` | 95.22 ns | 1,196 ns | 1,191 ns | 1,160–1,227 | -0.4% | 12.5× |
| `circuit_tick_32pop_64syn_inplace` | 166.16 ns | 3,154 ns | 3,110 ns | 3,038–3,170 | -1.4% | 18.7× |
| `spiking_network_100n_300syn_tick_0_5ms` | 350.39 ns | 5,506 ns | 5,480 ns | 5,344–5,619 | -0.5% | 15.6× |
| `spiking_network_100n_active_tick_0_5ms` | 850.04 ns | 9,218 ns | 9,140 ns | 8,897–9,313 | -0.8% | 10.8× |
| `composite_arousal` | 2.98 ns | 47 ns | 46 ns | 44–47 | -2.1% | 15.4× |
| `composite_stress` | 1.13 ns | 17 ns | 16 ns | 16–17 | -2.9% | 14.6× |
| `brain_state_tick` | 534.23 ns | 10,152 ns | 10,076 ns | 9,839–10,297 | -0.7% | 18.9× |
| `brain_state_tick_with_drugs` | 785.70 ns | 12,958 ns | 12,918 ns | 12,661–13,248 | -0.3% | 16.4× |
| `brain_state_tick_inplace` | 458.33 ns | 6,529 ns | 6,482 ns | 6,325–6,627 | -0.7% | 14.1× |
| `brain_mood_modifiers` | 18.13 ns | 224 ns | 226 ns | 219–231 | +0.4% | 12.4× |
| `brain_state_tick_with_drugs_inplace` | 651.72 ns | 8,801 ns | 8,872 ns | 8,654–9,057 | +0.8% | 13.6× |
| `brain_state_tick_60s_substepped` | 27,045 ns | 388,146 ns | 388,995 ns | 380,556–397,903 | +0.2% | 14.4× |

- **No change.** Across all 67 benches the median change is −0.8%, and the 17 twins range from −2.9% to +1.1%.
- **Two earlier sets agree.** They used `cyrius bench`, three alternations each, at loads from 5.3 to 7.8. One ran
  the 2.0.1 code first and gave +1.1%; the other ran 2.0.2 first and gave +2.5%. In every set, whichever build ran
  at the higher load looked slower, so the sign follows the load, not the code.
- **Alignment.** The compiler packs string literals one after another, each with its NUL, so the tables start at no
  particular alignment. In the bench binary they start at 5, 6, 7, 0, 1, 2 and 3 bytes past a multiple of 8, and
  most 8-byte table loads are unaligned. A scratch build that padded every table to an 8-byte boundary ran in the
  same rotation. It measured −1.2% against 2.0.1, which is 0.4% from 2.0.2 and within the noise. Nothing
  measurable here depends on alignment.

## At 2.1.0 (2026-12-24): cyrius 6.7.24

2.1.0 moves the toolchain from 6.7.18 to 6.7.24 and takes `exp`, `ln`, `pow`, `cos` and the f64 text from the stdlib
(CHANGELOG 2.1.0). This is an A/B of 2.0.2's tree built with 6.7.18 and 2.1.0's built with 6.7.24, not a new absolute
record.
- **Method:** three compiled bench programs (`tests/mastishk.bcyr`) in rotation, twelve times, on x86_64: 2.0.2 on
  6.7.18, 2.0.2's own sources on 6.7.24, and 2.1.0. Each figure is the median of its twelve runs.
- **Reading the tables:** other projects' builds kept the machine busy (load 12–16, 16 threads), so 2.0.2's times
  are 1.3 to 1.7 times what the quiet windows above measured. Compare the columns with each other, not with Rust's
  figures or an earlier section. There is no Rust ratio here for that reason.

| Benchmark | 2.0.2 on 6.7.18 | 2.1.0 on 6.7.24 | 2.1.0's runs | |
|---|---:|---:|---:|---:|
| `neurotransmitter_tick_all` | 1,186 ns | 788 ns | 659–993 | 0.66× |
| `receptor_map_tick_occupied` | 1,090 ns | 701 ns | 605–795 | 0.64× |
| `hpa_tick` | 488 ns | 342 ns | 317–403 | 0.70× |
| `circuit_tick_4pop_5syn` | 1,762 ns | 1,230 ns | 1,006–2,111 | 0.70× |
| `circuit_tick_32pop_64syn_inplace` | 4,456 ns | 2,950 ns | 2,836–3,822 | 0.66× |
| `pharmacology_tick_3drugs` | 6,326 ns | 3,764 ns | 3,124–4,801 | 0.59× |
| `pharmacology_tick_idle` | 324 ns | 214 ns | 163–313 | 0.66× |
| `spiking_network_100n_300syn_tick_0_5ms` | 7,622 ns | 5,735 ns | 4,912–7,566 | 0.75× |
| `spiking_network_100n_active_tick_0_5ms` | 13,097 ns | 9,750 ns | 7,857–12,192 | 0.74× |
| `brain_state_tick` | 14,298 ns | 10,816 ns | 8,817–13,842 | 0.76× |
| `brain_state_tick_with_drugs` | 17,974 ns | 14,272 ns | 10,921–17,861 | 0.79× |
| `brain_state_tick_inplace` | 9,320 ns | 7,590 ns | 5,897–9,816 | 0.81× |
| `brain_state_tick_with_drugs_inplace` | 12,322 ns | 9,376 ns | 7,655–22,493 | 0.76× |
| `brain_state_tick_60s_substepped` | 571,624 ns | 413,206 ns | 348,245–569,192 | 0.72× |
| `brain_mood_modifiers` | 296 ns | 240 ns | 168–636 | 0.81× |
| `composite_arousal` | 74 ns | 40 ns | 38–61 | 0.54× |
| `composite_stress` | 28 ns | 12 ns | 12–23 | 0.43× |
| an f64's serde_json text | 6,770 ns | 1,540 ns | 1,260–2,457 | 0.23× |
| a brain with two drugs and a circuit, written as JSON | 516,916 ns | 199,217 ns | 159,721–314,649 | 0.39× |
| the same document read | 506,815 ns | 287,663 ns | 220,479–556,160 | 0.57× |
| the active 100-neuron network, written | 3,007,500 ns | 1,106,500 ns | 862,829–1,649,000 | 0.37× |
| an error's Display text | 2,256 ns | 866 ns | 680–1,302 | 0.38× |
| `msk_hill_equation` | 214 ns | 149 ns | 134–164 | 0.70× |

- **No bench is slower.** Across all 67 the median ratio is 0.70, and the largest is 0.91.
- **The ticks' gain is the compiler's.** Against 2.0.2's own sources on 6.7.24, 2.1.0's median ratio is 0.97. The
  single-module ticks, mostly `exp` calls, are at 0.79 to 1.12, less than the runs of one program differ by here, so
  ganita's `exp` costs about what the vendored copy did. The furthest above 1 is the Izhikevich neuron's half
  millisecond at 1.29×, 42 ns against 33 with runs from 29 to 53; its sixteen milliseconds are at 1.02×.
- **What 2.1.0's own changes give** is the text of an f64, on the stdlib's printer, and what writes one:

| Benchmark, both on 6.7.24 | 2.0.2's sources | 2.1.0 | |
|---|---:|---:|---:|
| an f64's serde_json text | 3,896 ns | 1,540 ns | 0.40× |
| an f64's `{:?}` text | 3,634 ns | 1,643 ns | 0.45× |
| the active 100-neuron network, written | 2,141,000 ns | 1,106,500 ns | 0.52× |
| a brain with two drugs and a circuit, written as JSON | 354,904 ns | 199,217 ns | 0.56× |
| an error's Display text | 1,132 ns | 866 ns | 0.77× |
| a TransmitterState written | 2,236 ns | 1,656 ns | 0.74× |

## The remedies the plan names (§3.4, P11)

- **A bit-identical `exp` cache.** A tick's `exp` arguments repeat from tick to tick at a fixed `dt`, because each
  transmitter's rate is fixed. Memoizing `exp(x)` by x's bits returns the same correctly rounded value at a lookup's
  cost. `neurotransmitter_tick_all` is its first measured candidate: its 13 `exp` calls, about 660 of its 938 ns,
  take arguments that recur every tick. In `receptor_map_tick_occupied` the EMA factor's argument recurs, and each
  receptor's regime argument recurs once its EMA has settled.
- **Hand-inlined helpers** where a benchmark shows the call overhead (`_msk_clamp` and friends). First applied at
  M2b part 3a: `#inline` on the ledger's two address helpers, and the receptor quiescence check written out where
  `msk_receptor_map_is_quiescent` and `msk_receptor_map_tick_all` ask it (`#inline` refused a `*T` parameter at
  6.7.18). Medians of three runs, before → after: `pharmacology_tick_idle` 318 → 219 ns, `pharmacology_tick_3drugs`
  4,911 → 4,419 ns, `receptor_map_tick_occupied` 774 → 688 ns; every golden row unchanged. 6.7.23's `#inline` takes
  the `*T`, so 2.1.0 has the check once more as one function, inlined at both sites. It costs what the written-out
  check did (medians of fifteen alternating runs, both on 6.7.24): 200 → 194 ns, 3,709 → 3,568 ns, 714 → 694 ns.

Each is a measured change with its before and after, recorded here, and leaves every golden row bit-identical.
