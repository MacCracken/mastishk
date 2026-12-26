# Getting started with mastishk

## Using the library

Declare mastishk in your `cyrius.cyml`, then include the bundle of the profile you need:
- **`[lib]`:** `dist/mastishk.cyr` holds the science and logging.
- **`[lib.biochemistry]`:** `dist/mastishk-biochemistry.cyr` adds precursor-driven synthesis. Declare rasayan 2.1.0
  too, and include its bundle first.

It needs cyrius 6.7.23 or later. `cyrius deps` vendors the bundle into `lib/`, with the stdlib modules it needs:

```toml
[deps.mastishk]
git = "https://github.com/MacCracken/mastishk.git"
tag = "2.1.0"
modules = ["dist/mastishk.cyr"]
```

```cyrius
include "lib/mastishk.cyr"

# The smallest program: a default transmitter profile, ticked for one second.
fn main(): i64 {
    alloc_init();
    var profile: MskNeurotransmitterProfile;
    msk_neurotransmitter_profile_default(&profile);
    var t, code = msk_neurotransmitter_profile_tick_all(&profile, 1.0);
    if (is_err_result(t) == 1) { return 1; }   # code is an MSK_ERR_* code; msk_error_name(code) names it
    var dopamine: f64 = profile.dopamine.level;
    return 0;
}

var r = main();
sys_exit_group(r);
```

[`../examples/basic.cyr`](../examples/basic.cyr) is a complete program with output. From this repository:

```sh
cyrius distlib --all
cyrius build docs/examples/basic.cyr build/basic && ./build/basic
```

Next:
- [`usage.md`](usage.md): patterns for the brain, stimuli, drugs, the bridge, spiking networks, serialization and
  tuning.
- [`migration-2.0.md`](migration-2.0.md): coming from the Rust crate 1.3.0, it maps its API onto this one.

## Building and testing

```sh
cyrius deps --features biochemistry           # resolve dependencies (biochemistry: the optional rasayan)
cyrius build src/main.cyr build/mastishk      # the scaffold binary; the library is the bundles in dist/
python3 -I -B scripts/oracle/gen.py --write . # write the golden corpus (never committed) before cyrius test
cyrius test                                   # tests/*.tcyr, the golden parity corpus among them
cyrius bench                                  # benchmarks
cyrius distlib --all                          # dist/mastishk.cyr and dist/mastishk-biochemistry.cyr
bash scripts/gates.sh                         # every gate, on x86_64 ELF, PE and aarch64
```

The reference tooling needs Python 3 and MPFR (`libmpfr.so.6`), and the three-target gates need `wine` and
`qemu-aarch64`.

## Layout

- **`src/`:** one file per module, `src/<module>.cyr`, with its generated data beside it as `src/<module>_data.cyr`.
  No file includes another. The `[lib]` list in `cyrius.cyml` is the concatenation order, and `cyrius distlib`
  bundles it.
- **`tests/`:** the Rust tests, ported (`tests/<module>.tcyr`, each `# rust …` marker naming the Rust test it ports).
  `tests/parity.tcyr` and `tests/parity_biochemistry.tcyr` replay the golden corpus, and the `.bcyr` and `.fcyr`
  files are the benchmarks and fuzz harnesses.
- **`scripts/oracle/`:** the Python models that write the golden corpus (`tests/golden/`, never committed; its
  digests are) and the generated files, on MPFR.
- **`scripts/oracle/spec_values.py`:** 1.3.0's values (its constants, Default literals, presets and names), frozen at
  2.0.1. Nothing in the repository reads Rust; the generators write the data files and golden rows from these.

[`../architecture/overview.md`](../architecture/overview.md) has the module map and the tick order.

## Changing something

1. Follow the work loop in [`../../CLAUDE.md`](../../CLAUDE.md): one module at a time, then the cleanliness check.
2. A golden value is the function's accurate value. Change the model in `scripts/oracle/gen.py` and regenerate,
   never a golden or generated file by hand.
3. Add the tests and benchmarks, then run `bash scripts/gates.sh`. Record the change in the CHANGELOG and
   [`../development/state.md`](../development/state.md).

See [`../adr/template.md`](../adr/template.md) when a non-trivial design choice deserves an ADR.
