# Contributing to Mastishk

Thank you for your interest in contributing to Mastishk.

mastishk is being ported from Rust to Cyrius as 2.0.0. The Rust 1.3.0 crate is frozen in `rust-old/` as the
functional spec, and is not edited. New work follows the port plan,
[`docs/development/mastishk-port-plan.md`](docs/development/mastishk-port-plan.md), one milestone part at a time.
[`CLAUDE.md`](CLAUDE.md) holds the rules.

## Development Workflow

1. Fork and clone the repository
2. Create a feature branch from `main`
3. Make your changes
4. Run the cleanliness check below, and `bash scripts/gates.sh` once it exists (M0 part 3)
5. Open a pull request

## Prerequisites

- The Cyrius toolchain at the version pinned in `cyrius.cyml` (`[package].cyrius`), installed with the upstream
  installer
- Python 3 and MPFR (`libmpfr.so.6`) for the reference tooling in `scripts/oracle/` (M0 part 2 onward)
- For the three-target gates: `wine` (x86_64 PE) and `qemu-aarch64`

## Cleanliness check

```sh
cyrius deps --locked
cyrius build src/main.cyr build/mastishk
cyrius test                 # warning-free, not just passing
cyrius test --bounds
cyrius bench
cyrius audit                # fmt, lint, docs, tests, bench
cyrius coverage --exec      # target ≥ 80 % of functions
```

## Porting a module

1. Write the module's Python model in `scripts/oracle/gen.py` from the Rust text, before the Cyrius code
2. Write `src/<module>.cyr` (and any generated `src/<module>_data.cyr`), and add it to `[lib]` in dependency order
3. Port every Rust test for the module into `tests/<module>.tcyr`, and twin its benchmarks
4. Make the golden rows pass on x86_64 ELF, PE and aarch64
5. Record any divergence from Rust as a row in ADR 002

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
