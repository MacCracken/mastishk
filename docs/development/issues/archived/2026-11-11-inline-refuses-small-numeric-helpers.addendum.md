<!-- Draft addendum: to be appended to cyrius/docs/development/issues/2026-11-11-inline-refuses-small-numeric-helpers.md -->

**Status:** ✅ **RESOLVED** in cyrius 6.7.23 (closed here with mastishk 2.1.0).

**How it was closed.** `#inline` takes a body with `if`s and a `var`, up to six parameters (it took two), and a `*T`
parameter. This addendum was not sent: the issue was closed first. In mastishk 2.1.0 `_msk_min`, `_msk_max` and
`_msk_clamp` (`src/mathx.cyr`) carry the attribute and are expanded at their call sites: a clamp and a min together take
13 to 14 ns, where the called helpers took 18 to 23 ns and the stdlib's `f64_clamp` and `f64_min` 18 (x86_64). The
receptor quiescence check, which two loops had written out, is one inlined function. The four twins' figures at 2.1.0
are in [`benchmarks-rust-v-cyrius.md`](../../../benchmarks-rust-v-cyrius.md).

## Also measured: mastishk (2026-12-04, cyrius 6.7.18): a whole port's benchmark table, where calls are the cost

mastishk 2.0.0 (Rust 1.3.0 → Cyrius, computational neuroscience) twins each of the Rust crate's 17 criterion
benchmarks (`mastishk/docs/benchmarks-rust-v-cyrius.md`). The twins take 10.0 to 18.6 times Rust's time. In four of
them no transcendental is called and the arithmetic is a handful of flops, so nearly all the time is calls that rustc
inlines and `#inline` refuses:

| Twin | Rust 1.3.0 | Cyrius | Ratio | What it is |
|---|---:|---:|---:|---|
| `composite_stress` | 1.13 ns | 17 ns | 15.0× | three loads, five flops, `_msk_min` and `_msk_clamp` |
| `composite_arousal` | 2.98 ns | 46 ns | 15.4× | eight calls (`is_asleep`, three readings with a clamp each, its own clamp) and six flops |
| `brain_mood_modifiers` | 18.13 ns | 217 ns | 12.0× | 28 fields, about 40 calls to one-line readings and clamps |
| `pharmacology_tick_idle` | 20.82 ns | 209 ns | 10.0× | a reset, four deviations, a 19-entry quiescence check |

Each is the median of five runs at mastishk's release, all 17 twins in one build, on x86_64. An empty call costs
3 ns on the same host.
`cyrius build` gives these reasons for refusing the helpers:

```text
warning:<source>:11:1: #inline ignored: body has control flow or a var declaration    # _msk_min (2 parameters)
warning:<source>:20:1: #inline ignored: fn takes more than 2 parameters               # _msk_clamp
warning:<source>:34:1: #inline ignored: fn takes more than 2 parameters               # msk_composite_stress (3 × *T)
```

The helpers cannot be written to fit. Rust's `f64::min`, `max` and `clamp` treat NaN and equal operands in a way
that needs two or three branches (sharira's `_shar_clamp` above). A port that keeps Rust's results therefore calls a
branching helper wherever Rust wrote `.min()`, `.max()` or `.clamp()`: 205 call sites in mastishk's `src/`.

**Hand-inlining recovers it.** mastishk did it by hand once, at its M2b part 3a. It put `#inline` on the two ledger
address helpers that qualify, and wrote the receptor quiescence check out at its two call sites. Medians of three
runs, before → after, every golden row bit-identical:
- `pharmacology_tick_idle`: 318 → 219 ns;
- `pharmacology_tick_3drugs`: 4,911 → 4,419 ns;
- `receptor_map_tick_occupied`: 774 → 688 ns.

Doing the same across a transcribed library, which must keep Rust's operation order, is what the issue's ask would
make unnecessary. Of its items, **more parameters** (three, for `clamp`) and **control flow in the body** (two `if`s
and a `var`) would cover every helper above. The `*T` receivers cover the composites.
