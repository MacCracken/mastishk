# Getting started with mastishk

mastishk is being ported from Rust (1.3.0, frozen in `rust-old/`) to Cyrius, as 2.0.0. Until the port is done, this
guide covers building and checking the repository. The plan is
[`../development/mastishk-port-plan.md`](../development/mastishk-port-plan.md), and progress is in
[`../development/state.md`](../development/state.md).

## Build and check

```sh
cyrius deps                                   # vendor the pinned stdlib into lib/ and write cyrius.lock
cyrius build src/main.cyr build/mastishk      # compile
cyrius test                                   # tests/*.tcyr
cyrius bench                                  # tests/*.bcyr
cyrius audit                                  # fmt, lint, docs, tests, bench
```

## Layout

- **`src/`**: one file per module, `src/<module>.cyr`, with generated data beside it as `src/<module>_data.cyr`. No
  file includes another. The `[lib]` list in `cyrius.cyml` is the concatenation order, and `cyrius distlib` bundles
  it into `dist/mastishk.cyr`.
- **`tests/`**: `.tcyr` suites (auto-discovered by `cyrius test`), `.bcyr` benches and `.fcyr` fuzz harnesses. From
  M0 part 2, `tests/parity.tcyr` replays the golden corpus.
- **`scripts/oracle/`** (from M0 part 2): the Python reference tooling. It writes `tests/golden/`, which is not
  committed; its digests are.
- **`rust-old/`**: the Rust 1.3.0 crate, the functional spec. It is read as text, and never edited, compiled or run.

## Adding a module

Follow the port plan's milestone for it:

1. Write the Python model from the Rust text.
2. Transcribe the Cyrius module.
3. Add it to `[lib]` in dependency order.
4. Port its Rust tests.
5. Check that the golden rows pass on three targets.

[`../../CLAUDE.md`](../../CLAUDE.md) has the rules: the `msk_` prefix, f64 hygiene and the toolchain workarounds.
