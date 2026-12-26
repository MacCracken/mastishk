# mastishk Rust → Cyrius port plan

> **Plan of record** for porting mastishk to Cyrius. The maintainer accepted every decision in §0.2 on 2026-12-02
> ("Accept all"), and [ADR 001](../adr/001-cyrius-port-rust-spec-accuracy-reference.md) records them. Rust **1.3.0** (tag `989d71b`) is the final Rust release. The Cyrius port
> ships as **2.0.0**, and **everything ports**: every module, feature, test, benchmark and the example.
>
> **Two references, two jobs.**
> - **Functionality** comes from Rust 1.3.0 in `rust-old/`, read as text: which functions, constants, defaults,
>   errors, check orders, events and tests exist. It is the functional spec.
> - **Correct values** come from accuracy: each golden value is the spec's formula evaluated with correctly rounded
>   primitives, from MPFR through Python. No golden value is "what Rust printed".
> - **Since 2.0.1** the functionality is ported, and the tooling no longer reads the Rust text either: 1.3.0's values
>   are frozen in `scripts/oracle/spec_values.py` ([ADR 001](../adr/001-cyrius-port-rust-spec-accuracy-reference.md),
>   as built at 2.0.1). This plan's references to `rust-old/` describe the port as it ran.
>
> **The port is done** (2.0.0, 2026-12-04). The plan keeps the versions and the stand-ins the port was made with. Since
> 2.1.0 mastishk is pinned to cyrius 6.7.24 and uses the stdlib where the plan vendors or transcribes a copy
> (`src/crmath.cyr`, `src/fmtf.cyr`, `_msk_fmod`, `_msk_copy`): §10's ledger, now closed, says what took each one's
> place, and [state.md](state.md) has the current pins.
>
> **No Rust anywhere in the tooling, from day one.** Nothing compiles, runs or links the Rust crate. Every generator,
> model, ledger and probe reference is Python (stdlib plus MPFR through ctypes). rasayan
> ([ADR 0005](../../../rasayan/docs/adr/0005-accuracy-is-the-reference.md)) and pramana
> ([ADR 010](../../../pramana/docs/decisions/010-python-proof-rust-tooling-removed.md)) reached this end state
> partway through their ports, after building and then retiring a Rust oracle. mastishk starts there.
>
> **Status:** planned and accepted 2026-12-02 (D1–D14). **Next:** M0 (§5), starting with step 0, the maintainer's
> freeze checks.

