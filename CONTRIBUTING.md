# Contributing to Mastishk

Thank you for your interest in contributing to Mastishk.

mastishk 2.0 is a Cyrius library, the port of the Rust crate 1.3.0, its functional spec. The port is done: 1.3.0's
values are frozen in `scripts/oracle/spec_values.py`, and nothing here reads, compiles or runs Rust. The reference is
accuracy (correctly rounded binary64), not the language. The port's decisions are in
[`docs/development/mastishk-port-plan.md`](docs/development/mastishk-port-plan.md) and [`docs/adr/`](docs/adr/), and
[`CLAUDE.md`](CLAUDE.md) holds the rules.

## Development Workflow

1. Fork and clone the repository
2. Create a feature branch from `main`
3. Make your changes
4. Run the cleanliness check below, then `bash scripts/gates.sh`
5. Open a pull request

## Prerequisites

- The Cyrius toolchain at the version pinned in `cyrius.cyml` (`[package].cyrius`), installed with the upstream
  installer
- Python 3 and MPFR (`libmpfr.so.6`) for the reference tooling in `scripts/oracle/`
- For the three-target gates: `wine` (x86_64 PE) and `qemu-aarch64`

## Cleanliness check

```sh
cyrius deps --locked --features biochemistry
cyrius build src/main.cyr build/mastishk        # the scaffold binary: it links no module
python3 -I -B scripts/oracle/gen.py --write .   # the golden corpus, before cyrius test
cyrius test                 # warning-free, not just passing
cyrius test --bounds
cyrius bench
cyrius distlib --all && cyrius distlib --check
bash scripts/hygiene.sh     # fmt, lint and doc per file; both bundles' lint and vet (CI runs it too)
cyrius audit                # fmt, lint, docs, tests, bench
cyrius coverage --exec      # target ≥ 80 % of functions
python3 -I -B scripts/upstream_ledger.py --check   # every UPSTREAM(Ln) stand-in has its ledger row
```

## Changing a module

1. A golden value is the function's accurate value: change the model in `scripts/oracle/gen.py`, and regenerate
   (`python3 -I -B scripts/oracle/gen.py --write .`), never a golden or generated file by hand
2. Change `src/<module>.cyr` to match, keeping the source's operation order in every stateful or iterative function
3. Add tests to `tests/<module>.tcyr` and benchmarks to `tests/mastishk.bcyr`, and make the golden rows pass on
   x86_64 ELF, PE and aarch64
4. Record any divergence from 1.3.0's behaviour as a row in ADR 002, and any change to the API in the
   [migration guide](docs/guides/migration-2.0.md)
5. Every code block in the README and the guides must still build and run (`python3 -I -B scripts/doc_examples.py .`)

## Code Style

- `cyrius fmt` — mandatory
- `cyrius lint` — clean
- Doc comments on all public functions (`cyrius doc --check`)
- Public names carry the `msk_` / `Msk` / `MSK_` prefix; private helpers use `_msk_`
- Enums append-only, with explicit values
- No aborting operations in `src/`; errors are `MSK_ERR_*` codes in a value-form `Result`
- Logging through the level-gated sakshi helpers, never `println`

## Testing

- Module suites in `tests/<module>.tcyr`; the golden corpus through `tests/parity.tcyr`
- Target: 80%+ function coverage (`cyrius coverage --exec`)

## Commits

- Use conventional-style messages
- One logical change per commit
