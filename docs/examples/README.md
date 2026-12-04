# Examples

Runnable Cyrius programs that use mastishk the way a consumer does: each includes the bundle that `cyrius distlib`
writes (`dist/mastishk.cyr`), and the stdlib modules it needs come through `cyrius.cyml`.

| Example | Ports | What it shows |
|---|---|---|
| [`basic.cyr`](basic.cyr) | mastishk 1.3.0's `examples/basic.rs` | a default transmitter profile, a dopamine spike, a stress response, then five seconds of decay toward baseline |

Build and run one from the repository root:

```sh
cyrius distlib
cyrius build docs/examples/basic.cyr build/basic
./build/basic
```

## How they are checked

Each example has its expected output beside it (`basic.expected`).

- **Generated, never hand-edited.** `scripts/oracle/gen.py` writes `basic.expected` from the f64 model. It reads
  `basic.rs`'s statements from the Rust text and evaluates them on the model, the same way it produces the golden
  rows (ADR 001).
- **Kept current.** `gen.py --check` fails if the file on disk differs from what the generator writes.
- **Run on three targets.** `scripts/gates.sh` builds the example for ELF, PE (wine) and aarch64 (qemu), runs it, and
  requires its output to match `basic.expected` byte for byte.

The example prints with the stdlib's `fmt_float_buf`. That function rounds a binary64 product, so values within an
ulp of a midpoint (such as 0.1235 at three decimals) can print the other digit. The issue draft
[`2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.addendum.md`](../development/issues/2026-12-03-fmt-float-buf-is-not-rusts-fixed-precision.addendum.md)
has the measurements. To keep the example safe from this, the generator stops on any printed value whose exact
thousandths lie within 10⁻⁹ of a midpoint, which guarantees that `fmt_float_buf` prints the correctly rounded text.