| Thing | Value | Source |
|---|---|---|
| Rust source (spec) | mastishk **1.3.0** (`989d71b`): **4,628** library code lines (no tests, comments or blanks) in 21 files; **214** public functions and methods; 51 public structs and 7 public enums; 60 serde types, 64 `Debug` derives, 7 `PartialEq` derives. Features: `std` (default), `logging`, `biochemistry` (rasayan 1.2), and `full` (all three) | `Cargo.toml`, `src/`, counts below |
| Rust health, 2026-12-01 (rustc 1.100) | 289 unit tests and 36 integration tests. There are no doc tests: the four fenced blocks in doc comments are `text`. `fmt --check`, clippy `-D warnings`, rustdoc `-D warnings`, `cargo audit` and `cargo deny` are all clean | the 1.2.0–1.3.0 release runs |
| Correctness baseline | **1.2.0** P(-1) audit: tick-rate independence (exact exponential integrators, `BrainState` sub-stepping), removable effect ledgers, Hill form, Bateman PK, steady-state reuptake, indirect agonism, signed receptor occupancy. **1.2.1**: ten accuracy follow-ups. **1.3.0**: LIF refractory, NREM2 return after NREM3, HPA/allostatic tunables, external spiking input | `CHANGELOG.md` |
| Rust's math | **f32 throughout** (state, parameters, `dt`). f64 appears only in the 31 bridge outputs, biochemistry's rasayan calls and the spiking clock. Rust std f32 calls go to glibc: `exp` at **81** sites in 16 modules (regions 34, brain 9, coupling 9, pharmacology 6), `ln` 3, `cos` 1, `powf` 1, `powi` 2, `ceil` 1 (then `as u64`), `rem_euclid` 1. Also `min` / `max` / `clamp` at **215** sites (60 / 42 / 113; NaN semantics load-bearing), `is_finite` 17, `is_nan` 1, `f32::EPSILON` 4, `as f32` 14, `as usize` 6, `as u64` 2. No `mul_add`, `sqrt` or `exp_m1` | `grep` of non-test `src/` |
| Rust benchmark record | 17 criterion benches recorded 2026-12-01 against 1.3.0's code (`bench-history.csv`, rows labelled `01d7a03`): `hpa_tick` 29 ns, `brain_state_tick` 534 ns (with drugs 786 ns), `brain_state_tick_60s_substepped` 27.0 µs, `spiking_network_100n_active_tick_0_5ms` 850 ns | `bench-history.csv`, `benchmarks.md` |
| Cyrius toolchain | **6.7.18** (installed; `~/.cyrius/current`) | `cyrius/VERSION` |
| Cyrius libraries | stdlib: math, vec, alloc, freelist, result, tagged, fnptr, str, fmt, io, **bayan** (JSON), **sakshi** + log. Vendored: correctly rounded `exp` / `ln` / `pow` / `cos` (kimiya / rasayan `mathx.cyr`) and the shortest-digit printer (`fmtf.cyr`). **rasayan 2.0.1** (Cyrius) for `biochemistry` | sibling `cyrius.cyml` files |
| Dependents | **bhava 2.0.0** (Rust): optional `neuroscience` feature → `mastishk = "1"`; it uses `BrainState::default`, `brain_mood_modifiers` and `BrainMoodEffect`. (2026-12-08: bhava's Cyrius port of 2.1.0 now pins this port, 2.0.1 then 2.0.2, under `neuroscience`; bhava 2.x on crates.io keeps `mastishk = "1"`.) **bodh 1.1.0** (Rust): no mastishk dependency today. **agnosai 2.6.1** (Cyrius): none. kiran and joshua have no local repo. **No Cyrius consumer yet.** Check crates.io reverse dependencies at M0 step 0 | `~/Repos/*/Cargo.toml`, `cyrius.cyml` |
| Upstream it depends on | rasayan **2.0.1**, already Cyrius. Its eight mastishk bridges are ported: `ry_serotonin_synthesis_rate`, `ry_dopamine_level`, `ry_norepinephrine_level`, `ry_gaba_glutamate_ratio`, `ry_acetylcholine_level`, `ry_endorphin_level`, `ry_cortisol_from_hpa`, `ry_melatonin_from_serotonin` | `rasayan/src/neurotransmitter.cyr`, `hormonal.cyr` |
| Target | mastishk **2.0.0**, Cyrius | this document |

---

## 0. Decisions

### 0.1 Already decided (maintainer, 2026-12-02), or carried from the sibling ports

- **mastishk ports to Cyrius like the other AGNOS libraries.** Rust 1.3.0 is the last Rust release.
- **Rust is the functional spec, and accuracy is the reference.** `rust-old/` is read as text and never compiled, run,
  linked or edited; the maintainer deletes it after 2.0. Golden values come from correctly rounded evaluation (MPFR),
  never from Rust output. Unlike rasayan's ADR 0001, there is no `Cargo.lock` to track and no Rust toolchain to pin,
  because nothing builds the Rust crate.
- **The tooling is Python**: stdlib plus MPFR (`libmpfr.so.6`) through ctypes, as rasayan's `scripts/oracle/`. No Python
  packages and no Rust.
- **Everything ports.** A Rust feature leaves the 2.0 scope only for a reason written against the language review
  (§1.2): a capability 6.7.18 lacks, a measured cost, or nothing to test against.
- **The spec is frozen.** Where 1.3.0 is wrong, the port does it right and an ADR 002 row records the divergence
  (rasayan P2). No Rust 2.0; API changes land in the Cyrius API only.
- **Correctly rounded primitives**, the same bits on x86_64 ELF, x86_64 PE and aarch64.
- **The range-edge sweep happens inside each milestone**, not as a library-wide audit afterwards (rasayan P3; kimiya
  had to reopen every module).
- **Upstream requests never block the port.** Each gap gets a local stand-in marked `UPSTREAM(Ln)`, a row in the
  conversion ledger (§10) and a drafted issue in `docs/development/issues/`.
- **Performance is measured, not gated.** Every criterion bench gets a Cyrius twin. The Rust column is 1.3.0's
  recorded run, because nothing re-runs Rust.
- **Three targets at every milestone**, one at a time: x86_64 ELF, x86_64 PE (wine) and aarch64 (qemu).
- **The maintainer does all git.** Each verified milestone part ends with a summary and a request to commit.

### 0.2 Accepted 2026-12-02 (maintainer: "Accept all"; ADR 001)

| # | Question | Decision | Not chosen |
|---|---|---|---|
| D1 | **Precision.** 1.3.0 is f32 everywhere. Cyrius's typed `f32` scalar has traps (§1.2): an f32 left operand reads its right operand's low 32 bits, an f32 assigned to an f64 copies the bits silently, and functions cannot return f32 or declare f32 constants. ganita's f32 transcendentals widen to f64 functions that are not correctly rounded. The Cyrius science libraries rasayan, pramana and kimiya are all f64, and soorat's precision policy keeps "science inputs f64". Most important: 1.3.0's f32 arithmetic is **not tick-rate independent at small `dt`** (§3.2). At 60 fps, allostatic load stops accumulating at 0.5 and grows 1.5× too fast below it, and a 30-day decay never decays | **f64 everywhere**: state, parameters, `dt` and outputs. The reference is the 1.3.0 formula in binary64 with correctly rounded primitives. Rust's f32 behaviour is measured against it (class F, §6) but not gated. ADR 005 records the widening | **Bit-faithful f32** (pravash's and selah's choice for GPU and file formats): keeps the 60 fps stall, needs correctly rounded binary32 primitives, and risks the f32 operator trap on nearly every line. **f32 storage, f64 compute, rounded once per store** (soorat rule b): the store's rounding keeps the stall |
| D2 | **The golden corpus in git** | **Generated, not committed** (pramana ADR 010). CI and local runs write `tests/golden/` with `gen.py` before `cyrius test`, and `scripts/oracle/digests.txt` (one sha256 per file) is committed. With MPFR as the only reference, no glibc or host libm enters a value, so the digests are the same on every host | Commit the corpus, as rasayan does (44 MB in git, plus a new copy per regeneration) |
| D3 | **How many independent models** | **Two implementations plus the tests**: the Python model in `gen.py`, written from the Rust text before the Cyrius module, and the Cyrius port. On top: every Rust test ported, the reference-value scenarios (§6.2) and `mpfr_ref.py --check`, which re-evaluates every class C and T row's primitives. rasayan ADR 0005's known weakness applies: a misreading the two models share would pass, and the ported tests are the guard | A third full model (`validate.py`, as rasayan's pre-M6 modules): roughly doubles the Python work |
| D4 | **Names.** Cyrius has one global namespace, and the last duplicate definition wins | A written `msk_` prefix: `msk_*` functions, `Msk*` structs, `MSK_*` constants, enum members and error codes, `_msk_*` private helpers. Methods are `msk_<type>_<method>(p, …)`. **`msk_`, `MSK_`, `mstk_` and `mas_` are unused** in every `*.cyr` under `~/Repos` (checked 2026-12-02) | `mstk_`; Rust names with collisions renamed one by one |
| D5 | **Bundles** (P5 in rasayan) | `[lib]`: every science module, logging and the bhava bridge. `[lib.biochemistry]`: `[lib]` plus `src/biochemistry.cyr` on an optional `[deps.rasayan]` (git tag 2.0.1, `[features] biochemistry = ["rasayan"]`). A consumer that only simulates never compiles rasayan's bundle | One bundle carrying rasayan |
| D6 | **JSON** (60 serde types) | **Hand codecs** (rasayan P7, pramana D5): readers on bayan's value tree with serde's derive semantics, i.e. `#[serde(default)]` at 52 sites, default functions (`default_refractory_ms`), 2 `skip`s, and the 1.1 `clearance_snapshot` migration. Writers produce serde_json's text byte for byte, using the vendored `fmtf.cyr`. **A 1.x document reads into 2.0**: its f32 decimal text is read as the nearest f64 of that text, not rounded through f32 first (ADR 002 row; D1) | `#derive(Serialize)`: no serde defaults, no validation hook, known gaps (§1.2) |
| D7 | **Errors** | `MSK_ERR_*` codes, append-only, from the six `MastishkError` variants plus `MSK_ERR_OUT_OF_MEMORY`, `MSK_ERR_DESERIALIZE` and `MSK_ERR_BUFFER_TOO_SMALL`. `msk_error_name` / `msk_error_message`; a rejected value goes to a level-gated sakshi event, not into the error | A "last error detail" string (no sibling precedent) |
| D8 | **Memory.** There are 14 growable containers. `SpikingNetwork` has 7 `Vec`s and a `BinaryHeap`, `Circuit` 2, `DrugProfile` 2, `PharmacologyState` 1, and the absorption cache 1. `BrainState` holds a `Circuit` and a `PharmacologyState`, so it is not plain data: Rust's `Clone` deep-copies, where a Cyrius struct copy would share the buffers. Cyrius's `vec` holds 8-byte words only, `vec_push` aborts on allocation failure, and the bump heap never frees | Owned types are freelist-allocated, with `msk_<type>_drop` and a deep `msk_<type>_clone(dst, src)`. Constructors write into caller storage. Buffers are (pointer, length, capacity) strided arrays, reserved when neurons, synapses or drugs are added. The event heap grows by doubling through the freelist, which frees the old buffer. **No allocation in a steady-state `tick`**, proved by probe P5's 10⁶-tick soak | Returning `alloc`'d pointers (leaks under the bump heap); `vec` of pointers to separately allocated structs |
| D9 | **The spike event queue.** The stdlib has no heap. serde writes a `BinaryHeap` as its backing array and reads one by pushing each element, so the in-flight spikes' JSON depends on the heap's internal layout | **Transcribe std's `BinaryHeap`** into `src/spike_heap.cyr`: `push` is `sift_up`, and `pop` swaps the last element into the root, then runs `sift_down_to_bottom` and `sift_up`. It is ordered by 1.3.0's `Ord` for `SpikeEvent`: earlier `arrival_ms` (`total_cmp`) first, then the lower synapse index. That order is total, so the pop sequence (and the inputs' summation order) is canonical; transcribing the algorithm also makes the backing array, and so the JSON, class A. The Python model transcribes the same algorithm, and P3 checks it | Any correct heap: same pops, but the JSON array order differs from 1.x's (an ADR 002 row). A sorted ring per synapse changes the summation order |
| D10 | **Logging** (64 `tracing` sites) | sakshi events with Rust's target names, level-gated. sakshi's spans are **not** level-gated (rasayan measured 204 ns per span with the level filtered out), so every span goes through rasayan's level-gated helpers. `MASTISHK_LOG` is read with `getenv` and takes level names and `mastishk=<level>`; other `EnvFilter` syntax is refused with a warning (rasayan ADR 0002 row 8). The `logging` feature's subscriber init becomes `msk_log_init`, in `[lib]` | Drop the per-tick events (breaks "tracing on all operations") |
| D11 | **`Debug`** (64 derives) | Carry it, as pramana D12 and pravash: `msk_<type>_debug(sb, alternate)` on `fmtf.cyr`'s Debug form, written in each module's milestone beside its JSON codecs | Drop it, leaving JSON as the only inspection format |
| D12 | **`f32` constants under D1.** `f32::EPSILON` guards four library divisions or floors: `autonomic` total, `hpa` half-saturation, `neurotransmitter` glutamate and the LIF `tau_m`. `f32::consts::PI` appears in chronobiology's ramp | Keep the guard **value** (2⁻²³, as `_MSK_GUARD_EPSILON`), so the guards behave as in 1.3.0. π becomes the f64 π, the source's intent. ADR 002 rows | `f64::EPSILON` (moves each guard's threshold by 2²⁹) |
| D13 | **`SpikingNetwork`'s clock.** 1.3.0 keeps a private f64 `clock_ms` behind a public f32 `time_ms` mirror, re-synced when the mirror is edited | Under D1, a single public f64 `time_ms`; the mirror and its resync go (ADR 002 row). A 1.x document's `clock_ms`, when present, wins over `time_ms` on read. **Amended at M5b part 2:** the reader applies 1.3.0's own resync, `clock_ms` (default 0.0) when its f32 rounding equals `time_ms`'s, else `time_ms`, so a save whose mirror was edited (a reset) resumes as 1.3.0 would; the writer writes the clock under both names (ADR 002 row 5) | Keep both fields |
| D14 | **Rust users meanwhile.** bhava stays on crates.io mastishk 1.3.x until it ports, and inherits the 60 fps stall (§3.2) | Spec frozen at 1.3.0 either way. Whether to ship a Rust **1.3.1** that widens only the slow accumulators is the maintainer's call. It would not move the spec. A deprecation notice for 1.3.x follows 2.0.0 | Fixing Rust 1.3.x first and re-freezing (kimiya/bijli style; delays the port for a Rust release) |

---

## 1. References and the language

### 1.1 Porting models (method only; the Rust → Cyrius mapping comes from the Cyrius docs, §8)

- **rasayan 2.0.1** (its repository, beside this one) is the structural template and mastishk's upstream. Like mastishk it
  is a set of stateful `tick()` modules with public state. Copy and adapt:
  - `scripts/oracle/`: `golden.py` (TSV format 1), `gen.py`'s `stateful()` generator, `mpfr_ref.py` (MPFR over ctypes)
    and `cr_verify.py`;
  - the harness `tests/parity.tcyr`, `parity_core.cyr` and `ulp.cyr`;
  - `scripts/gates.sh`, `surface_parity.py` and `rust_test_ledger.py`;
  - the Rust-semantics helpers' forms in its `src/mathx.cyr` (`min` / `max` / `clamp` with Rust's NaN semantics),
    `src/fmtf.cyr` and `src/json.cyr`, `src/logging.cyr`;
  - class T trajectories, and the per-milestone range-edge review.
- **pramana 2.0.1**:
  - ADR 010 (corpus generated by Python, never committed, with committed digests);
  - D11's memory convention (caller buffers, freelist-owned structs, a work-table pool from kimiya ADR 0007);
  - D12 (`Debug`), the language-review format (§1.2) and the upstream conversion ledger.
- **kimiya 2.0.1** (2.0.2 since mastishk 2.0.2): where the correctly rounded primitives come from (`exp`, `ln`,
  `pow`, `cos`, vendored by pramana's `scripts/vendor_crmath.py`),
  ADR 0006 (correct rounding as the target) and ADR 0007 (the work-table pool).
- **soorat** (in progress): D4's precision policy, the precedent for D1. Its rule (c) keeps science inputs in f64; it
  also introduced class E, measuring Rust's f32 against an f64 reference.
- **pravash, selah**: bit-faithful f32 ports, kept as the alternative to D1, and `fmtf.cyr`'s f32 printer if D1 is
  not taken.
- **Cyrius 6.7.18** (the `cyrius` repository): `docs/guides/cyrius-guide.md`, `docs/stdlib-reference.md`,
  `docs/stdlib-modules.md`, `docs/development/ecosystem-migration.md`, `docs/development/issues/`.
- **vidya** (the `vidya` repository's `content/cyrius/`): `language/core.cyml`, `features.cyml`, `tooling.cyml`,
  `stdlib_modules.cyml`, `types.cyml`, and `field_notes/compiler/gotchas.cyml` (the trap catalogue).

### 1.2 Language review: Cyrius 6.7.18 against mastishk's Rust surface

Reviewed 2026-12-02 against the guide, the stdlib, vidya's Cyrius notes and the open issues, with small probes
compiled on the installed toolchain. Abbreviations:
- **G**: `cyrius/docs/guides/cyrius-guide.md`
- **I/**: `cyrius/docs/development/issues/`
- **L/**: `~/.cyrius/lib/` (identical to `cyrius/lib/`)

**The review found no language reason to drop any module or feature.** Every gap has a workaround a sibling port
already uses.

| Rust feature | mastishk's use | Cyrius 6.7.18 | Verdict |
|---|---|---|---|
| `f32` scalar | everything | Typed `f32` exists: 4-byte packed fields, single-precision arithmetic, and a write of an f64 rounds to nearest. An f32 left operand reads the right operand's low 32 bits (`x * 2.0` is 0; it only warns). An f32 assigned or passed as f64 copies the bits silently. `fn f(): f32` and f32 consts are refused. Decimal f32 parsing double-rounds (G:120–154, 255, 4993; I/2026-11-15-f32-returns-consts-and-f16, I/2026-11-12-no-f32-decimal-parse) | **avoided by D1** |
| f64 math | 81 `exp`, 3 `ln`, 1 `cos`, 1 `powf` | The builtins (`exp`, `ln`, `sin`, `cos`, `sqrt`, `floor`, `ceil`, `trunc`, …) are within 1 ulp but not correctly rounded. `exp` and `ln` are not bit-identical across targets: x87 on x86, a polyfill on aarch64 (G:4734–4777; I/2026-11-09-exp-polyfill-double-rounds-subnormal-results). ganita's `pow` is within 1 ulp. There is no public `expm1`, `fmod` / `rem_euclid`, `is_nan`, `is_finite`, `powi` or scalar `fma` | vendor correctly rounded `exp` / `ln` / `pow` (rasayan `mathx.cyr`) and `cos` (kimiya); write an exact `_msk_fmod` stand-in (§8.1) |
| `min` / `max` / `clamp` | 215 | `f64_min(a, b)` is `a < b ? a : b`, so a NaN is ignored only as the first operand (L/math.cyr:753–761; I/2026-11-11-f64-min-max-drop-nan-only-as-first-operand) | `_msk_min` / `_msk_max` / `_msk_clamp` with Rust's rules, vendored with mathx |
| Float casts | `ceil() as u64`, `as usize` | `f64_to` truncates: NaN gives 0, and out-of-range values saturate to the **i64** bounds, so a negative value stays negative where Rust's `as u64` gives 0 (G:4743) | a saturating `_msk_f64_to_u64` that transcribes Rust's cast |
| Structs | 51 public, nested | Fields are typed. Nested structs are inline and declared above their user, assignment copies, and structs over 16 bytes return through a hidden pointer (G:1676–1962). Copies run byte-loop `memcpy` (I/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies) | port; tick through pointers, never by value |
| Fixed-size array fields | `[f32; 12]` in the private `AppliedDrugEffects` and `PendingEffects` ledgers | **Not supported**: `w: f32[12]` is a syntax error, and a field's address cannot be taken | 12 consecutive f64 fields with a pointer-offset helper (rasayan ADR 0002 row 14 did the same for `[f64; 10]`) |
| A call result stored into a field | the shape of every `tick` | `s.f = g(t.e)` stores the argument, not the result, when `g` returns a struct. Silent and **High** severity (I/2026-11-09-field-store-of-struct-call-copies-a-field-argument) | bind every call to a local before storing (rasayan's `CLAUDE.md` rule) |
| Methods, `impl`, traits | 214 methods; no public traits | `impl T { fn m(self) }` becomes `T_m`. Traits dispatch statically, and `dyn` exists (G:3599–3714) | free functions `msk_<type>_<method>(p, …)`, as rasayan |
| `#[non_exhaustive]` unit enums | `EegBand`, `TransporterType`, `ReceptorSubtype`, `SleepStage`, `DrugMechanism` | Integer enums with **global** variant names. An enum cannot be a function's return type (return an i64). `match` needs a `_ =>` arm (G:6965–7460) | `MSK_*` members, append-only, a `_ =>` arm everywhere |
| Data-carrying enum | `SpikingNeuron { Izhikevich(..), Lif(..) }` | no tagged unions | a tagged struct (kind plus both payloads); serde's externally tagged JSON by hand |
| `Vec<T>` of structs | 13 vectors | `vec` holds words only. `vec_push` aborts on allocation failure and keeps its outgrown buffer. `vec_sort_by` is unstable (L/vec.cyr:14; I/2026-11-11-vec-keeps-outgrown-buffer-and-aborts, I/2026-11-11-no-stable-sort) | D8's strided buffers; no sort on any path |
| `BinaryHeap` | the spike queue | none in the stdlib; phylax and agnosai hand-roll theirs | D9 |
| `Result`, `Option`, `?` | 49 `Result`, 5 `Option` | Value-form pairs that allocate nothing; both halves must be bound; `?` propagates (L/result.cyr, L/tagged.cyr; G:7244–7290). A struct of 8 bytes or less as a payload is read back as an address (I/2026-11-08-small-struct-result-payload-read-as-address). `f()?` on a `#must_use` function warns falsely | codes in `Result`; struct results through out-pointers; `?` written out, as rasayan |
| Closures | about 30, all internal (iterator adaptors) | Closures capture by value as heap handles with at most 5 parameters. Their parameters are untyped, and a captured f64 is untyped in arithmetic (I/2026-11-15-closure-captured-f64-is-untyped-in-arithmetic) | explicit loops in the same order; no closures |
| serde derives | 60 types | `#derive(Serialize)` has no `#[serde(default)]`, fixed arrays, `Option`, `u64` or data-carrying variants. It writes f32 widened (`0.10000000149011612`). Its decoders have open High bugs: a zero `Str` fault, the key scan reading past NUL, a `Vec<struct>` hang. It fails in a second `private` file (G:4548–4660; I/2026-11-11-derive-json-…, I/2026-11-07-derive-serialize-…) | hand codecs (D6) |
| JSON text | serde_json | bayan's Grisu2 printer round-trips but is not always shortest, and the stdlib has no shortest printer (I/2026-11-13-derive-debug-and-shortest-float-digits) | vendor `fmtf.cyr` (impetus / pravash / rasayan) |
| `Debug` | 64 derives | no derive | `fmtf.cyr`'s Debug form (D11) |
| `tracing` | 64 sites | sakshi takes `(msg, len)` and filters at run time; `#define SAKSHI_LEVEL` compiles levels out. **Spans are not level-gated** and read the clock on every call (L/sakshi.cyr:1764–2090) | events plus gated span helpers (D10) |
| `thiserror` | 6 variants | none needed | codes (D7) |
| Constants | every tuning constant and literal | `const` is untyped, and f64 constant arithmetic folds. There are no exponent literals (`1e-9` must be written out). A hex literal in a `const` is an integer, so f64 bit patterns go in a typed `var` (G:41–58, 7772) | `gen.py` writes positional decimals; bit patterns as `var x: f64 = 0x…`, as rasayan |
| Namespacing | 21 modules | One global namespace, and the last duplicate definition wins silently. `mod` leaks past its file; `private` works per file only (G:5178–5230; I/2026-11-11-duplicate-fn…, I/2026-11-11-mod-scope…) | the `msk_` prefix (D4) |
| Attributes | `#[must_use]`, `#[inline]` | `#must_use` and `#inline` exist. An attribute before a `var` attaches to the next function (I/2026-11-09-an-attribute-before-a-var-attaches-to-the-next-fn). `#inline` refuses some small numeric helpers, which can make kernels up to 7× slower (I/2026-11-11-inline-refuses-small-numeric-helpers) | attributes only directly on functions; inlining measured at P11 |
| Tests, benches, fuzz, coverage | 325 tests, 17 benches | `.tcyr` tests (`--bounds`), `.bcyr` benches, `.fcyr` fuzz (`--poison`). `coverage` counts **functions** (`--exec --min` gates) | port. The 80% target is function coverage |
| `cyrius port` | M0 | Moves the Rust tree to `rust-old/` and scaffolds the manifest, `src/`, docs and CI; it translates nothing. Open issue: it overwrites `CLAUDE.md`, `roadmap.md`, `state.md` and the workflows, writes version 0.1.0, leaves `bench` out of `[test] stdlib`, and `--dry-run` under-reports (I/2026-11-08-cyrius-port-clobbers-project-docs-and-omits-bench) | M0 step 2 restores from git |
| Optional dependency | `biochemistry` → rasayan | `[deps.<name>]` git + tag + `optional = true`, gated by `[features]` (rasayan's `[deps.bote]`) | D5 |

---

## 2. What is different about mastishk

1. **Everything is a stateful tick.** There are 41 `tick` functions. `BrainState` has 28 fields: 25 nested states
   plus its coupling parameters, age profile and modulation ledger. Fields are public, so the generator writes whole states through the spec's API shape, and every tick gets **single-step
   rows** and **trajectories** (class T). 1.2.0 made `dt`-independence a tested property: the same state after 600 s
   whether it was stepped at 0.016 s or 600 s. That property becomes a reference scenario (§6.2), checked at f64.
2. **Sub-stepping and data-dependent loops.** Each is transcribed exactly: same operation order, same caps, same
   tests. Each needs rows at its boundaries, one ulp either side, and at its cap. The loops are:
   - `BrainState::tick`: `((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS)`, with `max_step_seconds`
     defaulting to 1 s and `MAX_SUBSTEPS` = 1,209,600.
   - Izhikevich: 0.5 ms sub-steps as an integer `full_steps` plus a remainder, with a single-step fast path at
     `dt_ms ≤ 0.5`.
   - LIF: a step that ends the refractory period part way is split in two.
   - Sleep: up to 64 stage transitions per tick, carrying leftover time.
   - The absorption-rate Newton solve on `ln r = x(r − 1)`. Its rows record the iteration count.
3. **Removable effect ledgers.** `AppliedDrugEffects` and `AppliedModulation` add effects in one step and remove them
   exactly in the next, so modifiers never compound per tick. Apply and remove must be transcribed in order. Their
   `active` flags and the quiescent-receptor fast path are branch points.
4. **Memoisation must not change values.** `AbsorptionCache` is serde-skipped and only speeds up the Newton solve.
   The port may keep it, but rows must show a cold cache and a warm cache give the same bits.
5. **The event-driven spiking network.**
   - A per-synapse event heap (D9) with arrivals popped at `≤ now + 1e-9`.
   - An f64 clock (D13), and STDP that pairs on arrival time and counts each pair once.
   - BCM `update_threshold` and `weight_change`, and external input currents (`set_input`, `set_inputs`).
   - The bookkeeping vectors `spiked`, `last_spiked` and `spike_times`.
   - It holds most of the library's dynamic memory (D8).
   - `SpikingNeuron` is a data-carrying enum (`Izhikevich(..)`, `Lif(..)`), so it becomes a tagged struct, with
     serde's externally tagged JSON written by hand.
6. **Shapes Cyrius lacks, all with sibling precedent.** The two private ledgers hold `[f32; 12]` arrays, and Cyrius
   has no array fields, so they become 12 consecutive fields (§1.2). There are 13 `Vec`s and a `BinaryHeap` (D8, D9).
   `BrainState` owns buffers through its `Circuit` and `PharmacologyState`, so copying one is a deep clone, not a
   struct assignment.
7. **Rust's NaN semantics are load-bearing.** There are 215 `min` / `max` / `clamp` sites. `f32::max(NaN, x)` is `x`,
   and `clamp` propagates NaN. Cyrius's `f64_min` / `f64_max` differ, so the port uses `_msk_min` / `_msk_max` /
   `_msk_clamp` with Rust's rules, vendored with mathx. Every NaN, ±inf and negative-`dt` test from 1.2.0 becomes
   golden rows (`validate_dt`: non-finite first, then negative).
8. **Rhythms.**
   - `wrap_24`: a fast path plus a `rem_euclid` fallback. Cyrius has no `fmod`, so the fallback needs an exact
     stand-in (§8.1). Rows across every 24 h multiple, both signs and huge values.
   - `smooth_ramp`: `cos`, with flat segments that skip it.
   - CAR, the temperature and melatonin waveforms, and `melatonin_light_factor` (`1 − 0.9L²/(L² + 100²)`, with
     `powi(2)` as `x * x`).
9. **Serde compatibility.** A 1.x save must load in 2.0 (D6). That covers `#[serde(default)]` on every field added
   since 1.0 (52 sites), `default = "fn"` fields, the 2 skips, legacy migration (1.1's `clearance_snapshot`), and the
   spiking network's in-flight events, which are serialised.
10. **The bhava bridge.** 31 pure functions return f64 already, plus `BrainMoodEffect` and `brain_mood_modifiers`.
   bhava's call shape (`BrainState::default()`, ticked, then `brain_mood_modifiers`) gets dedicated golden rows and
   trajectory sessions, as rasayan pinned sharira's `MetabolicCoupling::tick`.
11. **biochemistry on rasayan 2.0.** Four functions call eight rasayan bridges. Under D1, the `f64::from` widenings
    vanish and the calls become `ry_*` calls in `[lib.biochemistry]`. rasayan's roadmap plans clearer bridge names in
    2.1.x but keeps the 2.0 names, so the tag pin in D5 matters.
12. **Tracing on every operation** (64 sites), including per-tick DEBUG/TRACE events on 29 ns functions. rasayan
    measured a filtered event at 4 ns and an ungated span at 204 ns. Probe P7 measures both on mastishk's hottest
    tick.

---

## 3. Accuracy: what Cyrius can do better than Rust

### 3.1 Method

- **The reference value** of a row is 1.3.0's formula, in the source's operation order, evaluated in **binary64** with
  every `exp`, `ln`, `cos` and `pow` **correctly rounded**. This is MPFR at 53 bits with binary64's exponent range
  and `mpfr_subnormalize`, as rasayan's `mpfr_ref.py`. Under D1 that is also the port's own arithmetic, so classes
  B, C and T compare at **0 ulp**.
- **Rust's own behaviour** is modelled, not run. (The model below was never built: ADR 005, as corrected at 2.0.2.)
  - `gen.py --f32` evaluates the same formulas the way 1.3.0 did: every `+ − × ÷` rounded to binary32, and each
    transcendental as MPFR at 24 bits. A double-precision op rounded once to binary32 is the exact binary32 result,
    since 53 ≥ 2·24 + 2.
  - glibc's `expf` and `logf` are within about 0.5 ulp of correctly rounded, so this model tracks 1.3.0 to within an
    occasional 1-ulp step, which is enough for class F's tolerance.

### 3.2 What f32 costs 1.3.0 (measured 2026-12-02, Python model of the f32 path)

| Process at 60 fps (`dt` = 1/60 s) | f32 (1.3.0) | Exact |
|---|---|---|
| Allostatic load accumulating at +0.5 cortisol excess, from 0.1 | +2.24e-5 per 1,000 ticks (16% fast) | +1.93e-5 |
| … from 0.3 | +2.98e-5 per 1,000 ticks (**54% fast**) | +1.93e-5 |
| … from 0.5 or above | **0, it stops** | +1.93e-5 |
| A 4-day decay factor (`sensitization_tau_days`) | 1 − 5.96e-8 (**24% fast**) | 1 − 4.82e-8 |
| A 30-day decay factor | **1, it never decays** | 1 − 6.43e-9 |

Rust's per-tick increment there is below half a binary32 ulp of the state, so the add rounds to nothing, or to a
whole ulp. 1.2.0's `test_outputs_independent_of_tick_rate` did not catch it: it compares 30 simulated minutes at
`dt` 0.1 s against 1, 60 and 600 s with a 0.05 tolerance. It never steps below 0.1 s, and it never runs long enough
for the day-scale processes. f64 has 2⁻⁵³ resolution near 1, which removes the effect for every `dt` down to the spiking network's
0.5 ms. **M0 probe P6** (done at part 3b) measured every dt-driven statement in the library: 123 statements, as 166
processes.
- At 60 fps, 9 statements stall and 8 more bias by at least 1%.
- Six are wrong even at 1 s, and so at every brain tick rate: receptor availability, allostatic accumulation and
  recovery, sensitization, and sleep debt awake and asleep.
- The worst new finding is the PK clock, which stops at 6.07 days at 60 fps, so a long-lived drug is never cleared.
- The circadian clock runs 18% slow from 16 to 24 h, so a simulated day lasts 25.4 h.

The table is in ADR 005.

### 3.3 Expected gains, Cyrius over Rust

- **`dt`-independence that holds at frame rates.** This is the 60 fps stall in §3.2, fixed by D1.
- **Correctly rounded `exp`, `ln`, `cos` and `pow`**, the same bits on all three targets. Rust's glibc `expf` gives
  host-dependent bits.
- **Less drift on long runs.** Allostatic load, receptor regulation, tolerance and Process S over days of simulated
  time accumulate ~1e-16 relative error per step in f64, against ~6e-8 in f32.
- **No new physics in 2.0.** The open 1.3.0 roadmap items (exact region couplings, the SSRI late-rise caveat) stay
  roadmap items (§12).

### 3.4 What accuracy costs

- **Correctly rounded `exp` is the hot cost.** kimiya's runs at about 39 ns (pramana §0.2 D2), against a few ns for
  glibc's `expf`. `regions` alone has 34 `exp` sites, `brain` and `coupling` 9 each.
- **The siblings' ticks ran 3–9× Rust.** rasayan's median twin was 6.2×, and its 15 tick twins ran 3.4× (JAK-STAT)
  to 8.9× (nuclear receptor). Two open toolchain issues add to it: small numeric helpers that `#inline` refuses, and
  byte-loop struct copies.
- **Measured at M0 part 3b (P11, port-parity §3):** the correctly rounded `exp` costs 51 ns per call and `pow` 146.
  `HpaState::tick`, transcribed, runs at about 340 ns against Rust's 29.2 ns, **about 11.7×**: small,
  transcendental-dense ticks land above the siblings' range. Revised expectation: **3–12×**, with
  `brain_state_tick` (534 ns in Rust) at several µs. Struct copies are cheap (P2: a 2.7 KB `BrainState` assignment is
  62 ns), so the cost is the exps and the helper calls.
- **The bit-identical remedies** (allowed in 2.0, since no row changes):
  - cache exp(−dt/τ) per (`dt`, τ), so a steady-dt tick runs no exp;
  - inline the `_msk_min` / `_msk_max` / `_msk_clamp` helpers by hand on hot paths.

  Both are measured at their modules' milestones.
- **One bit-identical speedup is allowed in 2.0:** caching `exp(−dt/τ)` per (`dt`, τ). It gives the same value, so no
  row changes.

---

## 4. Scope

### 4.1 Everything, by milestone

Dependency order (from `use crate::` in non-test code; the `crate::brain` mentions in leaf modules are doc links):
the leaves depend on `error` only. `pharmacology` needs `neurotransmitter` and `receptor`; `coupling` needs
`chronobiology`, `circuit`, `dmn`, `hpa`, `neurotransmitter`, `regions` and `sleep`; `brain` needs all of those plus
`autonomic`, `eeg`, `gut_brain`, `inflammation` and `pharmacology`; `bridge` needs `brain`; `biochemistry` needs
`neurotransmitter` and rasayan.

| Milestone | Rust module | Code lines | Public fns | Unit tests | Cyrius module(s) |
|---|---|---|---|---|---|
| M0 2c | *(correctly rounded primitives, NaN-semantic min/max/clamp, exact fmod)* | — | — | — | `src/crmath_data.cyr`, `src/crmath.cyr` (vendored from kimiya), `src/mathx.cyr` |
| M1 | *(JSON and Debug text)* | — | — | — | `src/fmtf.cyr` (vendored), `src/json.cyr` |
| M1 | `error.rs` | 32 | — | 3 | `src/error.cyr` |
| M1 | `logging.rs` | 14 | 2 | — | `src/logging.cyr` |
| M1 | *(public and private constants, `Default` literals)* | — | — | — | `src/constants.cyr`, `src/<module>_data.cyr` (generated) |
| M2a | `neurotransmitter.rs` | 148 | 10 | 12 | `src/neurotransmitter.cyr` |
| M2a | `receptor.rs` | 428 | 8 | 19 | `src/receptor.cyr` |
| M2b | `pharmacology.rs` | 741 | 15 | 31 | `src/pharmacology_data.cyr` (presets, generated), `src/pharmacology.cyr` |
| M3 | `hpa.rs` | 164 | 5 | 17 | `src/hpa.cyr` |
| M3 | `chronobiology.rs` | 164 | 6 | 16 | `src/chronobiology.cyr` |
| M3 | `sleep.rs` | 186 | 8 | 21 | `src/sleep.cyr` |
| M3 | `inflammation.rs` | 58 | 3 | 7 | `src/inflammation.cyr` |
| M3 | `gut_brain.rs` | 48 | 3 | 3 | `src/gut_brain.cyr` |
| M3 | `autonomic.rs` | 48 | 2 | 3 | `src/autonomic.cyr` |
| M4 | `regions.rs` | 566 | 48 | 30 | `src/regions.cyr` |
| M4 | `dmn.rs` | 75 | 6 | 9 | `src/dmn.cyr` |
| M4 | `eeg.rs` | 70 | 3 | 4 | `src/eeg.cyr` |
| M4 | `circuit.rs` | 158 | 9 | 16 | `src/circuit.cyr` |
| M5a | `spiking.rs` (neurons and rules) | 464 in all | 20 in all | 32 in all | `src/spiking.cyr` |
| M5b | `spiking.rs` (the network) | | | | `src/spiking.cyr`, `src/spike_heap.cyr` |
| M6 | `coupling.rs` | 376 | 15 | 20 | `src/coupling.cyr` |
| M6 | `brain.rs` | 532 | 16 | 24 | `src/brain.cyr` |
| M7 | `bridge.rs` | 228 | 31 | 15 | `src/bridge.cyr` |
| M7 | `biochemistry.rs` | 105 | 4 | 7 | `src/biochemistry.cyr` (`[lib.biochemistry]`) |

**Totals:** 214 of 214 public functions and methods, 289 unit tests, 36 integration tests, 17 benchmarks and 1
example (`examples/basic.rs`, at M8). The 23 lines of module wiring in `lib.rs` become the `[lib]` and
`[lib.biochemistry]` lists. Each module's JSON codecs and `Debug` writers land in that module's milestone.

### 4.2 Rust features → Cyrius

| Rust feature | Cyrius |
|---|---|
| `default` / `std` | `[lib]` (Cyrius has no `std` / `no_std` split) |
| `logging` | `src/logging.cyr` in `[lib]`: sakshi + `lib/log.cyr`, `MASTISHK_LOG` via `getenv` (D10) |
| `biochemistry` | `[lib.biochemistry]`: `[lib]` + `src/biochemistry.cyr`, optional `[deps.rasayan]` tag 2.0.1 (D5) |
| `full` | `[lib.biochemistry]` (`logging` is already in `[lib]`) |

### 4.3 API changes in the Cyrius version (seed for ADR 002)

| # | Rust 1.3.0 | Cyrius 2.0.0 | Golden comparison |
|---|---|---|---|
| 1 | f32 state, parameters, `dt` and returns | f64 throughout (D1, ADR 005) | the accurate f64 value; Rust's f32 behaviour as class F |
| 2 | `MastishkError` variants with `String` / f32 payloads, thiserror `Display` text | `MSK_ERR_*` codes in the value-form `Result`; `msk_error_name` / `msk_error_message` (D7) | the code, class A; message text not compared |
| 3 | methods on types; `impl Default` | `msk_<type>_<method>(p, …)`; `msk_<type>_default(out)` filled from generated constants | per function |
| 4 | owned `Vec`s and a `BinaryHeap` inside `SpikingNetwork`, `Circuit`, `DrugProfile`, `PharmacologyState`; `Clone` | freelist-owned structs with `_drop`, `_clone` and reserved capacity (D8); `last_spikes() -> &[usize]` as a (pointer, count) view | element-wise, class A / B |
| 5 | `SpikingNetwork.time_ms` f32 mirror plus private f64 clock | one public f64 `time_ms` (D13) | class A on reads of 1.x documents |
| 6 | the four `f32::EPSILON` guards | the same value, `_MSK_GUARD_EPSILON` = 2⁻²³ (D12) | rows at the guard ±1 ulp |
| 7 | `tracing` events and spans | sakshi, same targets, level-gated (D10) | not compared |
| 8 | `EnvFilter` directives in the subscriber init | level names and `mastishk=<level>`; other syntax refused with a warning | parsing rows, class A |
| 9 | `#[non_exhaustive]` enums `EegBand`, `TransporterType`, `ReceptorSubtype`, `SleepStage`, `DrugMechanism` | integer enums with `MSK_` members, append-only; a function returns the value as an i64 | class A |
| 9a | the data-carrying `SpikingNeuron` enum | a tagged struct; the same externally tagged JSON | class A |
| 10 | 1.x JSON documents (f32 text) | read as the nearest f64 of the decimal text (D6) | reader rows, class A |
| 11 | `derive(PartialEq)` on 7 types | `msk_<type>_eq` for the public ones | class A |

### 4.4 Not carried

Rust mechanics only: `#[inline]`, `#[must_use]` (it becomes `#must_use`), `#![forbid(unsafe_code)]`, lifetimes,
`Clone` / `Copy` derives (struct copies instead) and the f32 ↔ f64 conversions in `biochemistry` and `bridge`.
Nothing observable is dropped.

---

## 5. M0: prep, then initialize with `cyrius port`

0. **Freeze the spec.** *Maintainer: git only.*
   - 1.3.0 is tagged (`989d71b`). Publish it to crates.io if that hasn't happened, so bhava keeps building.
   - The benchmark record at that code (`bench-history.csv`, 2026-12-01T19:53:58Z) becomes the Rust column of
     `docs/benchmarks-rust-v-cyrius.md`.
   - Check crates.io reverse dependencies and record them in the header table.
1. **Scaffold.**
   - Run `cyrius port --dry-run .`, then `cyrius port .`. It moves `Cargo.toml`, `src/`, `tests/`, `benches/`,
     `examples/` and `target/` into `rust-old/`.
   - Move by hand into `rust-old/`: `scripts/bench-history.sh`, `scripts/version-bump.sh`,
     `docs/architecture/overview.md`, `docs/guides/usage.md` and the Rust workflows. The scaffold itself moves
     `benchmarks.md`, `bench-history.csv` and `deny.toml`.
   - Add `rust-old/LINES_OF_SOURCE.txt`.
   - Do not track `rust-old/Cargo.lock`. Nothing builds the crate, so it pins nothing.
2. **Repair what the scaffold overwrites.** This is an open issue at 6.7.18 (rasayan M0 step 2):
   - Restore `CLAUDE.md`, merging this repo's process with rasayan's Cyrius rule translations (cleanliness =
     `cyrius lint`, `fmt --check`, `vet`, `audit`, `doc --check`; `#must_use`; no `unwrap`/`panic` translates to no
     abort paths).
   - Restore the roadmap, README, CHANGELOG, workflows and `.gitignore` (`build/`, `tests/golden/`).
   - Keep `VERSION` at 1.3.0 until M8.
   - ADR 001 (the port and D1–D14) is written. Write ADR 002 (divergences, §4.3), ADR 003 (correct rounding),
     ADR 004 (JSON, D6) and ADR 005 (f64, D1, with P6's table).
3. **`cyrius.cyml`.**
   - `version = "${file:VERSION}"`, `cyrius = "6.7.18"`.
   - `[deps] stdlib = […]`: every leaf the code calls.
   - `[deps.rasayan]`: git, tag 2.0.1, `modules = ["dist/rasayan.cyr"]`, `optional = true`; and
     `[features] biochemistry = ["rasayan"]`.
   - The `[lib]` list in dependency order (§4.1); no `src/` file includes another.
   - `[lib.biochemistry]` as a full list.
   - `[test] stdlib = ["assert", "bench"]`.
4. **Math check.** Compare Rust's and Cyrius's NaN semantics for `min` / `max` / `clamp`. Check `is_finite` and `is_nan`
   as bit tests, `ceil`, f64 → u64 / usize casts (saturating, NaN → 0), `rem_euclid` against `wrap_24`, and signed zeros.
5. **The reference tooling** (`scripts/oracle/`, Python only):
   - `golden.py`: vendored from rasayan, TSV format 1 (`fn  class  inputs  outputs  note`, f64 as `f:<16 hex>`).
   - `mpfr_ref.py`: the MPFR binding at 53 bits, plus 24 bits for the f32 model.
   - `rustsrc.py`: reads `rust-old/src` as text: `const` items, `Default` literals, presets, doc comments. It carries
     a completeness proof that every `const` and `static` is covered.
   - `gen.py`: per-module input vectors (edges, the Rust tests' cases, seeded grids on rasayan's xorshift64*), the
     accurate outputs, the `--f32` class F model and the data files. `--check` regenerates in memory and compares
     bytes.
   - `digests.txt` (D2).
6. **Data generation.**
   - `src/constants.cyr`: every scalar const, public as `MSK_*` and private as `_MSK_*`, in one generated file, with
     the harness's `const` dispatcher (`tests/parity_const.cyr`) generated beside it (M0 part 2b).
   - Each module's `Default` literals and tables, generated as `src/<module>_data.cyr` **in that module's
     milestone**, as rasayan did, since a `Default` often calls its module's constructors. This includes the drug
     presets (SSRI, amphetamine, methylphenidate and the rest, with their Tmax and EC50 values) at M2b. Never
     retyped. (Amended at M0 part 2b: the plan first listed all 51 `Default` literals at M0.)
7. **The parity harness.** Copy rasayan's `tests/parity.tcyr`, `parity_core.cyr` and `ulp.cyr`. Each row is ok,
   FAILED, measured, accepted or pending; the exit code is the number of failing modules.
8. **Baselines on three targets** through `scripts/gates.sh`. Run targets one at a time and check for the summary line:
   wine can truncate output under load and still exit 0.
9. **Probes** (`scripts/probes/`, written up in `docs/development/port-parity.md`):
   - **P1**: sub-step counts at the boundaries (`BrainState`, Izhikevich, the sleep loop's 64-transition cap), the
     cast semantics, and `ceil` at exact multiples ±1 ulp.
   - **P2**: `BrainState` as a struct of 28 nested structs, including the ledgers' 12 consecutive fields in place of
     arrays. Covers its size, a deep `_clone` against a struct copy, a tick through a pointer, the cost of a byte-loop
     copy, and the field-store-of-call workaround (§1.2).
   - **P3**: the spike heap (D9). 10⁶ random pushes and pops against `heapq` on the same key give the same sequence.
   - **P4**: the absorption Newton solve, transcribed and compared on 10⁵ cases. Bits and iteration counts must be
     identical.
   - **P5**: a 10⁶-tick soak of the active spiking network and of `BrainState` with three drugs. Heap growth after
     warm-up must be zero (D8). **Moved to M5b and M6** (amended at M0 part 3a): neither structure exists before
     them, as rasayan's probe 5 moved to M5. **The network half is done (M5b part 2):** `scripts/probes/p5_soak.cyr`,
     in the gates, 10⁶ ticks on a refusing allocator with 0 allocations attempted; BrainState's half comes at M6.
   - **P6**: the f32 stall table (§3.2) for every slow accumulator and decay, at `dt` 1/60, 1/30, 0.1 and 1 s. This
     is ADR 005's evidence.
   - **P7**: sakshi's cost for a filtered event and a written one on a 29 ns tick (`hpa`).
   - **P8**: JSON. Read 1.x documents (f32 text, legacy fields, missing defaults), write serde_json's f64 text byte for
     byte with `fmtf.cyr`, and check that in-flight spikes round-trip.
   - **P9**: rasayan 2.0.1 as `[deps.rasayan]`. Resolve, lock and bundle `[lib.biochemistry]` on three targets, and
     confirm no name collides with rasayan's bundle.
   - **P10**: f64 hygiene on this toolchain (rasayan p12): literals, exponent-free constants and signed zeros.
   - **P11**: correctly rounded `exp` cost, and a skeleton `hpa` tick against Rust's 29 ns.
10. **Draft upstream issues** found by the probes in `docs/development/issues/` (§10), for the maintainer to file.

**M0 gate:** `cyrius build` (both profiles) and `cyrius bench` run; the harness runs on 0 modules with no warnings;
`gen.py --check` and the digests agree; `lint`, `fmt --check` and `audit` are clean; ADRs 002–005 are written.

---

## 6. Parity policy

### 6.1 Classes

| Class | Tolerance | mastishk examples |
|---|---|---|
| **A, exact** | bit-identical; equal integers, codes and bytes | constants, defaults and presets; enum values; `MSK_ERR_*` codes; sub-step, transition and Newton iteration counts; spike indices and counts; sleep stages; booleans; JSON and Debug text |
| **B, arithmetic** | ≤ 2 ulp, expected 0 | `+ − × ÷` only: the bridges, ledger apply and remove, the linear allostatic update, the STDP and BCM updates, the two `powi(2)` squares, `scale_odds` |
| **C, transcendental** | **0 ulp** against the MPFR-evaluated reference | every `exp` integrator step, Bateman PK, the Newton solve's and `time_to_reach`'s `ln`, `smooth_ramp`'s `cos`, the Hill equation's `powf` |
| **D, iterative** | relative ≤ 1e-12 | only where an ADR names a path that cannot be transcribed bit for bit. None are planned; the Newton solve is transcribed (P4) |
| **T, trajectory** | the full state at chosen frames, bit for bit | long runs of every `tick` at `dt` from 0.5 ms to 600 s, plus the §6.2 scenarios |
| **F, functional (measured)** | none gated: max relative error per row family, plus every discrete flip | 1.3.0's f32 path (`gen.py --f32`, never built: ADR 005 as corrected at 2.0.2) against the f64 reference. Every flip of a spike count, sleep transition or threshold crossing is listed and explained in ADR 005 |

- **A zero carries the reference's sign** in every class. ushma found `sum` seeded at +0.0 producing wrong-sign zeros.
- **Never widen a class to make a row pass.** A failure is a port defect, an upstream defect (draft the issue), or a
  spec defect (the port does it right, with an ADR 002 row).
- **Test every branch point on both sides:**
  - `MAX_SUBSTEPS` and the `max_step_seconds` multiples; the Izhikevich fast path at 0.5 ms; the refractory end inside
    a step.
  - The sleep thresholds: N1 at 0.1 h, NREM3 at 1 min, `RETURN_NREM2_HOURS`, the REM cap and the 64-transition cap.
  - The quiescent-receptor fast path; the drug ledger's `active` flag.
  - HPA's `dt = 0` early return; `decay(dt, τ ≤ 0)` and `rate(τ ≤ 0) = ∞`; `scale_odds` at factor 0.
  - `wrap_24` against `rem_euclid`; `smooth_ramp`'s flat segments; the spike arrival epsilon `1e-9`; the four
    `f32::EPSILON` guards; `validate_dt` on NaN, ±inf, −0 and negatives.

### 6.2 Functional parity with Rust

This is how "Rust is the functionality parity" is proven without running Rust:

- **Surface parity.** `scripts/surface_parity.py` reads `rust-old/src` as text. Every `pub fn`, method, const, type
  and enum member has a Cyrius counterpart or an ADR 002 row. It is gated.
- **The Rust test ledger.** `scripts/rust_test_ledger.py`: every unit, integration and doc test is ported into a
  `.tcyr` suite, or folded into golden rows with the ledger naming the rows. It is gated: 325 of 325 tests at M8.
- **Reference scenarios** with published sources, carried from the 1.2.x–1.3.0 tests and run at f64, as `.tcyr`
  tests plus class T rows:
  - cortisol half-life 66 min (Weitzman 1971);
  - the CAR peak of +60% about 36 min after waking (Clow 2004, Stalder 2016);
  - the temperature nadir at 04:30 and peak at 18:00 (Baehr 2000), and the melatonin peak at 03:00;
  - Process S (τw 18.2 h, τs 4.2 h); a night's sleep architecture (cycles, NREM3 front-loaded, REM growth);
  - allostatic load reaching 1.0 after 10 days and recovering over 30 (McEwen 1998);
  - the SSRI lag through 5-HT1A (Blier & de Montigny 1994); amphetamine as a releaser (Rothman 2001);
  - RS, FS and LIF firing rates at fixed inputs; `dt`-independence from 0.016 to 600 s.
- **Consumer call shapes.** bhava's `BrainState` session and `brain_mood_modifiers` get rows; 1.3.0's integration
  tests serve as scripted sessions.

---

## 7. Milestones

Every milestone ends with the full gate run:

- `cyrius build` on both profiles; `cyrius test` and `test --bounds` with no warnings.
- The full corpus on ELF, PE and aarch64 through `scripts/gates.sh`; `cyrius bench` against the Rust record.
- `vet`, `lint`, `fmt --check`, `doc --check` and `audit`; `coverage --exec` at 80% or more.
- `fuzz --poison --bounds` (`--poison=ab` since 2.0.1, audit T5) on every reader of untrusted input: JSON decoders,
  `MASTISHK_LOG`, `set_inputs`.
- `distlib --all` and `--check`; `deps --locked`.
- Surface parity and the test ledger (§6.2); the milestone's range-edge sweep and its JSON and Debug writers.
- The CHANGELOG and `state.md`.

| Milestone | Modules | Key work | Golden grid (minimum) |
|---|---|---|---|
| **M1 Foundation** | error, mathx, fmtf / json, logging, constants | `MSK_ERR_*` and `validate_dt`; vendored correctly rounded `exp` / `ln` / `pow` / `cos` and NaN-semantic `min` / `max` / `clamp`; serde_json's f64 text; `msk_log_init`; generated constants | `validate_dt` over NaN, ±inf, ±0 and negatives; each primitive over mastishk's ranges plus `cr_verify.py --quick`; 9k+ doubles' JSON text; every `MASTISHK_LOG` form |
| **M2a Neurotransmitters and receptors** | neurotransmitter, receptor | the transmitter profile tick; signed net occupancy; exact per-regime `relax` / `time_to_reach`; the quiescent fast path; `ReceptorMap::tick_all` | single steps over each field's edges and seeded states; up- and down-regulation over hours (T) |
| **M2b Pharmacology** | pharmacology | the four `Absorption` kinds, Bateman PK and the Newton solve (P4); the cache; Hill; reuptake odds scaling; indirect agonism; `Releaser`; the effect ledger and `remove_effects`; withdrawal; the presets; 1.1 save migration | each preset dosed, held and washed out (T); the solve's grid with iteration counts; cold vs warm cache; apply / remove round trips |
| **M3 Endocrine, rhythms and body** | hpa, chronobiology, sleep, inflammation, gut_brain, autonomic | `HpaKinetics` with `scale_load_timescales`; CAR; `wrap_24` / `smooth_ramp` / melatonin light; the sleep state machine with `post_nrem3`; inflammation timescales | the HPA scenarios and allostatic days (T); 24 h waveforms at 1 min; full nights at several `dt` with transition counts |
| **M4 Regions and cognition** | regions, dmn, eeg, circuit | 10 region states and 48 functions; LC sleep gating and `tick_toward`; raphe autoreceptor; DMN meditation decay; EEG bands; circuit propagation with the 32-population stack buffer, sign-preserving Hebbian learning, τ ≤ 0 guard | each region's tick over edges; circuit topologies 4 / 32 populations; Hebbian runs (T) |
| **M5a Spiking: neurons and rules** | spiking | Izhikevich (sub-steps, fast path, non-finite `dt` no-op); LIF (exact, refractory split); `StdpRule`, `BcmRule` | single steps across the 0.5 ms boundary and the refractory end; firing-rate sweeps over input (T) |
| **M5b Spiking: the network** | spiking, spike_heap | the event heap (D9, P3); delivery at `now + 1e-9`; STDP on arrival time; external inputs; in-flight serde; the f64 clock (D13) | idle and driven 100-neuron networks for 10⁴ ticks (T, spike indices class A); overlapping spikes; P5's soak |
| **M6 Whole brain** | coupling, brain | sub-stepping (`max_step_seconds`, cap); `AppliedModulation`; `wake_up` / `fall_asleep`; the coupling functions and maturation; drugs inside the brain | `dt`-independence 0.016–600 s (T); day / night / stress / drug-course sessions; the 60 s sub-stepped tick; P5 at brain level |
| **M7 Bridges and biochemistry** | bridge, biochemistry | the 31 bridge functions and `BrainMoodEffect`; bhava's call shape; `[lib.biochemistry]` on rasayan 2.0.1 (P9) | every bridge over its input's edges; bhava sessions (T); the four biochemistry functions over rasayan's inputs |
| **M8 Release 2.0.0** | all | the Rust test ledger at 325 of 325; the surface diff at zero; `docs/benchmarks-rust-v-cyrius.md`; the example as `docs/examples/basic.cyr` plus `.expected`; `docs/guides/migration-2.0.md` (§4.3, D1, D4, profiles); `VERSION` 2.0.0 | the full corpus green on ELF, PE and aarch64, both profiles |

Order: M1 → M8. M2, M3 and M5 split into verified sub-parts per CLAUDE.md task sizing (a module per part where a
module is large: `pharmacology`, `regions`, `spiking`, `brain`). M6 comes after M2–M5 because `BrainState` composes
them all, and its trajectory harness becomes every later scenario's.

---

## 8. Rust → Cyrius mapping

### 8.1 Math functions

| Rust (f32) | Call sites | Cyrius (f64, D1) | Class |
|---|---|---|---|
| `exp` | 81: every exact integrator (`decay`, `relax`, `tick_toward`), Bateman PK, the waveforms | `_msk_km_cr_exp` (`src/crmath.cyr`, vendored from kimiya 2.0.2, correctly rounded) | C |
| `ln` | 3: the absorption Newton solve's seed and iteration (`pharmacology`), `time_to_reach` (`receptor`) | `_msk_km_cr_ln` | C |
| `cos` | 1: `smooth_ramp` | `_msk_km_cr_cos` | C |
| `powf` | 1: the Hill equation's `(ec50 / c)^n` | `_msk_km_cr_pow` | C |
| `powi(2)` | 2: melatonin light `L²`, the dopamine inverted-U `(level − 0.5)²` | `x * x` | B |
| `ceil` then `as u64`, `clamp(1, MAX_SUBSTEPS)` | 1: brain sub-steps | builtin `f64_ceil`, then `_msk_f64_to_u64`, which transcribes Rust's saturating cast (`f64_to` keeps negatives negative) | A |
| `rem_euclid(24.0)` | 1: `wrap_24`'s fallback | Rust computes `r = x % 24` (an exact `fmod`), then adds 24 when `r < 0`. Cyrius has no `fmod`, so `_msk_fmod` transcribes hisab 3.5.0's exact `f64_fmod` (`hisab/src/f64_util.cyr:76`, fdlibm's shift-subtract; pravash's `_pv_fmod` did the same). It is `UPSTREAM(L1)` until `lib/math.cyr`'s `f64_fmod` ships ([proposal](../../../cyrius/docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md)), and Python's `math.fmod` is its reference. Never `%` on f64 values: it takes the integer remainder of the bits, silently | A for the `fmod`, B for the add |
| `min` / `max` / `clamp` | 215 | `_msk_min` / `_msk_max` / `_msk_clamp` with Rust's NaN semantics | A |
| `is_finite`, `is_nan` | 17, 1 | `_msk_is_finite`, `_msk_is_nan` (bit tests) | A |
| `abs` | 3 | builtin `f64_abs` | A |
| `as usize` / `as u64` from floats | 8 | saturating conversions as Rust's casts (NaN → 0) | A |
| `as f32` | 14 | gone (D1) | — |
| `f32::EPSILON`, `f32::consts::PI`, `f32::INFINITY` | 4, 3, 3 | `_MSK_GUARD_EPSILON` (D12), f64 π, `+inf` bits | A |

### 8.2 Libraries

| Rust | Cyrius |
|---|---|
| `serde` + `serde_json` | hand codecs: bayan's value tree to read, `str_builder` + vendored `fmtf.cyr` to write (D6) |
| `thiserror` | `MSK_ERR_*`, `msk_error_name` / `_message` (D7) |
| `tracing` / `tracing-subscriber` | sakshi + `lib/log.cyr`, `MASTISHK_LOG` (D10) |
| `rasayan` 1.2 (Rust) | rasayan **2.0.1** (Cyrius), optional `[deps.rasayan]`, `ry_*` bridges (D5) |
| `criterion` | `cyrius bench` (`*.bcyr`), all 17 Rust benchmarks twinned |
| `std::collections::BinaryHeap` | `src/spike_heap.cyr`, transcribing std's algorithm (D9); the stdlib has no heap |

### 8.3 Types and idioms

| Rust | Cyrius |
|---|---|
| plain-data state structs with pub fields (`*State`, `*Params`, `*Kinetics`) | `Msk*` structs with f64 fields; JSON and Debug writers per type |
| `tick(&mut self, dt) -> Result<(), MastishkError>` | `msk_<type>_tick(p, dt): Result` through a pointer; every call result bound to a local before a field store |
| `impl Default` | `msk_<type>_default(out)`, filled from generated constants |
| `Clone` of a type that owns buffers (`BrainState`, `Circuit`, `SpikingNetwork`, `PharmacologyState`, `DrugProfile`) | `msk_<type>_clone(dst, src)`, a deep copy; plain struct assignment only for buffer-free types |
| `[f32; N_TRANSMITTERS]` ledger arrays | 12 consecutive f64 fields and `_msk_ledger_at(p, i)`; JSON still writes a 12-element array |
| `SpikingNeuron` with data | `MskSpikingNeuron { kind; izh: MskIzhikevichNeuron; lif: MskLifNeuron; }` |
| `Vec<T>` fields | freelist-owned strided buffers, reserved at add time (D8) |
| `BinaryHeap<SpikeEvent>` | `src/spike_heap.cyr`, std's algorithm (D9) |
| `Vec<Option<f64>>` (`spike_times`) | an f64 per neuron plus a presence byte; JSON writes `null` for absent |
| `&[usize]` returns (`last_spikes`) | a (pointer, count) view, valid until the next mutating call |
| `Result<T, E>` with a struct `T` | an out-pointer and a `Result` code |
| iterator chains and closures | explicit loops in the source's order (the summation order is part of the bits) |
| `f32::max` / `min` / `clamp` | `_msk_max` / `_msk_min` / `_msk_clamp` |
| `#[must_use]`, `#[inline]` | `#must_use` and `#inline` directly above a `fn`, never above a `var` or `const` |

---

## 9. Performance expectations

- **The Rust column** is the 1.3.0 record (17 benches, 2026-12-01, this host). It is not re-run.
- **Cyrius twins** do the same work as each criterion bench, measured pinned at each milestone, with both columns in
  `docs/benchmarks-rust-v-cyrius.md`.
- **Expect 3–12× Rust** on the ticks (§3.4, revised by P11), most of it correctly rounded `exp` and helper calls.
- **A slow row is a finding to file with its numbers, not a gate.** Bit-identical speedups (the decay-factor cache in
  §3.4, struct-copy avoidance) are in scope for 2.0. Anything that changes a value is not.

---

## 10. Upstream requests and the conversion ledger

All of it is closed since 2.1.0 (cyrius 6.7.24): the proposals shipped, the issues are fixed, and every ledger row
below is `closed`. The list is as it was planned at 6.7.18.

- **A shared correctly rounded math tier** (ganita's open issue). mastishk would otherwise carry another private copy,
  after impetus, kimiya, ushma, rasayan, pramana and soorat.
- **The Rust-shaped f64 surface** (rasayan's addendum to I/2026-11-11-f64-min-max-drop-nan-only-as-first-operand):
  NaN-correct `min` / `max`, `is_nan`, `is_finite`, public `expm1`, and a saturating unsigned conversion.
- **Language and stdlib expansions, proposed 2026-12-02** in `cyrius/docs/development/proposals/`. Each backs its
  case with a scan of the sibling repositories for hand-rolled workarounds and with probes on 6.7.18:

  | Proposal | Evidence | mastishk's stand-in | Shipped, and what 2.1.0 does |
  |---|---|---|---|
  | [Inline fixed-size array struct fields](../../../cyrius/docs/development/proposals/archived/2026-12-02-inline-fixed-array-struct-fields.md) (`offset: f64[12];`, `s.f[i]`) | 52 workaround definitions in 9 repos; the archived 2026-07-06 design covers `Vec<T>` handle fields only | 12 consecutive fields per ledger (§1.2) | 6.7.22. The ledgers keep their fields: the layout is the same, and the index helper is written |
  | [Data-carrying enum variants stored inline](../../../cyrius/docs/development/proposals/archived/2026-12-02-data-carrying-enum-variants.md) (`enum E: union`) | 29 hand-rolled sites in 14 repos; `MskSpikingNeuron` 120 → 72 bytes; stage 2 is the open derive issue's tagged form | a tagged struct holding both payloads (§8.3) | 6.7.23. `MskSpikingNeuron` keeps its form: its fields are public |
  | [A binary heap in the stdlib](../../../cyrius/docs/development/proposals/archived/2026-12-02-stdlib-binary-heap.md) (`lib/heap.cyr`, Rust's algorithm) | 11 sites in 9 repos; the reference implementation matches the Python model on 168 traces | `src/spike_heap.cyr` (D9) | 6.7.21. The heap stays mastishk's (L5) |
  | [Exact `f64_fmod` and `f64_rem_euclid`](../../../cyrius/docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md) | 11 inexact remainders in 7 repos; the concrete design for ganita's open `2026-11-11-no-fmod.md`; 0 mismatches on 7.0M pairs over three targets | `_msk_fmod` from hisab 3.5.0 (§8.1, L1) | 6.7.21. `f64_rem_euclid` (L1) |

  Each stand-in has an `UPSTREAM(Ln)` ledger row.
- **Found by the proposals' scans, outside mastishk's scope** (2026-12-02), each for its own repo's issue:
  - **cyrius, `match`:** a payload pattern compiles as a constructor call. `Rect(w, h) =>` on a boxed enum never
    matches, and `Pt(x) =>` on a `: stack` enum matches without binding `x`. (A compile error at 6.7.24.)
  - **cyrius:** `%` on two f64 operands silently takes the integer remainder of the bits (`7.5 % 2.0` is
    `0x001E000000000000`). (It warns since 6.7.23.)
  - **cyrius:** the field-store-of-call issue reproduces through a nested-struct array stand-in.
  - **Inexact float remainders** in ghurni (2π wraps: 95.7% of angles differ, some come out negative), prani (a
    whole-period error once per chirp) and szal (its calculator's `%`).
  - **Queues:** phylax's dequeue builds and leaks a `vec` per pop; sit pops equal-timestamp commits in arbitrary order;
    daimon's `fed_vector_store.cyr:184` keeps an O(n²) top-k.
- **`vec` keeps its outgrown buffer and aborts** (rasayan's addendum), which bears on D8.
- **Struct-copy and inlining costs** (I/2026-11-02-memcpy-memset-byte-loops…, I/2026-11-11-inline-refuses-small-numeric-helpers):
  add mastishk's P11 numbers as an addendum.
- Anything P1–P11 find.

**The ledger.** One row per stand-in. A row is `open` until its upstream change ships and the stand-in goes, then
`closed`. Each stand-in file is a backticked `src/…` path carrying an `UPSTREAM(Ln)` note, and each request a
backticked `<repo>:<path>`:

| Ledger | Status | Stand-in | Waits for | Parity |
|---|---|---|---|---|
| L1 | closed | `_msk_fmod` (`src/mathx.cyr`), hisab 3.5.0's exact `f64_fmod` | shipped in cyrius 6.7.21 (`lib/math.cyr`), the proposal archived as `cyrius:docs/development/proposals/archived/2026-12-02-exact-f64-fmod-and-rem-euclid.md`. 2.1.0 calls `f64_rem_euclid` | `f64::rem_euclid` rows unchanged, class A |
| L2 | closed | `src/crmath.cyr` and `src/crmath_data.cyr`, kimiya 2.0.2's correctly rounded `exp` / `ln` / `pow` / `cos` (ADR 003) | shipped in ganita 1.3.0 (`ganita_f64_<f>_cr`), `ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md`; the 6.7.24 stdlib carries ganita 1.5.1. 2.1.0 calls it, and both files are gone | every class C row at 0 ulp; `cr_verify.py`; `tests/rounding.tcyr` |
| L3 | closed | `src/ucd.cyr`, Grapheme_Extend for Rust's `{:?}` of a str (M1 part 1) | retired: see below | — |
| L4 | closed | `_msk_copy` and `_msk_zero` (`src/owned.cyr`), word-at-a-time copies (M4 part 4: an 80-byte `memcpy` 134 ns against 25 ns; a circuit's clone and drop 2.4 → 0.7 µs) | shipped in cyrius 6.7.19 (`lib/string.cyr`), `cyrius:docs/development/issues/archived/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md`. 2.1.0 calls the stdlib's | every owned type's rows unchanged |
| L5 | closed | `src/spike_heap.cyr` (M5b part 1): std's `BinaryHeap` push and pop (`sift_up`, `sift_down_to_bottom`) on SpikeEvent's order, on an owned buffer that grows by doubling (D9) | shipped in cyrius 6.7.21 (`lib/heap.cyr`, Rust's algorithm), `cyrius:docs/development/proposals/archived/2026-12-02-stdlib-binary-heap.md`. **Kept**, no longer as a stand-in: see below | every `spiking::SpikingNetwork` row unchanged: the same backing array, so the same in-flight JSON; probe P3 |

L3 was `src/ucd.cyr`, Grapheme_Extend for Rust's `{:?}` of a str (M1 part 1). M1 part 3b replaced it with rustc's own
escape set, vendored from pravash (`src/str_debug_data.cyr`, no stand-in), and L3 is retired.

L5's heap is mastishk's own code now. The stdlib's is a block of its own, reached through a handle and compared through
a function pointer: with 10 to 300 spikes in flight a pop and a push cost 1.6 to 1.8 times what they do here (x86_64,
6.7.24), and the network's struct holds this heap's three words in place.

`scripts/upstream_ledger.py --check` (pramana's, in the gates and CI since 2.0.1) lists every `UPSTREAM(Ln)` stand-in
and fails when a ledger row and the code disagree.

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| P6 finds a slow process §3.2 missed, or a discrete flip D1 cannot explain | P6 runs before any module; each finding is an ADR 005 row before M1 |
| The Python model and the port share a misreading (no Rust run to catch it) | Every Rust test is ported (325); the §6.2 reference scenarios; `mpfr_ref.py --check`; models written from the Rust text, not from the Cyrius module |
| Class T amplifies any 1-ulp difference over long runs | Transcribe operation for operation, with no algebraic "simplifications". Neither Cyrius nor Python contracts to FMA; P10 confirms it |
| The bump heap and growable networks | D8, P5 soaks at network and brain level |
| Toolchain defects, especially the silent ones: a call result stored into a field, f32 bit copies (avoided by D1), closure-captured f64s, small-struct `Result` payloads | the §1.2 rules written into `CLAUDE.md` at M0 step 2; probes P1–P3 and P10 before any module; no closures and no struct payloads in `Result` |
| No array fields, no heap, no `fmod` | sibling-precedented stand-ins (§1.2, D9, §8.1), each in the upstream ledger |
| Performance of correctly rounded `exp` in 81 sites | measured (P11); the bit-identical decay cache; filed, not gated |
| rasayan renames its bridges in 2.1.x | pin tag 2.0.1 (D5); move with rasayan deliberately |
| bhava stays on Rust 1.3.x with the f32 stall | D14: the maintainer decides on a Rust 1.3.1; spec unaffected |
| Python effort: rasayan's `gen.py` is 2,755 lines for a library 1.5× mastishk's size | `gen.py`'s shared `stateful()` generator; one module's model per milestone part |

---

## 12. After 2.0.0

- **2.0.x** (no API change): delete `rust-old/` (the maintainer); retire `surface_parity.py` and
  `rust_test_ledger.py` (their records stay); bhava's move to 2.0 (in its own repo, as a Cyrius port or through the
  JSON boundary); file and follow the upstream drafts; performance work.
- **2.1.x**: the 1.3.0 roadmap items, which are performance and modelling rather than parity: exact region couplings
  and the SSRI late-rise caveat near saturation. Also the API refinements the port surfaces, such as parameter records
  for long argument lists (rasayan's 2.1 pattern).
- **2.2.x onward**: the 1.x roadmap's "Road to v2.0 — World-Class Completeness" list (pharmacology, neuromodulators,
  regions, computational models). Its version label predates the port, so it moves behind 2.0.0, the port release.

`roadmap.md` carries this section forward from 2.0.1, release line by release line. 2.1.0 took the number planned here
for the modelling items, so they are its 2.2.x line and the completeness list its 2.3.x–2.7.x lines.
- A deprecation notice for crates.io 1.3.x after 2.0.0.

---

## 13. Tracking

| Milestone | Status | Golden rows | Rust tests ported | Bench twins | Notes |
|---|---|---|---|---|---|
| M0 Prep + scaffold + tooling + probes | D1–D14 accepted 2026-12-02 (ADR 001). **Part 1 done 2026-12-02** (steps 0–3): `cyrius port` scaffold; the Rust workflows, scripts and Rust-only docs moved into `rust-old/`; the clobbered docs restored; `CLAUDE.md` merged with the Cyrius rules; ADRs 002–005; `cyrius.cyml` (`${file:VERSION}`, `bench`, optional rasayan 2.0.1); `cyrius audit` clean. **Part 2 done 2026-12-02** (steps 4–7), in three bites. 2a: probe 0, whose shared 108 lines match rasayan's byte for byte, plus `as u64` and the silent f64 `%`; the Python tooling (`golden.py`, `mpfr_ref.py` with binary32 for class F, `rustsrc.py`, `gen.py`, `digests.txt`). 2b: `src/constants.cyr` and `tests/parity_const.cyr` generated; step 6 amended (Defaults per module). 2c: kimiya's `exp`/`ln`/`pow`/`cos` vendored (`scripts/vendor_crmath.py`); `src/mathx.cyr` (Rust-semantics helpers, hisab's exact `fmod`); rasayan's harness; `[lib]`; CI writes the corpus. **Part 3a done 2026-12-02**: `scripts/gates.sh`, whose first run took 126 s with every step at exit 0; `cr_verify.py`, 5.16M arguments, 0 mismatches on three targets; P1 and P4 identical to their references on three targets; P3 identical on all traces; P2's claims hold, BrainState is 2,736 B, and struct assignment is 72× faster than `memcpy`; P10. **Part 3b done 2026-12-02**:
- P6: the f32 stall table, 123 statements in ADR 005; the PK clock stops at 6 d at 60 fps;
- P7: gated spans cost +3–13 ns, raw spans +170–210 ns;
- P8: fmtf vendored, 0 differences on 22,241 doubles and 12,444 1.x texts, three targets;
- P9: rasayan 2.0.1 locked and vendored, no collisions, bridges identical on three targets;
- P11: the HPA tick is about 11.7×, and §3.4 is revised to 3–12×;
- three upstream addenda drafted;
- `sakshi`, `log` and `bayan` in `[deps]`;
- `gates.sh` exits 0 in 220 s.

**M0 done.** P5 moves to M5 and M6 | 5,876 (constants 53; math 5,823: A 2,551, B 592, C 2,680) | — | — | all 5,876 ok on ELF, `--bounds`, PE and aarch64; the builtins' shadow lines show the target dependence (port-parity §2a); step 0's crates.io publish and reverse-dependency check are the maintainer's (`state.md`) |
| M1 Foundation | **Part 1 done 2026-12-02**: `src/error.cyr` (the `MSK_ERR_*` codes, `validate_dt`, thiserror's Display text through four `msk_error_display_*` writers into caller buffers, Rust's `{:?}` of a str), `src/ucd.cyr` (generated, `UPSTREAM(L3)`), `scripts/surface_parity.py` (error: 9 of 9) and `scripts/rust_test_ledger.py`. **Part 2 done 2026-12-02**: `src/logging.cyr` (`MASTISHK_LOG` as Rust's filter reads it for one level; refused forms take the default; the event helpers, 5 ns a filtered site), the fuzz harness, the M1 benches, `logging_xcheck.py` (the 98 read forms match Rust's own filter through rasayan's measurement). **Part 3a done 2026-12-02**: `src/json.cyr` (serde_json's writers, which reserve first and never abort; serde's readers on bayan; ADR 004's mapped gaps), `json_xcheck.py` (0 differences on rasayan's 19,943 rows of serde_json's own output). **Part 3b done 2026-12-02**: `src/debug.cyr` (`{:?}` of an f64, the `{:?}` / `{:#?}` layout; `debug_xcheck.py`: 0 differences on pravash's recordings of rustc), and rustc's own str escape set vendored from pravash (`src/str_debug_data.cyr`), replacing part 1's rule, which was wrong on 6 code points. **M1 done 2026-12-02** | 36,705 (error 660, logging 196, json 20,429, debug 9,544; 16 accepted, ADR 004) | 7 of 7 due: error.rs's 3, and tests/integration.rs's 4 error-Display tests (logging.rs has none) | — (error.rs and logging.rs have no Rust bench) | all rows ok; gates in `port-parity.md` §4 |
| M2a Neurotransmitters and receptors | **Done 2026-12-02** in three parts: `src/neurotransmitter.cyr` (both types, every method, Default generated, codecs with 1.x's defaults, Debug, events); `src/receptor.cyr` (both enums, ReceptorState with its exact per-regime tick, ReceptorOccupancies, ReceptorMap with its quiescent fast path, codecs with 1.x's defaults, Debug; names and defaults generated). Surface 19 of 19 and 51 of 51 | 9,727 (neurotransmitter 2,094: 1,445 C, 644 A, 5 T; receptor 7,633: 7,022 C, 601 A, 10 T) | 33 of 33 due: neurotransmitter.rs's 12, receptor.rs's 19, tests/integration.rs's 2 profile tests | 2 of 2: `neurotransmitter_tick_all` 938 ns vs 67.07 ns (14.0×); `receptor_map_tick_occupied` 774 ns vs 64.00 ns (12.1×) | the harness now gates every class C row at 0 ulp; unit enums cross-checked against pravash's serde_json recordings |
| M2b Pharmacology | **Done 2026-12-02** in four parts: part 3b, PharmacologyState's serde (the 1.1 snapshot read, never written) and Debug, closes it. **Parts 1, 2 and 3a**: `src/pharmacology.cyr` part 1 (Hill, DrugMechanism, both bindings with codecs and Debug, the private Absorption and its Newton solve with the iteration count, the transmitter maps as generated tables, `mean_availability`); part 2 (DrugProfile and its six presets, ActiveDrug, the absorption cache as a fixed block, codecs and Debug) on `src/owned.cyr` (the freelist Allocator, growable buffers); part 3a (the effect ledger, PharmacologyState's behaviour: administer, remove_effects with the 1.1 snapshot, tick, drop, clone, events). Surface 48 of 48 | 4,987 (4,491 C, 449 A, 47 T) | 32 of 32 due: pharmacology.rs's 31 and tests/integration.rs's `test_serde_drug_profile` | 2 of 2: `pharmacology_tick_3drugs` 4,419 ns vs 271.47 ns (16.3×), `pharmacology_tick_idle` 219 ns vs 20.82 ns (10.5×) | std's float `Sum` folds from −0.0, transcribed; owned types keep their Allocator; the tick allocates nothing (tested) |
| M3 Endocrine, rhythms and body | **Part 1 done 2026-12-02**: `src/hpa.cyr` (HpaKinetics with its Default, `scale_load_timescales` in place and PartialEq; HpaState with `stress`, the tick transcribed in source order and the two predicates; the private `per_second`, `rate` and `decay`; codecs with HpaKinetics' container default and 1.x saves; Debug; events; names and Defaults generated). Surface 16 of 16. **Part 2 done 2026-12-02**: `src/chronobiology.cyr` (CircadianState, every method, its Default computed through `update_rhythms`; the private waveforms on the exact `rem_euclid` and f64 π; codecs with the two serde default functions; Debug; events). Surface 11 of 11. **Part 3 done 2026-12-02**: `src/sleep.cyr` (SleepStage; SleepState with every method, `tick_adenosine` and the transition loop transcribed with its 64-transition cap, the private `next_transition`, `nrem3_duration` and `rem_duration`; the u32 cycle count's release-build wrap, ADR 002 row 17; codecs with `post_nrem3`'s default; Debug; events; names, Default and the per-stage maps generated). Surface 22 of 22. **Part 4 done 2026-12-02**: `src/inflammation.cyr`, `src/gut_brain.cyr` and `src/autonomic.cyr` (each state's every method, its tick transcribed in source order; codecs; Debug; events; names and Defaults generated). Surface 9, 8 and 7 of theirs. **M3 done 2026-12-02** | 12,752 (hpa 1,878: 1,026 C, 670 B, 155 A, 27 T; chronobiology 6,281: 5,427 C, 751 B, 82 A, 21 T; sleep 2,271: 1,404 B, 651 C, 185 A, 31 T; inflammation 868: 640 C, 169 B, 45 A, 14 T; gut_brain 720: 600 C, 66 B, 45 A, 9 T; autonomic 734: 620 C, 61 B, 44 A, 9 T) | 72 of 72 due: M3's 67 unit tests (hpa.rs 17, chronobiology.rs 16, sleep.rs 21, inflammation.rs 7, gut_brain.rs 3, autonomic.rs 3) and tests/integration.rs's five | 1 of 1: `hpa_tick` 329 ns vs 29.17 ns (11.3×) | the model checks each Rust test's assertion at f64 before the port runs |
| M4 Regions and cognition | **Part 1 done 2026-12-02**: `src/regions.cyr` part 1 (PfcState, AmygdalaState, HippocampusState, BasalGangliaState and CerebellumState: each Default, tick, action and reading transcribed in source order, codecs, Debug, events; names and Defaults generated). **Part 2 done 2026-12-02**: the reward circuit, locus coeruleus (`tick_toward`), raphe (`tick_with_autoreceptor`), ACC and insula (`update_from_body`), completing `regions.rs`: surface 99 of 99. **Part 3 done 2026-12-02**: `src/dmn.cyr` (DmnState, every method; `tick`'s nonzero test and `update_rumination`'s branch transcribed) and `src/eeg.cyr` (EegBand; EegState with `tick_toward`, `dominant_band` by std's `max_by` rule, `total_power`): surface 11 of 11 and 17 of 17. **Part 4 done 2026-12-02**: `src/circuit.cyr` (NeuralPopulation, Synapse, Circuit: every method, `propagate` transcribed with a scratch buffer past 32 populations instead of a per-tick heap vector (ADR 002 row 18), Hebbian learning, InvalidCircuit with its reason, owned buffers with move, clone and drop; codecs; Debug; events): surface 22 of 22. Word-at-a-time copies replace the stdlib's byte loops for owned types (ledger L4). **M4 done 2026-12-02** | 21,650 (regions 16,233: 9,860 C, 5,807 B, 510 A, 56 T; dmn 2,000: 1,370 C, 575 B, 45 A, 10 T; eeg 606: 450 C, 120 A, 32 B, 4 T; circuit 2,811: 2,640 C, 125 A, 24 B, 22 T) | 59 of 59 (and tests/integration.rs's DmnState and Circuit round trips) | 2 of 2: `circuit_tick_4pop_5syn` 1,207 ns against Rust's 95.22 ns (12.7×), `circuit_tick_32pop_64syn_inplace` 3,120 ns against 166.16 ns (18.8×) | the model checks each Rust test's assertion at f64 before the port runs |
| M5a / M5b Spiking | **M5 done.** **M5a done 2026-12-03**: `src/spiking.cyr` part 1 (IzhikevichNeuron with its four presets and the tick's 0.5 ms Euler sub-steps transcribed: the fast path, the saturating whole-step count, the remainder; LifNeuron's exact tick with the τ floor and the refractory split; SpikingNeuron as a tagged struct, ADR 002 row 10; SpikingSynapse; StdpRule's Default; BcmRule's exact `update_threshold` and `weight_change`; codecs and Debug for all six, SpikingNeuron's externally tagged; names, presets and Defaults generated). **M5b part 1 done 2026-12-03**: `src/spike_heap.cyr` (std's BinaryHeap transcribed, D9, ledger L5) and SpikingNetwork's tick in `src/spiking.cyr` (delivery at `now + 1e-9` in heap order, the neurons, queueing at `now + max(delay, 0)`, STDP on arrival time; the f64 clock, D13; the input clamps; the public vectors' pushes and accessors; clone and drop; ADR 002 row 19). **M5b part 2 done 2026-12-03, M5 done**: the network's serde and Debug (the writer's keys and order are 1.3.0's, the clock under both names; the reader is serde's derive with the heap rebuilt by pushes and the clock by 1.3.0's resync; ADR 002 row 5, ADR 004), spiking's surface 53 of 53 (SpikingNeuron MAPPED), P5's network soak | 5,210 (spiking: 3,176 C, 1,736 B, 156 A, 142 T) | 32 of 32, and tests/integration.rs's 3 | 2 of 2: `spiking_network_100n_300syn_tick_0_5ms` 5,402 ns against Rust's 350.39 ns (15.4×), `spiking_network_100n_active_tick_0_5ms` 8,993 ns against 850.04 ns (10.6×) | the model checks the 13 neuron and rule tests' and the 17 network and integration tests' assertions at f64; P5's network soak: 10⁶ ticks, 0 allocations after warm-up |
| M6 Whole brain | **M6 part 1 done 2026-12-03**: `src/coupling.cyr` (the three parameter structs with Defaults, codecs and Debug; the sleep stage's targets through an out-pointer, ADR 002 row 20; the fifteen couplings transcribed in the source's operation order, `powi(2)` as `x * x`; data generated). **Part 2 done 2026-12-03**: `src/brain.cyr`'s six leaf types (AppliedModulation, its private fields ordinary here, ADR 002 row 21; SexHormoneState, InteroceptiveState, AgeProfile, TdLearner, OpponentProcess) with Defaults, methods, codecs and Debug, and the private `scale_odds` and `lc_resting_tonic`; data generated. **Part 3a done 2026-12-03**: `MskBrainState` (the 28 fields by value, an accessor per field, ADR 002 row 22), its Default, Clone, drop, `wake_up`, `fall_asleep`, `administer_drug`, `arousal` and `stress`. **Part 3b done 2026-12-03**: the tick (the 24-stage step, the modulation ledger, sub-stepping capped at MAX_SUBSTEPS). **Part 3c done 2026-12-03**: BrainState's serde (seven required fields, 21 defaulted, sequences of 7 to 28) and Debug. **Part 3d done 2026-12-04**: the reference sessions (a day and night at the defaults, stress, infection, the 21-day SSRI course, amphetamine and washout, dt-independence at 16 ms) and P5's BrainState half (10⁶ ticks with three drugs, zero growth, gated). **M6 done** (its last test, `test_outputs_independent_of_tick_rate`, calls the bridge and is ported with M7 part 1) | 19,705 (coupling 15,555: 12,899 C, 2,532 B, 106 A, 18 T; brain 4,150: 1,921 C, 1,646 B, 339 A, 244 T) | 43 of 44 (coupling's 20, brain's 23; the one left calls the M7 bridge), and 18 integration tests (CouplingParams' round trip, the five leaf-type tests, 12 BrainState tests) | 7 of 7: `brain_state_tick` 9.94 µs against 534 ns (18.6×), `_with_drugs` 16.1×, `_inplace` 6.42 µs (14.0×), `_with_drugs_inplace` 13.4×, `_60s_substepped` 14.4×; from part 1: `composite_arousal` 46 ns against Rust's 2.98 ns (15.4×), `composite_stress` 17 ns against 1.13 ns (15.0×); part 2's three leaf-type benches have no twin | the model checks coupling.rs's 20 tests' assertions at f64; the brain model reads its 17 transcribed statement groups from the source text |
| M7 Bridges and biochemistry | **Part 1 done 2026-12-04**: `src/bridge.cyr` (the 30 single-state functions, BrainMoodEffect with codecs and Debug, `brain_mood_modifiers` through an out-pointer, ADR 002 row 23; data generated). **Part 2 done 2026-12-04**: `src/biochemistry.cyr` in `[lib.biochemistry]` (PrecursorState, BiochemFlux, `compute_biochem_flux` on rasayan 2.0.1's bridges through an out-pointer, ADR 002 row 24, `apply_biochem_flux`, the kinetic wrappers), its rows in a second harness. **M7 done**: 325 of 325 Rust tests | 2,050 (bridge 792: 715 B, 74 A, 3 T; biochemistry 1,258: 1,164 B, 94 A) | 22 of 22 (bridge's 15, biochemistry's 7), and the integration bridge test | 1 of 1: `brain_mood_modifiers` 221 ns against 18.13 ns (12.2×) | the model checks each function's body and brain_mood_modifiers' literal against bridge.rs |
| M8 Release 2.0.0 | **Parts 1–3 done 2026-12-04: M8 done, the port complete**. Part 1: `docs/examples/basic.cyr`, the port of `examples/basic.rs`, on `dist/mastishk.cyr`; `docs/examples/basic.expected` generated from the Rust text on the f64 model, every printed value clear of a rounding midpoint; gated on ELF, PE and aarch64. The nested fields' accessors (ADR 002 row 25), found by the example, with surface parity checking the rule. Part 2: `docs/guides/migration-2.0.md` (every ADR 002 row, D1, D4, D5); 1.3.0's usage guide and architecture overview ported; the README, getting started, CONTRIBUTING and SECURITY for 2.0; LICENSE; every docs code block built and run (`scripts/doc_examples.py`, gates step 3c). Part 3: the release benchmark record (all 17 twins in one build, the median of five runs: 10.0× to 18.6× Rust's), `VERSION` 2.0.0, the CHANGELOG's 2.0.0 section, CI running every gate a runner can, `release.yml` resolving as CI does | 112,786 (unchanged) | 325 of 325 (since M7) | 17 of 17 | the example's output identical on three targets; 22 docs code blocks built and run |
