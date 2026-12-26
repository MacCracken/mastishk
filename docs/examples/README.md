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

- **Generated, never hand-edited.** `scripts/oracle/gen.py` writes `basic.expected` from the f64 model. It
  evaluates `basic.rs`'s statements, frozen in `spec_values.py`, on the model, the same way it produces the golden rows
  (ADR 001).
- **Kept current.** `gen.py --check` fails if the file on disk differs from what the generator writes.
- **Run on three targets.** `scripts/gates.sh` builds the example for ELF, PE (wine) and aarch64 (qemu), runs it, and
  requires its output to match `basic.expected` byte for byte.

The example prints with the stdlib's `fmt_float_buf`, which rounds the exact value half to even, as Rust's `{:.3}` does
(since cyrius 6.7.23; before, a value within an ulp of a midpoint could print the other digit). The generator still
stops on any printed value whose exact thousandths lie within 10⁻⁹ of a midpoint, so no printed digit hangs on the last
bit of a value.
